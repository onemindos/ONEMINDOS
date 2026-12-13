#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Nightly read-only feature walk of a lab hub (test/lab-walk/README.md).

Runs from the R530 lab side against the Latitude lab hub:
  1. every simple GET route in the hub's own OpenAPI spec (status, latency, error code);
  2. a headless robot browser over every dashboard page (browser.mjs, console errors, failed
     requests, screenshot), navigation only;
  3. each failure becomes one GitHub issue (deduplicated by a stable fingerprint), plus a short
     morning summary (SUMMARY.md) for the run's artifact and a known path.

Least privilege and read-only by construction (decisions 2026-12-13):
  - the credential is an API token holding only the read scopes in WALK_SCOPES (no write, approve,
    admin or step-up scope), 30 days, named nightly-walk; there is no password mode;
  - at start the walk asks the hub what the token may do (GET /v1/me) and stops if it holds any scope
    outside WALK_SCOPES, the owner's "*", or lives longer than 31 days (check_least_privilege);
  - HubClient refuses every method but GET and HEAD before anything is sent, and the robot browser
    aborts every non-GET request.
The token is read at run time from the file in LAB_WALK_CREDENTIAL_FILE (systemd LoadCredential=); it
never enters argv, logs, results or artifacts, and every string written out passes through Redactor.

  python3 -I test/lab-walk/lab_walk.py --out DIR [--no-browser] [--no-issues]

Environment: LAB_WALK_HUB_URL (https://box.example), LAB_WALK_CREDENTIAL_FILE, optional
LAB_WALK_INSECURE_TLS=1 (lab box with a self-signed certificate), LAB_WALK_FILE_ISSUES=1 with
LAB_WALK_GITHUB_TOKEN_FILE (issue filing, off by default: summary only), LAB_WALK_SUMMARY_PATH (extra copy of SUMMARY.md), LAB_WALK_REPO
(default onemindos/ONEMINDOS), LAB_WALK_PROJECT (default 2). Stdlib only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import ssl
import stat
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SAFE_METHODS = frozenset({"GET", "HEAD"})
# The walk token's scopes: every read scope of the gateway (core/onemind_core/scope_rules.py BASE_SCOPES,
# the ones ending in ":read"), nothing else. Mint it with POST /v1/tokens
#   {"name": "nightly-walk", "principal": "self", "scopes": WALK_SCOPES, "expires_in_days": 30}
# test/unit/test_lab_walk.py keeps this list equal to the gateway's read scopes.
WALK_SCOPES = (
    "actions:read", "alerts:read", "apps:read", "assets:read", "audit:read", "automation:read", "backups:read",
    "builtin-records:read", "data:read", "docs:read", "events:read", "fabric:read", "instance:read", "logs:read",
    "monitoring:read", "nodes:read", "notifications:read", "tokens:read", "updates:read", "users:read",
    "weather:read", "work:read",
)
TOKEN_NAME = "nightly-walk"
MAX_TOKEN_DAYS = 31
# GET routes that start work or stream forever; walking them is not a read. Matched on the spec path.
SKIP_GET = (
    re.compile(r"/stream$|/events$|/sse$|/ws$|/watch$|/tail$"),   # long-lived streams
    re.compile(r"/diagnostics|/export|/download|/bundle"),        # builds a bundle or file on request
    re.compile(r"^/v1/auth/forward$"),                            # reverse-proxy auth hook, not a feature
)
SLOW_MS = 2000
TIMEOUT_S = 20
BODY_CAP = 1 << 20
MARK_FP = "lab-walk-fingerprint"
MARK_DETAIL = "lab-walk-detail"
LABEL = "lab-walk"
MAX_NEW_ISSUES = 15
QUIET = re.compile(r"([@#])(?=[\w-])")  # no mentions, no cross-links in generated text
ZWSP = "​"


class ReadOnlyViolation(RuntimeError):
    """The walk was about to send a request that could change the hub."""


def guard(method: str, path: str) -> None:
    """Raise before sending anything that is not a read. No exceptions."""
    m = method.upper()
    if m in SAFE_METHODS:
        return
    raise ReadOnlyViolation(f"lab-walk is read-only: refused {m} {urllib.parse.urlsplit(path).path}")


class Redactor:
    """Removes the credential and anything shaped like a token from every string written out."""

    PATTERNS = (
        re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._~+/=-]+"),
        re.compile(r"om_[a-z]{3}_[A-Za-z0-9_-]{8,}"),                       # OneMind PATs and agent tokens
        re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})"),
        re.compile(r"(?i)((?:access_token|refresh_token|password|token|secret)[\"']?\s*[:=]\s*[\"']?)[^\s\"'&,}]+"),
        re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]+"),  # JWT
    )

    def __init__(self, secrets: list[str] | None = None):
        self.secrets = [s for s in (secrets or []) if s and len(s) >= 4]

    def add(self, secret: str | None) -> None:
        if secret and len(secret) >= 4 and secret not in self.secrets:
            self.secrets.append(secret)

    def __call__(self, text: object) -> str:
        out = str(text)
        for s in sorted(self.secrets, key=len, reverse=True):
            out = out.replace(s, "[redacted]")
        for p in self.PATTERNS:
            out = p.sub(lambda m: (m.group(1) if m.groups() else "") + "[redacted]", out)
        return out

    def deep(self, value):
        """Redact every string inside a JSON-like value."""
        if isinstance(value, str):
            return self(value)
        if isinstance(value, list):
            return [self.deep(v) for v in value]
        if isinstance(value, dict):
            return {k: self.deep(v) for k, v in value.items()}
        return value


def quiet(text: str) -> str:
    return QUIET.sub(lambda m: m.group(1) + ZWSP, text)


def read_token(env: dict | None = None) -> str:
    """The token in the file named by LAB_WALK_CREDENTIAL_FILE (systemd LoadCredential=, root-only at rest).
    Refused when group or others can read the file."""
    env = os.environ if env is None else env
    name = env.get("LAB_WALK_CREDENTIAL_FILE")
    if not name:
        raise SystemExit("lab-walk: set LAB_WALK_CREDENTIAL_FILE to the walk token's file (LoadCredential=)")
    p = Path(name)
    if stat.S_IMODE(p.stat().st_mode) & 0o077:
        raise SystemExit("lab-walk: the credential file must not be readable by group or others (chmod 0400)")
    raw = p.read_text().strip()
    if not raw or "\n" in raw or raw.startswith("{"):
        raise SystemExit("lab-walk: the credential file must hold one API token on one line (no password mode)")
    return raw


class NotLeastPrivilege(SystemExit):
    """The token could change the hub, or outlives the walk's 30 days: the walk does not start."""


def check_least_privilege(me: dict, now: float | None = None) -> None:
    """What GET /v1/me says the credential may do. Stops unless it is an API token holding only WALK_SCOPES,
    expiring within MAX_TOKEN_DAYS. Scope names are not secret, so the error lists them."""
    token = me.get("token")
    if me.get("session") or not isinstance(token, dict):
        raise NotLeastPrivilege("lab-walk: the credential is not an API token (a session has the person's full rights)")
    scopes = [str(x) for x in me.get("scopes") or []]
    extra = sorted(x for x in scopes if x not in WALK_SCOPES and ":".join(x.split(":")[:2]) not in WALK_SCOPES)
    if not scopes or extra:
        raise NotLeastPrivilege("lab-walk: refusing to run, the token can do more than read: "
                                + (", ".join(extra) or "no scopes reported") + ". Mint one with only WALK_SCOPES.")
    expires = token.get("expires_at")
    if not expires:
        raise NotLeastPrivilege("lab-walk: refusing to run, the token never expires (mint it with expires_in_days 30)")
    try:
        at = datetime.fromisoformat(str(expires).replace("Z", "+00:00"))
    except ValueError:
        raise NotLeastPrivilege("lab-walk: refusing to run, the token's expiry is unreadable") from None
    if at.tzinfo is None:
        at = at.replace(tzinfo=timezone.utc)
    left = at.timestamp() - (time.time() if now is None else now)
    if left > MAX_TOKEN_DAYS * 86400:
        raise NotLeastPrivilege(f"lab-walk: refusing to run, the token lives longer than {MAX_TOKEN_DAYS} days")
    if token.get("name") not in (None, TOKEN_NAME):
        raise NotLeastPrivilege(f"lab-walk: refusing to run, the token is not the {TOKEN_NAME} token")


@dataclass
class Response:
    status: int
    ms: int
    headers: dict
    body: bytes
    error: str | None = None   # "timeout" or "connection: ..." when no HTTP answer came


class HubClient:
    """Every request to the hub goes through request(), which calls guard() first."""

    def __init__(self, base: str, insecure_tls: bool = False, opener=None):
        self.base = base.rstrip("/")
        self.token: str | None = None
        ctx = ssl.create_default_context()
        if insecure_tls:
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
        self.opener = opener or urllib.request.build_opener(urllib.request.HTTPSHandler(context=ctx))

    def request(self, method: str, path: str, body: dict | None = None, timeout: float = TIMEOUT_S) -> Response:
        guard(method, path)
        headers = {"Accept": "application/json", "User-Agent": "onemind-lab-walk"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(self.base + path, data=data, method=method.upper(), headers=headers)
        t0 = time.monotonic()
        try:
            with self.opener.open(req, timeout=timeout) as r:
                hdrs = {k.lower(): v for k, v in r.headers.items()}
                # A stream answers with headers and then never ends: the answer is enough.
                payload = b"" if "event-stream" in hdrs.get("content-type", "") else r.read(BODY_CAP)
                return Response(r.status, int((time.monotonic() - t0) * 1000), hdrs, payload)
        except urllib.error.HTTPError as e:
            payload = e.read(BODY_CAP) if e.fp else b""
            return Response(e.code, int((time.monotonic() - t0) * 1000),
                            {k.lower(): v for k, v in (e.headers or {}).items()}, payload)
        except (TimeoutError, ssl.SSLError, urllib.error.URLError, OSError) as e:
            reason = getattr(e, "reason", e)
            kind = "timeout" if isinstance(reason, TimeoutError) or "timed out" in str(reason) else f"connection: {type(reason).__name__}"
            return Response(0, int((time.monotonic() - t0) * 1000), {}, b"", kind)

    def preflight(self) -> None:
        """Ask the hub what this token may do; stop before the walk unless it is read-only."""
        r = self.request("GET", "/v1/me")
        if r.status != 200:
            raise SystemExit(f"lab-walk: GET /v1/me answered {r.status or r.error}; is the token valid?")
        check_least_privilege(json.loads(r.body or b"{}"))


# ---- the API walk ---------------------------------------------------------------------------------

@dataclass
class Result:
    kind: str                 # "api" or "page"
    method: str
    path: str
    status: int = 0
    ms: int = 0
    outcome: str = "pass"     # pass, fail, warn, skip
    error_class: str = ""     # http_5xx, timeout, connection, spec_mismatch, ...
    detail: str = ""
    extra: dict = field(default_factory=dict)


def plan_routes(spec: dict) -> tuple[list[tuple[str, dict]], list[Result]]:
    """GET routes to walk now, and the skipped ones (non-GET methods are never listed at all)."""
    walk, skipped = [], []
    for path, ops in sorted((spec.get("paths") or {}).items()):
        op = (ops or {}).get("get")
        if not isinstance(op, dict):
            continue
        params = [*(ops.get("parameters") or []), *(op.get("parameters") or [])]
        if any(p.get("in") == "query" and p.get("required") for p in params if isinstance(p, dict)):
            skipped.append(Result("api", "GET", path, outcome="skip", detail="required query parameter"))
        elif any(rx.search(path) for rx in SKIP_GET):
            skipped.append(Result("api", "GET", path, outcome="skip", detail="starts work or streams"))
        elif _streams(op):
            skipped.append(Result("api", "GET", path, outcome="skip", detail="event stream"))
        else:
            walk.append((path, op))
    return walk, skipped


def _streams(op: dict) -> bool:
    for resp in (op.get("responses") or {}).values():
        if isinstance(resp, dict) and "text/event-stream" in (resp.get("content") or {}):
            return True
    return False


ONE_PARAM_TAIL = re.compile(r"^(?P<parent>.+)/\{[^/{}]+\}$")


def first_id(body: bytes) -> str | None:
    """An id from a list answer: a JSON list, or {"items": [...]}; each item's id or name."""
    try:
        data = json.loads(body)
    except (ValueError, UnicodeDecodeError):
        return None
    if isinstance(data, dict):
        data = next((v for k in ("items", "data", "results") if isinstance(v := data.get(k), list)), None)
    if not isinstance(data, list) or not data or not isinstance(data[0], dict):
        return None
    v = data[0].get("id", data[0].get("name"))
    return str(v) if isinstance(v, (str, int)) and str(v) else None


def classify(method: str, path: str, op: dict, r: Response) -> Result:
    res = Result("api", method, path, r.status, r.ms)
    if r.error:
        res.outcome, res.error_class, res.detail = "fail", "timeout" if r.error == "timeout" else "connection", r.error
    elif r.status >= 500:
        res.outcome, res.error_class, res.detail = "fail", "http_5xx", _error_code(r)
    elif r.status in (404, 405):
        # The spec says the route exists for GET; the hub disagrees.
        res.outcome, res.error_class, res.detail = "fail", "spec_mismatch", f"{r.status} {_error_code(r)}".strip()
    elif r.status in (401, 403):
        res.outcome, res.error_class, res.detail = "warn", "denied", _error_code(r)
    elif str(r.status) not in (op.get("responses") or {}) and r.status >= 300:
        res.outcome, res.error_class, res.detail = "warn", "undocumented_status", _error_code(r)
    return res


def _error_code(r: Response) -> str:
    try:
        d = json.loads(r.body)
    except (ValueError, UnicodeDecodeError):
        return ""
    if isinstance(d, dict):
        e = d.get("error") if isinstance(d.get("error"), dict) else d
        return " ".join(str(e.get(k)) for k in ("code", "reason") if e.get(k))[:120]
    return ""


def walk_api(client: HubClient, spec_path: str) -> tuple[list[Result], dict | None]:
    r = client.request("GET", spec_path)
    if r.status != 200:
        return [Result("api", "GET", spec_path, r.status, r.ms, "fail", "spec_unavailable",
                       r.error or f"{r.status} {_error_code(r)}".strip())], None
    spec = json.loads(r.body)
    walk, results = plan_routes(spec)
    ids: dict[str, str] = {}
    later: list[tuple[str, dict]] = []
    for path, op in walk:
        if "{" in path:
            later.append((path, op))
            continue
        resp = client.request("GET", path)
        results.append(classify("GET", path, op, resp))
        if resp.status == 200 and (i := first_id(resp.body)):
            ids[path] = i
    for path, op in later:
        m = ONE_PARAM_TAIL.match(path)
        parent = m.group("parent") if m else None
        if not parent or "{" in parent or parent not in ids:
            results.append(Result("api", "GET", path, outcome="skip", detail="path parameter, no list id"))
            continue
        resp = client.request("GET", f"{parent}/{urllib.parse.quote(ids[parent], safe='')}")
        results.append(classify("GET", path, op, resp))
    return results, spec


# ---- the robot browser ----------------------------------------------------------------------------

SKIP_PAGES = {"/terminal"}  # opens a live shell on the box


def dashboard_pages(root: Path = ROOT) -> list[str]:
    """Every static dashboard screen path (dashboard/src/screens/*/screen.ts), no :param pages."""
    pages = set()
    for f in sorted((root / "dashboard" / "src" / "screens").glob("*/screen.ts")):
        m = re.search(r"\bpath:\s*'(/[^']*)'", f.read_text())
        if m and ":" not in m.group(1) and m.group(1) not in SKIP_PAGES:
            pages.add(m.group(1))
    return sorted(pages)


def browser_env(base: str, out: Path, page_file: Path, insecure_tls: bool, token: str) -> dict:
    """The robot browser's environment: the session token by env (never argv or a file), and none of the
    other secrets (GitHub token, credential file path)."""
    drop = ("LAB_WALK_GITHUB", "LAB_WALK_CREDENTIAL", "GH_", "GITHUB_TOKEN")
    env = {k: v for k, v in os.environ.items() if not k.startswith(drop)}
    env.update({"LAB_WALK_HUB_URL": base, "LAB_WALK_OUT": str(out), "LAB_WALK_PAGES": str(page_file),
                "LAB_WALK_INSECURE_TLS": "1" if insecure_tls else "0", "LAB_WALK_SESSION_TOKEN": token})
    return env


def walk_browser(base: str, out: Path, pages: list[str], insecure_tls: bool, token: str,
                 redact: Redactor) -> list[Result]:
    page_file = out / "pages.json"
    page_file.write_text(json.dumps(pages))
    env = browser_env(base, out, page_file, insecure_tls, token)
    proc = subprocess.run(["node", str(HERE / "browser.mjs")], env=env, capture_output=True, text=True,
                          timeout=60 * 30)
    (out / "browser.log").write_text(redact(proc.stdout + proc.stderr))
    try:
        rows = json.loads((out / "browser.json").read_text())
    except (OSError, ValueError):
        return [Result("page", "GET", "/", outcome="fail", error_class="browser_crashed",
                       detail=redact((proc.stderr or proc.stdout).strip().splitlines()[-1:] or ["no output"]))]
    return [Result(**redact.deep(row)) for row in rows]


# ---- fingerprints and GitHub issues ---------------------------------------------------------------

NOISE = re.compile(r"\b\d+(?:\.\d+)?\s*(?:ms|s)\b|\b[0-9a-f]{8,}\b|\d{4}-\d\d-\d\dT[\d:.]+Z?|:\d+:\d+\b")


def fingerprint(r: Result) -> str:
    """Stable across runs: what failed and how, never when, how slowly or with which ids."""
    return hashlib.sha256(f"{r.kind}|{r.method}|{r.path}|{r.error_class}".encode()).hexdigest()[:16]


def detail_hash(r: Result) -> str:
    """Changes only when the failure itself changed (status, error code, message text)."""
    norm = NOISE.sub("_", f"{r.status}|{r.detail}|{json.dumps(r.extra.get('errors', []), sort_keys=True)}")
    return hashlib.sha256(norm.encode()).hexdigest()[:16]


MARK_RX = {k: re.compile(rf"<!-- {k}: ([0-9a-f]{{16}}) -->") for k in (MARK_FP, MARK_DETAIL)}


def issue_title(r: Result) -> str:
    what = {"http_5xx": f"answers {r.status}", "timeout": "times out", "connection": "is unreachable",
            "spec_mismatch": f"is in the spec but answers {r.status}", "spec_unavailable": "spec not served",
            }.get(r.error_class, r.error_class.replace("_", " "))
    where = f"{r.method} {r.path}" if r.kind == "api" else f"page {r.path}"
    return quiet(f"lab-walk: {where} {what}")[:200]


def issue_body(r: Result, hub: str, run_url: str, redact: Redactor) -> str:
    lines = [f"The nightly lab walk (test/lab-walk) found this on the lab hub `{hub}`.", "",
             f"- **What:** `{r.method} {r.path}` ({r.kind})", f"- **Class:** {r.error_class}",
             f"- **Status:** {r.status or 'no answer'}", f"- **Latency:** {r.ms} ms",
             f"- **Run:** {run_url or 'local run'}", ""]
    if r.detail:
        lines += ["```", r.detail[:2000], "```", ""]
    for e in (r.extra.get("errors") or [])[:20]:
        lines.append(f"- {str(e)[:300]}")
    lines += ["", "The walk is read-only (GET only, no clicks besides navigation). It comments here when the failure "
              "changes; close this issue once the fix runs on the lab hub.", "",
              f"<!-- {MARK_FP}: {fingerprint(r)} -->", f"<!-- {MARK_DETAIL}: {detail_hash(r)} -->"]
    return quiet(redact("\n".join(lines)))


class GitHub:
    """Issue filing. Separate from HubClient: it writes to GitHub, never to the hub."""

    def __init__(self, token: str, repo: str, project: int, opener=None):
        self._token = token
        self.repo = repo
        self.project = project
        self.opener = opener or urllib.request.build_opener()

    def call(self, method: str, url: str, body: dict | None = None):
        req = urllib.request.Request(url if url.startswith("https://") else f"https://api.github.com{url}",
                                     data=json.dumps(body).encode() if body is not None else None, method=method,
                                     headers={"Authorization": f"Bearer {self._token}", "Accept": "application/vnd.github+json",
                                              "User-Agent": "onemind-lab-walk", "X-GitHub-Api-Version": "2022-11-28"})
        with self.opener.open(req, timeout=30) as r:
            raw = r.read()
            return json.loads(raw) if raw else None

    def open_issues(self) -> list[dict]:
        out, page = [], 1
        while True:
            batch = self.call("GET", f"/repos/{self.repo}/issues?state=open&labels={LABEL}&per_page=100&page={page}")
            out += [i for i in batch if "pull_request" not in i]
            if len(batch) < 100:
                return out
            page += 1

    def comments(self, number: int) -> list[dict]:
        return self.call("GET", f"/repos/{self.repo}/issues/{number}/comments?per_page=100")

    def ensure_label(self) -> None:
        try:
            self.call("GET", f"/repos/{self.repo}/labels/{LABEL}")
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
            self.call("POST", f"/repos/{self.repo}/labels",
                      {"name": LABEL, "color": "5319e7", "description": "Found by the nightly lab walk (test/lab-walk)"})

    def create(self, title: str, body: str) -> dict:
        return self.call("POST", f"/repos/{self.repo}/issues", {"title": title, "body": body, "labels": [LABEL]})

    def comment(self, number: int, body: str) -> None:
        self.call("POST", f"/repos/{self.repo}/issues/{number}/comments", {"body": body})

    def add_to_project(self, node_id: str) -> None:
        owner = self.repo.split("/")[0]
        q = ("query($o:String!,$n:Int!){organization(login:$o){projectV2(number:$n){id}}}")
        d = self.call("POST", "/graphql", {"query": q, "variables": {"o": owner, "n": self.project}})
        pid = (((d or {}).get("data") or {}).get("organization") or {}).get("projectV2", {}) or {}
        if not pid.get("id"):
            raise RuntimeError(f"project {self.project} not found for {owner}")
        m = "mutation($p:ID!,$c:ID!){addProjectV2ItemById(input:{projectId:$p,contentId:$c}){item{id}}}"
        self.call("POST", "/graphql", {"query": m, "variables": {"p": pid["id"], "c": node_id}})


def last_marker(texts: list[str], key: str) -> str | None:
    found = None
    for t in texts:
        for m in MARK_RX[key].finditer(t or ""):
            found = m.group(1)
    return found


def file_issues(gh: GitHub, failures: list[Result], hub: str, run_url: str, redact: Redactor,
                limit: int = MAX_NEW_ISSUES) -> dict:
    """One open issue per fingerprint: create new ones, comment when the failure changed, else nothing."""
    gh.ensure_label()
    known: dict[str, dict] = {}
    for issue in gh.open_issues():
        fp = last_marker([issue.get("body") or ""], MARK_FP)
        if fp:
            known.setdefault(fp, issue)
    report = {"new": [], "updated": [], "unchanged": [], "held": [], "errors": []}
    seen = set()
    for r in failures:
        fp = fingerprint(r)
        if fp in seen:
            continue
        seen.add(fp)
        try:
            if fp in known:
                issue = known[fp]
                texts = [issue.get("body") or ""] + [c.get("body") or "" for c in gh.comments(issue["number"])]
                if last_marker(texts, MARK_DETAIL) == detail_hash(r):
                    report["unchanged"].append(issue["number"])
                    continue
                gh.comment(issue["number"], "The failure changed in tonight's lab walk:\n\n" + issue_body(r, hub, run_url, redact))
                report["updated"].append(issue["number"])
            elif len(report["new"]) >= limit:
                report["held"].append(issue_title(r))
            else:
                issue = gh.create(issue_title(r), issue_body(r, hub, run_url, redact))
                report["new"].append((issue["number"], issue_title(r)))
                try:
                    gh.add_to_project(issue["node_id"])
                except Exception as e:  # noqa: BLE001 - the issue exists; the board is best effort
                    report["errors"].append(redact(f"project add for issue {issue['number']}: {e}"))
        except urllib.error.HTTPError as e:
            report["errors"].append(redact(f"{issue_title(r)}: GitHub answered {e.code}"))
    return report


# ---- the morning summary --------------------------------------------------------------------------

def summary(results: list[Result], hub: str, issues: dict | None, started: str, run_url: str) -> str:
    def count(kind, outcome):
        return sum(1 for r in results if r.kind == kind and r.outcome == outcome)
    out = [f"# Lab walk {started}", "", f"Hub: `{hub}`" + (f" · run: {run_url}" if run_url else ""), "",
           "| | pass | fail | warn | skip |", "|---|---|---|---|---|"]
    for kind, label in (("api", "API GET routes"), ("page", "Dashboard pages")):
        out.append(f"| {label} | {count(kind, 'pass')} | {count(kind, 'fail')} | {count(kind, 'warn')} | {count(kind, 'skip')} |")
    fails = [r for r in results if r.outcome == "fail"]
    out += ["", f"## Failures ({len(fails)})", ""]
    out += [f"- `{r.method} {r.path}` {r.error_class} {r.status or ''} {r.detail[:120]}".rstrip() for r in fails[:50]] or ["None."]
    if issues is not None:
        out += ["", "## Issues", ""]
        out += [f"- new: issue {n}, {t}" for n, t in issues["new"]] or ["- no new issues"]
        if issues["updated"]:
            out.append("- updated (failure changed): " + ", ".join(f"issue {n}" for n in issues["updated"]))
        if issues["unchanged"]:
            out.append(f"- still open, unchanged: {len(issues['unchanged'])}")
        if issues["held"]:
            out.append(f"- held back (over {MAX_NEW_ISSUES} new in one run): {len(issues['held'])}")
        out += [f"- error: {e}" for e in issues["errors"]]
    else:
        out += ["", "Issues: not filed (summary-only mode; LAB_WALK_FILE_ISSUES=1 and a GitHub token switch it on)."]
    timed = sorted((r for r in results if r.outcome != "skip" and r.ms), key=lambda r: r.ms, reverse=True)[:10]
    out += ["", "## Slowest", "", "| what | ms |", "|---|---|"]
    out += [f"| {r.kind} `{r.path}` | {r.ms}{' (slow)' if r.ms >= SLOW_MS else ''} |" for r in timed]
    return quiet("\n".join(out)) + "\n"


def github_token(env) -> str | None:
    if env.get("LAB_WALK_GITHUB_TOKEN"):
        return env["LAB_WALK_GITHUB_TOKEN"]
    if f := env.get("LAB_WALK_GITHUB_TOKEN_FILE"):
        return Path(f).read_text().strip() or None
    return None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=Path(os.environ.get("LAB_WALK_OUT", "lab-walk-out")))
    ap.add_argument("--spec-path", default="/openapi.json")
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--no-issues", action="store_true")
    a = ap.parse_args(argv)
    env = os.environ
    hub = env.get("LAB_WALK_HUB_URL", "").rstrip("/")
    if not hub.startswith(("https://", "http://")):
        print("lab-walk: set LAB_WALK_HUB_URL to the hub's address", file=sys.stderr)
        return 2
    insecure = env.get("LAB_WALK_INSECURE_TLS") == "1"
    token = read_token(env)
    redact = Redactor([token])
    # Summary only unless issue filing is switched on (decision 2026-12-13: no GitHub token yet).
    gh_token = github_token(env) if env.get("LAB_WALK_FILE_ISSUES") == "1" and not a.no_issues else None
    redact.add(gh_token)
    a.out.mkdir(parents=True, exist_ok=True)
    started = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime())
    run_url = ""
    if env.get("GITHUB_RUN_ID") and env.get("GITHUB_SERVER_URL") and env.get("GITHUB_REPOSITORY"):
        run_url = f"{env['GITHUB_SERVER_URL']}/{env['GITHUB_REPOSITORY']}/actions/runs/{env['GITHUB_RUN_ID']}"

    client = HubClient(hub, insecure)
    client.token = token
    client.preflight()
    results, _ = walk_api(client, a.spec_path)
    if not a.no_browser:
        results += walk_browser(hub, a.out, dashboard_pages(), insecure, token, redact)

    failures = [r for r in results if r.outcome == "fail"]
    issues = None
    if gh_token:
        gh = GitHub(gh_token, env.get("LAB_WALK_REPO", "onemindos/ONEMINDOS"), int(env.get("LAB_WALK_PROJECT", "2")))
        issues = file_issues(gh, failures, hub, run_url, redact)
    (a.out / "results.json").write_text(redact(json.dumps([asdict(r) for r in results], indent=1)))
    text = redact(summary(results, hub, issues, started, run_url))
    (a.out / "SUMMARY.md").write_text(text)
    if dest := env.get("LAB_WALK_SUMMARY_PATH"):
        Path(dest).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(a.out / "SUMMARY.md", dest)
    print(text)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
