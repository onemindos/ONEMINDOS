#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""The merge gate of a pull request: look once, write a commit status, leave (WO-85).

Run by .github/workflows/gate-judge.yml, always from main's code. The merge queue keeps its own waiting job
(gate.yml, ci-gate.py), and nothing is ever written on one of its commits.

The status is called `merge-gate-trial`, which nothing requires, until the repository variable MERGE_GATE_STATUS says
`merge-gate`, the name main requires. How the parts fit, and the way back: docs/learning/ci-capacity.md.

The rules are ci-gate.py's verdict(), unchanged. This file adds when it may be asked:
- Only for a commit that is the head of an open pull request right now. An event for an older commit writes nothing.
- A draft is `pending`: it cannot merge, and a green left on it would still be there when it is marked ready.
- The newest gate-signal run of the commit stands where the old gate's own run stood: verdict() counts the runs made
  from five minutes before it (FRESH_WINDOW_S). Its title says whether the pull request was a draft. A commit without a
  signal is from before this change; its own old gate decides and nothing is written.
- Those five minutes can hold green or skipped runs of an earlier event on the same commit (a draft marked ready, a
  pull request closed and reopened). They are never enough for `success`: every blocking workflow counted must have
  started again with the newest signal, see left_over().
- `success` needs QUIET_S seconds without a new or restarted run. A look inside that time writes `pending`, waits for
  the rest of it, and looks afresh once.
Any doubt is `pending`, never `success`.

  gate-judge.py find    PR=<number>: writes sha, repo and branch of its head to $GITHUB_OUTPUT
  gate-judge.py judge   HEAD_SHA, HEAD_REPO, HEAD_BRANCH: judge that commit
Environment: GH_TOKEN, REPO (owner/name), RUN_URL (linked from the status), STATUS_NAME (the variable, may be
empty). Standard library only.
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

_spec = importlib.util.spec_from_file_location("ci_gate", Path(__file__).with_name("ci-gate.py"))
gate = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gate)

TRIAL, LIVE = "merge-gate-trial", "merge-gate"      # main requires the second one
QUEUE_BRANCH = "gh-readonly-queue/"
# A run's `name` is its run-name when the workflow sets one, so only the path tells which workflow it is.
SIGNAL = ".github/workflows/gate-signal.yml"
READY = "gate-signal: ready"    # its run-name on a pull request that is not a draft
BACK_TO_DRAFT = "gate-signal: back to draft"        # the one event that starts no other workflow
SAME_EVENT_S = 5                # the runs of one event were created up to 3 s apart (155 events, December 2026)
QUIET_S = 45
TRIES, PAUSE_S = 3, 5


def api(path: str, body: dict | None = None):
    req = urllib.request.Request(
        f"https://api.github.com/repos/{os.environ['REPO']}/{path}",
        data=None if body is None else json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {os.environ['GH_TOKEN']}", "Accept": "application/vnd.github+json",
                 "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "onemind-gate-judge"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def attempt(call):
    """call(), tried again on an API hiccup. The last error is the caller's."""
    for left in range(TRIES - 1, -1, -1):
        try:
            return call()
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            print(f"gate-judge: GitHub did not answer as expected ({exc!r}); {left} more tries")
            if not left:
                raise
            time.sleep(PAUSE_S)


def open_pulls(sha: str, repo: str, branch: str) -> list[dict]:
    """The open pull requests whose head is this commit right now (the event's own list is empty for a fork)."""
    q = urllib.parse.urlencode({"state": "open", "head": f"{repo.split('/')[0]}:{branch}", "per_page": 100})
    return [{"number": p["number"], "draft": p["draft"]} for p in api(f"pulls?{q}") if p["head"]["sha"] == sha]


def newest_start(runs: list[dict]) -> float:
    """When the newest run was created or, for a re-run, started again."""
    return max(gate._ts(r[key]) for r in runs for key in ("created_at", "run_started_at") if r.get(key))


def left_over(runs: list[dict], signal: dict) -> list[str]:
    """The blocking workflows verdict() counts whose run for the newest signal is not there yet.

    Every pull request workflow starts on every event that signals, except back to draft. So since the signal each has
    at least as many runs as there were such events: normally one, more when events came within seconds of each other.
    """
    start = gate._ts(signal["created_at"])

    def since(r, seconds):
        return gate._ts(r["created_at"]) >= start - seconds
    events = sum(r["path"] == SIGNAL and r["display_title"] != BACK_TO_DRAFT and since(r, SAME_EVENT_S) for r in runs)
    counted = [r for r in runs if r["path"] != SIGNAL and r["name"] not in gate.INFORMATIONAL | {gate.GATE_NAME}
               and r.get("display_title") != gate.image_scope.IRRELEVANT_LABEL
               and since(r, gate.FRESH_WINDOW_S)]
    return [w["name"] for w in gate.latest_per_workflow(counted)
            if sum(r["workflow_id"] == w["workflow_id"] and since(r, SAME_EVENT_S) for r in counted) < events]


def look(pulls: list[dict], runs: list[dict], now: float, check_image) -> tuple[str, str, float] | None:
    """(state, description, seconds to wait before one more look), or None when nothing may be written."""
    if not pulls:
        print("gate-judge: not the head of an open pull request (any more); nothing to write")
        return None
    if any(p["draft"] is not False for p in pulls):
        return "pending", "draft: its checks start when it is marked ready", 0
    signals = [r for r in runs if r["path"] == SIGNAL]
    if not signals:
        print("gate-judge: no gate-signal run on this commit; its own merge-gate job decides")
        return None
    signal = max(signals, key=lambda r: r["id"])
    if not (signal.get("display_title") == READY
            or signal.get("display_title", "").startswith(gate.image_scope.READY_PREFIX)):
        return "pending", "waiting for the checks of the ready pull request to start", 0
    v = gate.verdict(runs, signal["id"])
    if v["failed"]:
        return "failure", "failed: " + ", ".join(f.split(" ")[0] for f in v["failed"]), 0
    if v["pending"]:
        return "pending", "waiting for: " + ", ".join(v["pending"]), 0
    if not v["passed"]:
        return "pending", "no check has reported yet", 0
    old = left_over(runs, signal)
    if old:
        return "pending", "waiting for a new run of: " + ", ".join(old), 0
    for pull in pulls:
        state, reason = check_image(pull["number"])
        if state != "passing":
            return ("failure" if state == "failed" else "pending"), reason, 0
    rest = QUIET_S - (now - newest_start(runs))
    if rest > 0:
        return "pending", "all ended well; making sure no other check starts", min(rest, QUIET_S) + 1
    return "success", f"{len(v['passed'])} blocking workflow(s) green", 0


def status_name() -> str:
    name = os.environ.get("STATUS_NAME") or TRIAL
    if name not in (TRIAL, LIVE):
        raise SystemExit(f"::error::MERGE_GATE_STATUS is {name!r}; it may only be {TRIAL} or {LIVE}. Nothing is written.")
    return name


def write(sha: str, state: str, description: str) -> None:
    name = status_name()
    print(f"gate-judge: {sha} {name}={state}: {description}", flush=True)
    attempt(lambda: api(f"statuses/{sha}", {
        "context": name, "state": state, "target_url": os.environ["RUN_URL"],
        "description": description if len(description) <= 140 else description[:137] + "..."}))


def judge(sha: str, repo: str, branch: str) -> int:
    status_name()       # a wrong name stops here
    if branch.startswith(QUEUE_BRANCH):
        print("gate-judge: a merge-queue commit; its waiting merge-gate job decides")
        return 0

    def fresh():
        # The runs first, the pull request last: what GitHub says about the draft and the head is the newest.
        target, token = os.environ["REPO"], os.environ["GH_TOKEN"]
        runs = gate.fetch_runs(target, sha, "pull_request", token)
        return look(open_pulls(sha, repo, branch), runs, time.time(),
                    lambda pr: gate.check_image(runs, target, sha, token, pr, repo, branch))

    for last_look in (False, True):
        try:
            answer = attempt(fresh)
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            write(sha, "pending", "GitHub did not answer; judge again by hand (gate-judge, Run workflow)")
            return 1
        if answer is None:
            return 0
        state, description, wait = answer
        write(sha, state, description)
        if not wait or last_look:       # a run that started meanwhile brings its own look
            return 0
        time.sleep(wait)
    return 0


def find(number: str) -> int:
    if not re.fullmatch(r"[1-9][0-9]*", number):
        print(f"::error::not a pull request number: {number!r}")
        return 1
    pull = attempt(lambda: api(f"pulls/{number}"))
    if pull["state"] != "open" or not pull["head"]["repo"]:
        print(f"::error::pull request {number} is not open, or its branch is gone")
        return 1
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as out:
        for key, value in (("sha", pull["head"]["sha"]), ("repo", pull["head"]["repo"]["full_name"]),
                           ("branch", pull["head"]["ref"])):
            out.write(f"{key}={value}\n")
    return 0


def main(argv: list[str]) -> int:
    env = os.environ
    if argv == ["find"]:
        return find(env["PR"])
    if argv == ["judge"] and re.fullmatch(r"[0-9a-f]{40}", env["HEAD_SHA"]):
        return judge(env["HEAD_SHA"], env["HEAD_REPO"], env["HEAD_BRANCH"])
    print("usage: gate-judge.py find|judge (judge needs a full commit id in HEAD_SHA)", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
