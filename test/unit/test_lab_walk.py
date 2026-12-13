# SPDX-License-Identifier: Apache-2.0
"""test/lab-walk: the nightly read-only walk of the lab hub.

Locks in the three promises the walk makes to the founder (lab tooling approved 2026-12-13):
  - read-only: the hub client refuses every non-GET request before anything is sent (password sign-in
    and sign-out are the only exceptions, and only in password mode), and the robot browser aborts writes;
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

    def test_sign_in_and_out_only_in_password_mode(self):
        for path in ("/v1/auth/login", "/v1/auth/logout"):
            with self.assertRaises(lw.ReadOnlyViolation):
                lw.guard("POST", path)
            lw.guard("POST", path, password_mode=True)
            lw.guard("POST", path + "?x=1", password_mode=True)

    def test_password_mode_allows_nothing_else(self):
        for m, path in (("POST", "/v1/apps"), ("PUT", "/v1/auth/login"), ("DELETE", "/v1/auth/logout"),
                        ("POST", "/v1/auth/login/options"), ("POST", "/v1/tokens"), ("POST", "/v1/auth/password")):
            with self.assertRaises(lw.ReadOnlyViolation, msg=f"{m} {path}"):
                lw.guard(m, path, password_mode=True)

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
        c = lw.read_credential(self.write(TOKEN + "\n", 0o400))
        self.assertEqual((c.token, c.password_mode), (TOKEN, False))

    def test_password_file(self):
        c = lw.read_credential(self.write('{"username": "legacy", "password": "pw-1234"}', 0o600))
        self.assertEqual((c.username, c.password, c.password_mode), ("legacy", "pw-1234", True))

    def test_readable_by_others_is_refused(self):
        for mode in (0o644, 0o640, 0o604):
            with self.assertRaises(SystemExit, msg=oct(mode)) as e:
                lw.read_credential(self.write(TOKEN, mode))
            self.assertNotIn(TOKEN, str(e.exception))

    def test_missing_setting(self):
        with self.assertRaises(SystemExit):
            lw.read_credential({})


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
                     "Environment=LAB_WALK_GITHUB_TOKEN_FILE=%d/github", "NoNewPrivileges=yes", "ProtectSystem=strict"):
            self.assertIn(line, unit)
        self.assertNotIn("User=root", unit)
        self.assertNotRegex(unit, r"(?im)^Environment=LAB_WALK_GITHUB_TOKEN=")

    def test_workflow_template(self):
        import yaml
        d = yaml.safe_load((ROOT / "test" / "lab-walk" / "lab-walk.workflow.yml").read_text())
        on = d.get(True) or d.get("on")
        self.assertEqual(set(on), {"schedule", "workflow_dispatch"}, "never a pull-request trigger on a self-hosted runner")
        self.assertEqual(d["permissions"], {"contents": "read"})
        job = d["jobs"]["walk"]
        self.assertEqual(job["if"], "${{ vars.LAB_WALK == 'on' }}")
        self.assertNotIn("secrets.", json.dumps(d))
        self.assertFalse((ROOT / ".github" / "workflows" / "lab-walk.yml").exists() and "onemind-labwalk" not in
                         (ROOT / "test" / "unit" / "test_kvm_runner_policy.py").read_text(),
                         "activating the workflow needs the reviewed runner-label exception in the policy tests")


if __name__ == "__main__":
    unittest.main()
