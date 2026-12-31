# SPDX-License-Identifier: Apache-2.0
"""test/lab-walk: the nightly read-only walk of the lab hub.

Locks in the three promises the walk makes to the founder (lab tooling approved 2026-12-13):
  - least privilege: the token holds only the gateway's read scopes, 30 days, and the walk stops at start when
    GET /v1/me says it can do more (the gateway side is core/tests/test_lab_walk_token.py);
  - read-only: the hub client refuses every non-GET request before anything is sent, with no exception, and
    the robot browser aborts writes;
  - one issue per failure: a fingerprint that stays the same across runs, and a comment only when the
    failure itself changed;
  - no secret leaves the run: the credential, session and GitHub tokens are redacted from every string
    written out, and the robot browser never gets the GitHub token or the credential file.
"""
import importlib.util
import io
import json
import os
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("lab_walk", ROOT / "test" / "lab-walk" / "lab_walk.py")
lw = importlib.util.module_from_spec(spec)
sys.modules["lab_walk"] = lw  # dataclasses look their module up while the class is built
spec.loader.exec_module(lw)

TOKEN = "om_pat_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8S9t0uv"
GH = "ghp_" + "Z" * 36


class FakeResp(io.BytesIO):
    def __init__(self, status=200, body=b"", headers=None):
        super().__init__(body)
        self.status = status
        self.headers = headers or {"Content-Type": "application/json"}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class FakeOpener:
    """Answers by path; records every request it was asked to send."""

    def __init__(self, routes):
        self.routes = routes
        self.sent = []

    def open(self, req, timeout=None):
        path = req.full_url.split("://", 1)[1].split("/", 1)[1]
        self.sent.append((req.get_method(), "/" + path, dict(req.header_items())))
        status, body = self.routes.get("/" + path, (404, b'{"error":{"code":"not_found"}}'))
        if status >= 400:
            raise urllib.error.HTTPError(req.full_url, status, "x", {"Content-Type": "application/json"}, io.BytesIO(body))
        return FakeResp(status, body)


SPEC = {"paths": {
    "/v1/apps": {"get": {"responses": {"200": {}}}, "post": {"responses": {"201": {}}}},
    "/v1/apps/{app_id}": {"get": {"responses": {"200": {}}}, "delete": {"responses": {"204": {}}}},
    "/v1/nodes/{node}/logs/{n}": {"get": {"responses": {"200": {}}}},
    "/v1/broken": {"get": {"responses": {"200": {}}}},
    "/v1/gone": {"get": {"responses": {"200": {}}}},
    "/v1/search": {"get": {"parameters": [{"in": "query", "name": "q", "required": True}], "responses": {}}},
    "/v1/events/stream": {"get": {"responses": {"200": {}}}},
    "/v1/system/diagnostics": {"get": {"responses": {"200": {}}}},
    "/v1/feed": {"get": {"responses": {"200": {"content": {"text/event-stream": {}}}}}},
    "/v1/auth/logout": {"post": {"responses": {"204": {}}}},
}}


def routes():
    return {
        "/openapi.json": (200, json.dumps(SPEC).encode()),
        "/v1/apps": (200, b'[{"id": "notes"}]'),
        "/v1/apps/notes": (200, b"{}"),
        "/v1/broken": (500, b'{"error":{"code":"internal","reason":"db"}}'),
    }


class ReadOnlyGuard(unittest.TestCase):
    def test_reads_pass(self):
        for m in ("GET", "get", "HEAD"):
            lw.guard(m, "/v1/apps")

    def test_every_write_is_refused(self):
        for m in ("POST", "PUT", "PATCH", "DELETE", "OPTIONS", "TRACE", "CONNECT"):
            with self.assertRaises(lw.ReadOnlyViolation, msg=m):
                lw.guard(m, "/v1/apps")

    def test_no_exception_for_sign_in(self):
        for m, path in (("POST", "/v1/auth/login"), ("POST", "/v1/auth/logout"), ("POST", "/v1/auth/login?x=1"),
                        ("POST", "/v1/tokens"), ("POST", "/v1/auth/password"), ("PATCH", "/v1/me")):
            with self.assertRaises(lw.ReadOnlyViolation, msg=f"{m} {path}"):
                lw.guard(m, path)

    def test_client_refuses_before_sending(self):
        opener = FakeOpener(routes())
        c = lw.HubClient("https://hub.example", opener=opener)
        for m in ("POST", "PUT", "PATCH", "DELETE"):
            with self.assertRaises(lw.ReadOnlyViolation):
                c.request(m, "/v1/apps", {"x": 1})
        self.assertEqual(opener.sent, [], "a refused request must never reach the network")

    def test_walk_sends_only_gets(self):
        opener = FakeOpener(routes())
        c = lw.HubClient("https://hub.example", opener=opener)
        c.token = TOKEN
        lw.walk_api(c, "/openapi.json")
        self.assertTrue(opener.sent)
        self.assertEqual({m for m, _, _ in opener.sent}, {"GET"})

    def test_browser_aborts_every_non_get(self):
        src = (ROOT / "test" / "lab-walk" / "browser.mjs").read_text()
        self.assertIn("const SAFE = new Set(['GET', 'HEAD', 'OPTIONS']);", src)
        self.assertIn("route.abort(", src)
        for verb in (".click(", ".dblclick(", ".tap(", ".fill(", ".press(", ".check(", ".submit(", "selectOption(",
                     "setInputFiles(", "keyboard.", "mouse.", "dispatchEvent("):
            self.assertNotIn(verb, src, f"the robot browser navigates only; found {verb}")


class ApiWalk(unittest.TestCase):
    def walk(self):
        c = lw.HubClient("https://hub.example", opener=FakeOpener(routes()))
        c.token = TOKEN
        results, _ = lw.walk_api(c, "/openapi.json")
        return {r.path: r for r in results}

    def test_outcomes(self):
        r = self.walk()
        self.assertEqual(r["/v1/apps"].outcome, "pass")
        self.assertEqual((r["/v1/broken"].outcome, r["/v1/broken"].error_class), ("fail", "http_5xx"))
        self.assertIn("internal", r["/v1/broken"].detail)
        self.assertEqual((r["/v1/gone"].outcome, r["/v1/gone"].error_class), ("fail", "spec_mismatch"))

    def test_path_parameter_filled_from_a_list(self):
        r = self.walk()
        self.assertEqual(r["/v1/apps/{app_id}"].outcome, "pass")
        self.assertEqual(r["/v1/nodes/{node}/logs/{n}"].outcome, "skip")

    def test_skips(self):
        r = self.walk()
        for p in ("/v1/search", "/v1/events/stream", "/v1/system/diagnostics", "/v1/feed"):
            self.assertEqual(r[p].outcome, "skip", p)
        self.assertNotIn("/v1/auth/logout", r, "POST-only routes are never walked")

    def test_timeout_and_unreachable_spec(self):
        class Dead:
            def open(self, req, timeout=None):
                raise urllib.error.URLError(TimeoutError("timed out"))
        c = lw.HubClient("https://hub.example", opener=Dead())
        results, spec_doc = lw.walk_api(c, "/openapi.json")
        self.assertIsNone(spec_doc)
        self.assertEqual((results[0].outcome, results[0].error_class), ("fail", "spec_unavailable"))
        self.assertEqual(results[0].detail, "timeout")


class Fingerprint(unittest.TestCase):
    def r(self, **kw):
        base = dict(kind="api", method="GET", path="/v1/broken", status=500, ms=120, outcome="fail",
                    error_class="http_5xx", detail="internal db")
        base.update(kw)
        return lw.Result(**base)

    def test_stable_across_runs(self):
        a = self.r()
        b = self.r(ms=9000, detail="internal db at 2026-12-14T03:00:01Z took 812 ms id 0a1b2c3d4e5f")
        self.assertEqual(lw.fingerprint(a), lw.fingerprint(b))
        self.assertRegex(lw.fingerprint(a), r"^[0-9a-f]{16}$")

    def test_differs_by_what_failed(self):
        a = lw.fingerprint(self.r())
        self.assertNotEqual(a, lw.fingerprint(self.r(path="/v1/other")))
        self.assertNotEqual(a, lw.fingerprint(self.r(error_class="timeout")))
        self.assertNotEqual(a, lw.fingerprint(self.r(kind="page")))

    def test_detail_hash_ignores_noise_but_sees_changes(self):
        a = self.r(detail="internal db took 120 ms at 2026-12-14T03:00:01Z")
        b = self.r(ms=999, detail="internal db took 870 ms at 2026-12-15T03:00:09Z")
        self.assertEqual(lw.detail_hash(a), lw.detail_hash(b))
        self.assertNotEqual(lw.detail_hash(a), lw.detail_hash(self.r(status=502, detail=a.detail)))
        self.assertNotEqual(lw.detail_hash(a), lw.detail_hash(self.r(detail="upstream unavailable")))

    def test_body_carries_both_markers(self):
        body = lw.issue_body(self.r(), "https://hub.example", "", lw.Redactor())
        self.assertEqual(lw.last_marker([body], lw.MARK_FP), lw.fingerprint(self.r()))
        self.assertEqual(lw.last_marker([body], lw.MARK_DETAIL), lw.detail_hash(self.r()))


class FakeGitHub:
    def __init__(self, issues):
        self.issues = issues
        self.created, self.commented, self.projected = [], [], []

    def ensure_label(self):
        pass

    def open_issues(self):
        return self.issues

    def comments(self, n):
        return [{"body": c} for num, c in self.commented if num == n]

    def create(self, title, body):
        n = 100 + len(self.created)
        self.created.append((title, body))
        return {"number": n, "node_id": f"I_{n}"}

    def comment(self, n, body):
        self.commented.append((n, body))

    def add_to_project(self, node_id):
        self.projected.append(node_id)


class IssueDedup(unittest.TestCase):
    def fail(self, path="/v1/broken", status=500, detail="internal"):
        return lw.Result("api", "GET", path, status, 10, "fail", "http_5xx", detail)

    def test_new_failure_opens_one_issue_on_the_project(self):
        gh = FakeGitHub([])
        rep = lw.file_issues(gh, [self.fail(), self.fail()], "https://hub.example", "", lw.Redactor())
        self.assertEqual(len(gh.created), 1)
        self.assertEqual(gh.projected, ["I_100"])
        self.assertEqual(len(rep["new"]), 1)

    def test_same_failure_is_left_alone(self):
        open_issue = {"number": 7, "body": lw.issue_body(self.fail(), "h", "", lw.Redactor())}
        gh = FakeGitHub([open_issue])
        rep = lw.file_issues(gh, [self.fail()], "h", "", lw.Redactor())
        self.assertEqual((gh.created, gh.commented), ([], []))
        self.assertEqual(rep["unchanged"], [7])

    def test_changed_failure_gets_one_comment(self):
        gh = FakeGitHub([{"number": 7, "body": lw.issue_body(self.fail(), "h", "", lw.Redactor())}])
        lw.file_issues(gh, [self.fail(status=502, detail="bad gateway")], "h", "", lw.Redactor())
        self.assertEqual([n for n, _ in gh.commented], [7])
        self.assertEqual(gh.created, [])
        # The next night with the same changed failure: the comment's marker counts, no second comment.
        lw.file_issues(gh, [self.fail(status=502, detail="bad gateway")], "h", "", lw.Redactor())
        self.assertEqual(len(gh.commented), 1)

    def test_new_issues_are_capped(self):
        gh = FakeGitHub([])
        rep = lw.file_issues(gh, [self.fail(path=f"/v1/x{i}") for i in range(5)], "h", "", lw.Redactor(), limit=2)
        self.assertEqual(len(gh.created), 2)
        self.assertEqual(len(rep["held"]), 3)


class Redaction(unittest.TestCase):
    def test_tokens_are_removed(self):
        red = lw.Redactor([TOKEN, "hunter2-lab-password"])
        text = (f"Authorization: Bearer {TOKEN} gh={GH} pat github_pat_{'a' * 30} "
                f'{{"password": "hunter2-lab-password", "access_token": "eyJabcdefghij.klmnopqrstu.vwx"}} '
                f"om_agt_{'q' * 40}")
        out = red(text)
        for secret in (TOKEN, GH, "github_pat_", "hunter2-lab-password", "eyJabcdefghij", "om_agt_"):
            self.assertNotIn(secret, out)
        self.assertIn("[redacted]", out)

    def test_unknown_token_shapes_are_still_caught(self):
        out = lw.Redactor()(f"bearer {TOKEN[:20]}xyz and token={'k' * 12}")
        self.assertNotIn(TOKEN[:20], out)
        self.assertNotIn("k" * 12, out)

    def test_deep_and_written_outputs(self):
        red = lw.Redactor([TOKEN])
        self.assertEqual(red.deep({"a": [f"x {TOKEN}"], "n": 3}), {"a": ["x [redacted]"], "n": 3})
        r = lw.Result("page", "GET", "/", 0, 5, "fail", "console_errors", f"console: bad {TOKEN}",
                      {"errors": [f"uncaught: {TOKEN}"]})
        self.assertNotIn(TOKEN, lw.issue_body(r, "h", "", red))
        self.assertNotIn(TOKEN, red(lw.summary([r], "h", None, "now", "")))

    def test_browser_gets_no_other_secret(self):
        keep = dict(os.environ)
        try:
            os.environ.update({"LAB_WALK_GITHUB_TOKEN": GH, "LAB_WALK_CREDENTIAL_FILE": "/root/cred", "GH_TOKEN": GH,
                               "GITHUB_TOKEN": GH})
            env = lw.browser_env("https://h", Path("/o"), Path("/o/p.json"), False, TOKEN)
        finally:
            os.environ.clear()
            os.environ.update(keep)
        self.assertNotIn(GH, env.values())
        self.assertNotIn("LAB_WALK_CREDENTIAL_FILE", env)
        self.assertEqual(env["LAB_WALK_SESSION_TOKEN"], TOKEN)

    def test_browser_scrubs_its_own_output(self):
        src = (ROOT / "test" / "lab-walk" / "browser.mjs").read_text()
        self.assertIn("delete process.env.LAB_WALK_SESSION_TOKEN", src)
        self.assertNotIn("tracing.start", src)  # no Playwright trace: it would hold the token
        for sink in ("console: ${scrub(", "uncaught: ${scrub(", "not ready: ${scrub("):
            self.assertIn(sink, src)


class Credential(unittest.TestCase):
    def write(self, text, mode):
        d = tempfile.mkdtemp()
        p = Path(d) / "cred"
        p.write_text(text)
        os.chmod(p, mode)
        return {"LAB_WALK_CREDENTIAL_FILE": str(p)}

    def test_token_file(self):
        self.assertEqual(lw.read_token(self.write(TOKEN + "\n", 0o400)), TOKEN)

    def test_no_password_mode(self):
        with self.assertRaises(SystemExit) as e:
            lw.read_token(self.write('{"username": "legacy", "password": "pw-1234"}', 0o400))
        self.assertNotIn("pw-1234", str(e.exception))

    def test_readable_by_others_is_refused(self):
        for mode in (0o644, 0o640, 0o604):
            with self.assertRaises(SystemExit, msg=oct(mode)) as e:
                lw.read_token(self.write(TOKEN, mode))
            self.assertNotIn(TOKEN, str(e.exception))

    def test_missing_setting(self):
        with self.assertRaises(SystemExit):
            lw.read_token({})


class LeastPrivilege(unittest.TestCase):
    """check_least_privilege reads GET /v1/me: an API token with only WALK_SCOPES, at most 31 days."""
    NOW = 1_800_000_000.0  # 2027-01-15

    def me(self, scopes=None, days=30, session=None, name="nightly-walk", expires=True):
        from datetime import datetime, timezone
        at = datetime.fromtimestamp(self.NOW + days * 86400, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        return {"scopes": list(lw.WALK_SCOPES) if scopes is None else scopes, "session": session,
                "token": {"name": name, "expires_at": at if expires else None}}

    def test_the_walk_token_passes(self):
        lw.check_least_privilege(self.me(), now=self.NOW)
        lw.check_least_privilege(self.me(scopes=["instance:read", "actions:read:own"]), now=self.NOW)

    def test_any_write_scope_stops_the_walk(self):
        for extra in ("*", "actions:approve", "actions:request", "files:use", "users:admin", "tokens:self",
                      "data:write", "v0", "agents:prompt", "notifications:write"):
            with self.assertRaises(lw.NotLeastPrivilege, msg=extra) as e:
                lw.check_least_privilege(self.me(scopes=[*lw.WALK_SCOPES, extra]), now=self.NOW)
            self.assertIn(extra, str(e.exception))

    def test_sessions_long_lived_and_foreign_tokens_stop_the_walk(self):
        for me in (self.me(session={"id": "s"}), {**self.me(), "token": None}, self.me(days=90),
                   self.me(expires=False), self.me(name="script"), self.me(scopes=[])):
            with self.assertRaises(lw.NotLeastPrivilege, msg=str(me)):
                lw.check_least_privilege(me, now=self.NOW)

    def test_walk_scopes_are_the_gateways_read_scopes(self):
        src = (ROOT / "core" / "onemind_core" / "scope_rules.py").read_text()
        block = src.split("BASE_SCOPES = frozenset({", 1)[1].split("})", 1)[0]
        base = set(__import__("re").findall(r'"([a-z-]+:[a-z-]+)"', block))
        self.assertEqual(set(lw.WALK_SCOPES), {x for x in base if x.endswith(":read")})

    def test_preflight_runs_before_the_walk_and_stops_it(self):
        me = json.dumps(self.me(scopes=["*"])).encode()
        opener = FakeOpener({**routes(), "/v1/me": (200, me)})
        c = lw.HubClient("https://hub.example", opener=opener)
        c.token = TOKEN
        with self.assertRaises(lw.NotLeastPrivilege):
            c.preflight()
        self.assertEqual([p for _, p, _ in opener.sent], ["/v1/me"], "nothing else is asked before the check")

    def test_main_stops_before_walking(self):
        src = (ROOT / "test" / "lab-walk" / "lab_walk.py").read_text()
        self.assertLess(src.index("client.preflight()"), src.index("results, _ = walk_api(client"))

    def test_issue_filing_is_off_without_the_switch(self):
        src = (ROOT / "test" / "lab-walk" / "lab_walk.py").read_text()
        self.assertIn('env.get("LAB_WALK_FILE_ISSUES") == "1"', src)


class PagesAndSummary(unittest.TestCase):
    def test_dashboard_pages(self):
        pages = lw.dashboard_pages()
        self.assertIn("/", pages)
        self.assertIn("/settings", pages)
        self.assertFalse([p for p in pages if ":" in p])
        self.assertNotIn("/terminal", pages)

    def test_summary(self):
        rs = [lw.Result("api", "GET", "/v1/a", 200, 3000), lw.Result("api", "GET", "/v1/b", 500, 5, "fail", "http_5xx"),
              lw.Result("page", "GET", "/", 200, 800), lw.Result("api", "GET", "/v1/c", outcome="skip")]
        text = lw.summary(rs, "https://h", {"new": [(12, "lab-walk: x")], "updated": [], "unchanged": [3],
                                            "held": [], "errors": []}, "2026-12-14 08:00 UTC", "")
        self.assertIn("| API GET routes | 1 | 1 | 0 | 1 |", text)
        self.assertIn("| Dashboard pages | 1 | 0 | 0 | 0 |", text)
        self.assertIn("issue 12", text)
        self.assertIn("3000 (slow)", text)
        self.assertNotIn("#12", text)


class Schedule(unittest.TestCase):
    """The two ways DevOps may schedule it keep the walker unprivileged and the secrets out of the repo."""

    def test_systemd_unit(self):
        unit = (ROOT / "test" / "lab-walk" / "systemd" / "onemind-lab-walk.service").read_text()
        for line in ("DynamicUser=yes", "LoadCredential=hub:", "Environment=LAB_WALK_CREDENTIAL_FILE=%d/hub",
                     "NoNewPrivileges=yes", "ProtectSystem=strict"):
            self.assertIn(line, unit)
        self.assertNotIn("User=root", unit)
        # Summary only until a GitHub token is approved: no GitHub credential and no issue switch is active.
        active = [ln for ln in unit.splitlines() if not ln.startswith("#")]
        self.assertFalse([ln for ln in active if "GITHUB" in ln or "LAB_WALK_FILE_ISSUES" in ln], active)

    def test_no_workflow(self):
        # Decision 2026-12-13: the systemd timer in a lab VM; no self-hosted runner, no runner-policy change.
        self.assertFalse((ROOT / ".github" / "workflows" / "lab-walk.yml").exists())


if __name__ == "__main__":
    unittest.main()
