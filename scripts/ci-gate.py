#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""The one always-reporting merge gate (CI-02, issue 227). Run by .github/workflows/gate.yml.

Why: most workflows have `paths:` filters, so on a docs-only PR ci-core or image never starts and
never reports. A required check that never reports blocks the PR forever, so main could only
require the four checks that always run (dco, hygiene, lint, unit), and a PR with a red ci-core or
battery could still merge (#123). This gate always runs and always reports: it waits for every
other workflow run GitHub started for the same commit and event, and fails if any blocking one did
not succeed. A docs-only PR starts only the quick workflows, so the gate passes in minutes; a PR
that breaks core tests or the battery fails it. Main needs only one required check: `merge-gate`.

Blocking is the default, so a new workflow protects main without editing this file. The
INFORMATIONAL workflows below are reported but never block (fuzzers, scans, perf and multi-VM
smoke tests: useful signals, too slow or too noisy to hold every merge).

Environment: GH_TOKEN, REPO (owner/name), HEAD_SHA, EVENT (pull_request | merge_group), RUN_ID
(this run, skipped). Optional: DRAFT (true on a draft PR) and PR (its number): the gate passes at once if the PR is still a draft, see main(), GATE_SETTLE_S (default 45), GATE_POLL_S (30), GATE_TIMEOUT_S (19200; gate.yml sets it, see the R530 note there).
No dependencies beyond the Python standard library.
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

INFORMATIONAL = frozenset({
    "api-fuzz", "go-fuzz", "perf-smoke", "security-nightly", "net-2vm", "apps-gate-all", "restore-drill",
    # net-mesh is NOT here: founder decision 2026-12-03 (D-044, #1648) makes it a blocking check. Its M-5 and M-9
    # checks prove the box sends no packet to Tailscale company servers, even while our own Headscale is down, so
    # a PR that changes the mesh, its install path or its image files cannot merge while that proof fails.
    # Founder decision 2026-12-02 (9:40 PM ET): the Market app gates no longer hold OS merges. An app
    # whose upstream image has an unfixed CVE is a catalogue problem, not an OS one: the gate still
    # runs and reports, the box refuses blocked apps at install (Market 3.0 checks on the box), and
    # catalogue changes are fixed in their own train. Revisit when the catalogue moves to its own
    # signed channel (MARKET-3.md task 5).
    "ci-apps",
})
PASSING = frozenset({"success", "skipped", "neutral"})
# Runs older than this, measured from the gate's own start, belong to an earlier event on the same
# commit and are ignored. Why (CI-09, issue 298): a draft push skips the heavy workflows, so the SHA
# already carries "skipped" runs. When the PR is marked ready, GitHub starts fresh runs and a fresh
# gate within seconds; without this window a gate that looked a moment too early would see only the
# old skipped runs and pass before the heavy workflows even started.
FRESH_WINDOW_S = 300
GATE_NAME = "merge-gate"

_spec = importlib.util.spec_from_file_location("image_scope", Path(__file__).with_name("ci-image-scope.py"))
image_scope = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(image_scope)


def check_image(runs, repo, sha, token, pr, head_repo, head_branch):
    return image_scope.proof(lambda path: image_scope.read_api(repo, token, path),
                             runs, int(pr), sha, repo, head_repo, head_branch)


def _ts(value: str | None) -> float | None:
    if not value:
        return None
    from datetime import datetime
    return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()


def latest_per_workflow(runs: list[dict]) -> list[dict]:
    """One run per workflow: the newest (a re-run of a failed job keeps the same run id)."""
    best: dict[int, dict] = {}
    for r in runs:
        wid = r["workflow_id"]
        if wid not in best or r["id"] > best[wid]["id"]:
            best[wid] = r
    return sorted(best.values(), key=lambda r: r["name"])


def verdict(runs: list[dict], self_run_id: int, *, ready_anchor: dict | None = None) -> dict[str, list[str]]:
    """Sort the runs of one commit into failed / pending / passed / informational (by name)."""
    out: dict[str, list[str]] = {"failed": [], "pending": [], "passed": [], "informational": []}
    me = next((r for r in runs if r["id"] == self_run_id), None)
    epoch = ready_anchor or me
    anchor = _ts(epoch.get("created_at")) if epoch else None
    # The gate never waits on a gate: not this run, and not an earlier gate run of the same commit (a
    # draft push's gate, cancelled by concurrency when the PR was marked ready, would count as failed).
    me_wid = me["workflow_id"] if me else None
    others = [r for r in runs if r["id"] != self_run_id and r["name"] != GATE_NAME
              and (me_wid is None or r["workflow_id"] != me_wid)
              and not (r.get("path") == image_scope.IMAGE
                       and r.get("display_title") == image_scope.IRRELEVANT_LABEL)]
    if anchor is not None:
        others = [r for r in others if (_ts(r.get("created_at")) or anchor) >= anchor - FRESH_WINDOW_S]
    for r in latest_per_workflow(others):
        name = r["name"]
        if name in INFORMATIONAL:
            out["informational"].append(f"{name}={r.get('conclusion') or r['status']}")
        elif r["status"] != "completed":
            out["pending"].append(name)
        elif r.get("conclusion") in PASSING:
            out["passed"].append(name)
        else:
            out["failed"].append(f"{name}={r.get('conclusion')} {r.get('html_url', '')}".strip())
    return out


def fetch_runs(repo: str, sha: str, event: str, token: str) -> list[dict]:
    runs, page = [], 1
    while True:
        q = urllib.parse.urlencode({"head_sha": sha, "event": event, "per_page": 100, "page": page})
        req = urllib.request.Request(f"https://api.github.com/repos/{repo}/actions/runs?{q}", headers={
            "Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "onemind-ci-gate",
        })
        with urllib.request.urlopen(req, timeout=30) as resp:
            batch = json.load(resp)["workflow_runs"]
        runs += batch
        if len(batch) < 100:
            return runs
        page += 1


def still_draft(repo: str, pr: str, token: str) -> bool:
    """True only if GitHub says the PR is a draft right now; any doubt (no number, API error) is False."""
    if not pr.isdigit():
        return False
    req = urllib.request.Request(f"https://api.github.com/repos/{repo}/pulls/{pr}", headers={
        "Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "onemind-ci-gate",
    })
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.load(resp).get("draft") is True
    except (OSError, ValueError):
        return False


def main() -> int:
    env = os.environ
    repo, sha, event, token = env["REPO"], env["HEAD_SHA"], env["EVENT"], env["GH_TOKEN"]
    self_id = int(env["RUN_ID"])
    settle, poll = int(env.get("GATE_SETTLE_S", "45")), int(env.get("GATE_POLL_S", "30"))
    deadline = time.time() + int(env.get("GATE_TIMEOUT_S", "19200"))
    if env.get("DRAFT") == "true" and event == "pull_request" and still_draft(repo, env.get("PR", ""), token):
        # A draft cannot merge, and the only workflows a draft runs (dco, hygiene, lint, unit) are
        # required checks of their own. Waiting here held a runner for hours while the queue was full,
        # for no protection, so a draft's gate passes at once. The event payload is not trusted for
        # this: a re-run keeps the old payload, and events can arrive out of order, so the PR is asked
        # whether it is a draft *now*. Ready, unknown or an API error: fall through and wait as usual.
        print("gate: draft PR, nothing to wait for: it cannot merge, and its checks (dco, hygiene, "
              "lint, unit) are required on their own. Marking it ready starts a gate that waits for "
              "every workflow.")
        return 0
    print(f"gate: {event} {sha}; waiting {settle}s for every workflow to start")
    time.sleep(settle)  # all runs of one event are created within seconds of each other
    last = None
    while True:
        try:
            runs = fetch_runs(repo, sha, event, token)
            pr = env.get("PR")
            ready = event == "pull_request" and pr
            signal = image_scope.newest(runs, image_scope.SIGNAL) if ready else None
            v = verdict(runs, self_id, ready_anchor=signal)
            if ready and not v["failed"] and not v["pending"]:
                state, reason = check_image(runs, repo, sha, token, pr, env["HEAD_REPO"], env["HEAD_BRANCH"])
                if state != "passing":
                    v[state].append(reason)
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:  # a GitHub API hiccup is not a verdict; try again next poll
            print(f"gate: API error ({exc}); retrying")
            if time.time() > deadline:
                return 1
            time.sleep(poll)
            continue
        line = (f"passed={v['passed']} pending={v['pending']} failed={v['failed']} "
                f"informational={v['informational']}")
        if line != last:
            print(f"gate [{time.strftime('%H:%M:%S')}]: {line}", flush=True)
            last = line
        if v["failed"]:
            print("gate: FAILED. Fix the failing workflow(s) above; this gate re-runs on the next push.")
            return 1
        if not v["pending"]:
            print(f"gate: PASSED ({len(v['passed'])} blocking workflow(s) green)")
            return 0
        if time.time() > deadline:
            print(f"gate: TIMEOUT waiting for {v['pending']}")
            return 1
        time.sleep(poll)


if __name__ == "__main__":
    sys.exit(main())
