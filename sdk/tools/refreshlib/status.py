# SPDX-License-Identifier: Apache-2.0
"""The refresh status file and the one `app-broken` GitHub issue per app.

Status file (apps/_status/refresh.json, committed through the refresh pull request): per app its state, the reason
and the day that state began. States:
  current       nothing newer is allowed by the app's policy (or the newest allowed is what runs)
  update-ready  a newer pin passed the gate and is in the refresh pull request
  broken        a newer pin failed the gate or the gate could not run: the old pin is kept
  manual        the policy cannot be followed automatically (floating tag, tag off the pattern, no image for an arch)
A state's `since` only moves when the state or the reason changes, so the file does not churn every day.

Issues: one open issue per app, titled `app-broken: <id>`, labelled `app-broken`. Two sources write to it, each in its
own section of the body: `refresh` (a newer pin failed) and `nightly` (catalogue-publish: the pin that runs today
fails the gate). A source that is healthy again empties its section; when every section is empty the issue is
closed with a comment. The body is edited in place (no comment per day), so watchers are not spammed.
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

LABEL = "app-broken"
TITLE = "app-broken: {app}"
SOURCES = ("refresh", "nightly")
SECTION = re.compile(r"<!-- source:(?P<src>[a-z]+) -->\n(?P<body>.*?)<!-- /source -->", re.S)
MAX_REASON = 1500


# --- reasons ------------------------------------------------------------------------------------

def reason_from_report(report: list | dict | None, status: int) -> str:
    """The failing checks of an app-gate --report, one line each (trimmed)."""
    if status >= 2:
        return "the gate could not run (tool or registry error); see the run log"
    entries = report if isinstance(report, list) else [report] if isinstance(report, dict) else []
    lines = []
    for entry in entries:
        for name, check in (entry.get("checks") or {}).items():
            if check.get("ok", True):
                continue
            fails = [n for n in check.get("notes") or [] if str(n).startswith("FAIL") or name == "tier"]
            lines.append(f"{name}: " + ("; ".join(str(f).removeprefix("FAIL: ") for f in fails[:3]) or "failed"))
    return _trim("\n".join(lines) or "the gate failed; see the run log")


def reason_from_scan(scan: dict | None, status: int) -> str:
    """A failure summary from a scan record alone (catalogue-publish uploads only scan.json and the exit code)."""
    if status >= 2:
        return "the gate could not run (tool or registry error); see the run log"
    if not scan:
        return "no scan record (the job died before the gate finished)"
    lines = []
    for img in scan.get("images") or []:
        t, c = img.get("trivy") or {}, img.get("clamav") or {}
        if t.get("critical_fixable"):
            lines.append(f"{img['ref']}: {t['critical_fixable']} CRITICAL CVE(s) with a fix available")
        if c.get("infected"):
            lines.append(f"{img['ref']}: ClamAV found {c['infected']} infected file(s)")
        if img.get("secrets"):
            lines.append(f"{img['ref']}: {img['secrets']} secret(s) in the image")
    if (scan.get("licence") or {}).get("class") == "blocked":
        lines.append(f"licence {scan['licence'].get('spdx')} is not allowed")
    if scan.get("smoke") == "fail":
        lines.append("install test failed (pods not ready or the web port did not answer)")
    return _trim("\n".join(lines) or "the gate failed (manifest, pinning, signature or upstream health); see the run log")


def _trim(text: str) -> str:
    return text if len(text) <= MAX_REASON else text[: MAX_REASON - 3] + "..."


# --- status file ---------------------------------------------------------------------------------

def merge_status(old: dict, entries: dict[str, dict], today: str) -> dict:
    """New status document. entries: app -> {state, reason?, pins?}; apps not in entries keep their old entry."""
    apps = dict((old or {}).get("apps") or {})
    for app, e in entries.items():
        prev = apps.get(app) or {}
        new = {k: v for k, v in e.items() if v not in (None, "", [])}
        same = prev.get("state") == new.get("state") and prev.get("reason") == new.get("reason")
        new["since"] = prev.get("since", today) if same else today
        apps[app] = new
    return {"about": "Written by .github/workflows/app-refresh.yml (docs/learning/app-pipeline.md). Do not edit by hand.",
            "apps": dict(sorted(apps.items()))}


def load(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def dump(doc: dict) -> str:
    return json.dumps(doc, indent=1, sort_keys=False) + "\n"


# --- issues --------------------------------------------------------------------------------------

def sections(body: str) -> dict[str, str]:
    return {m["src"]: m["body"].strip() for m in SECTION.finditer(body or "")}


def render_body(app: str, secs: dict[str, str], run_url: str) -> str:
    head = (f"The app pipeline found a problem with **{app}** (docs/learning/app-pipeline.md). The pin that passed "
            f"last stays in place; nothing is installed or updated from a failing scan.\n\n"
            f"Latest run: {run_url}\n\nThis issue is updated by the workflows and closed when every section below "
            f"is clear.\n")
    parts = [head]
    for src in SOURCES:
        title = {"refresh": "Newer upstream version (app-refresh)",
                 "nightly": "Version that runs today (nightly catalogue scan)"}[src]
        text = secs.get(src, "").strip()
        parts.append(f"\n### {title}\n<!-- source:{src} -->\n{text}\n<!-- /source -->\n")
    return "".join(parts)


def issue_actions(source: str, results: dict[str, str | None], open_issues: list[dict], run_url: str) -> list[dict]:
    """What to do on GitHub. results: app -> failure text (None = healthy for this source). open_issues: gh issue list
    --json number,title,body. Returns [{op: create|edit|close, ...}]; an app with no issue and no failure needs none."""
    if source not in SOURCES:
        raise ValueError(f"unknown source {source!r}")
    by_app = {}
    for issue in open_issues:
        m = re.fullmatch(r"app-broken: ([a-z0-9][a-z0-9-]*)", issue.get("title", ""))
        if m:
            by_app.setdefault(m.group(1), issue)
    ops = []
    for app, failure in sorted(results.items()):
        issue = by_app.get(app)
        if issue is None:
            if failure:
                ops.append({"op": "create", "app": app, "title": TITLE.format(app=app),
                            "body": render_body(app, {source: failure}, run_url)})
            continue
        secs = sections(issue.get("body", ""))
        secs[source] = failure or ""
        if not any(secs.get(s) for s in SOURCES):
            ops.append({"op": "close", "app": app, "number": issue["number"],
                        "comment": f"Clear: the {source} check passes again ({run_url}). Closing."})
            continue
        body = render_body(app, secs, run_url)
        if body.strip() != (issue.get("body") or "").strip():
            ops.append({"op": "edit", "app": app, "number": issue["number"], "body": body})
    return ops


class Gh:
    """The few gh CLI calls the issue sync makes (replaced by a fake in tests)."""

    def __init__(self, repo: str | None = None):
        self.repo = ["--repo", repo] if repo else []

    def _run(self, *args: str, input: str | None = None) -> str:
        proc = subprocess.run(["gh", *args, *self.repo], input=input, capture_output=True, text=True, timeout=120)
        if proc.returncode != 0:
            raise RuntimeError(f"gh {' '.join(args[:2])}: {proc.stderr.strip()}")
        return proc.stdout

    def open_issues(self) -> list[dict]:
        return json.loads(self._run("issue", "list", "--label", LABEL, "--state", "open", "--limit", "500",
                                    "--json", "number,title,body") or "[]")

    def ensure_label(self) -> None:
        try:
            self._run("label", "create", LABEL, "--color", "b60205",
                      "--description", "An app's newest or current pin fails the app gate (app pipeline)")
        except RuntimeError:
            pass    # already there

    def apply(self, op: dict) -> None:
        if op["op"] == "create":
            self._run("issue", "create", "--title", op["title"], "--label", LABEL, "--body-file", "-", input=op["body"])
        elif op["op"] == "edit":
            self._run("issue", "edit", str(op["number"]), "--body-file", "-", input=op["body"])
        elif op["op"] == "close":
            self._run("issue", "close", str(op["number"]), "--comment", op["comment"])
