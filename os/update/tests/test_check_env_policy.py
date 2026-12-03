# SPDX-License-Identifier: Apache-2.0
"""os/update/check-env-policy.py (second review V-1611-4): rauc-signing must be restricted to `main` before the
nightly reads a RAUC secret. Stdlib only; the GitHub API answers are the documented shapes
(GET /repos/{repo}/environments/{name} and .../deployment-branch-policies)."""
import contextlib, io, json, os, sys, threading, unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _load import load  # noqa: E402

cep = load("check-env-policy")

CUSTOM = {"name": "rauc-signing", "deployment_branch_policy": {"protected_branches": False, "custom_branch_policies": True}}
MAIN_ONLY = {"total_count": 1, "branch_policies": [{"id": 1, "name": "main", "type": "branch"}]}


class Verdict(unittest.TestCase):
    def test_only_main_passes(self):
        self.assertEqual(cep.verdict(CUSTOM, MAIN_ONLY)[0], True)
        self.assertEqual(cep.verdict(CUSTOM, {"branch_policies": [{"name": "main"}]})[0], True)   # type defaults to branch

    def test_everything_else_fails(self):
        cases = {
            "missing": (None, None),
            "auto-created, no policy": ({"name": "rauc-signing", "deployment_branch_policy": None}, None),
            "protected branches": ({"deployment_branch_policy": {"protected_branches": True, "custom_branch_policies": False}}, None),
            "neither": ({"deployment_branch_policy": {"protected_branches": False, "custom_branch_policies": False}}, None),
            "no rules listed": (CUSTOM, {"branch_policies": []}),
            "rules unreadable": (CUSTOM, None),
            "main and another": (CUSTOM, {"branch_policies": [{"name": "main"}, {"name": "dev"}]}),
            "a pattern": (CUSTOM, {"branch_policies": [{"name": "*"}]}),
            "main as a tag": (CUSTOM, {"branch_policies": [{"name": "main", "type": "tag"}]}),
            "main twice": (CUSTOM, {"branch_policies": [{"name": "main"}, {"name": "main"}]}),
            "another branch": (CUSTOM, {"branch_policies": [{"name": "release"}]}),
        }
        for why, (env, pols) in cases.items():
            ok, msg = cep.verdict(env, pols)
            self.assertFalse(ok, why)
            self.assertTrue(msg, why)


class Main(unittest.TestCase):
    """The real HTTP path against a local stand-in for the GitHub API."""

    def serve(self, routes):
        seen = []

        class H(BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append((self.path, self.headers.get("Authorization")))
                body = routes.get(self.path.split("?")[0])
                self.send_response(404 if body is None else 200)
                self.end_headers()
                self.wfile.write(json.dumps(body or {"message": "Not Found"}).encode())

            def log_message(self, *a):
                pass

        srv = HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return f"http://127.0.0.1:{srv.server_port}", seen

    def run_main(self, api, token="t0k"):
        env = {"GITHUB_REPOSITORY": "o/r", "GITHUB_API_URL": api, "GH_TOKEN": token}
        out = io.StringIO()
        with mock.patch.dict(os.environ, env, clear=False), contextlib.redirect_stdout(out):
            rc = cep.main(["rauc-signing"])
        return rc, out.getvalue()

    def test_main_only_exits_zero(self):
        base = "/repos/o/r/environments/rauc-signing"
        api, seen = self.serve({base: CUSTOM, base + "/deployment-branch-policies": MAIN_ONLY})
        rc, out = self.run_main(api)
        self.assertEqual(rc, 0, out)
        self.assertEqual(seen[0], (base, "Bearer t0k"))

    def test_missing_or_open_environment_fails_with_an_error_annotation(self):
        api, _ = self.serve({})
        rc, out = self.run_main(api)
        self.assertEqual(rc, 1)
        self.assertIn("::error::rauc-signing", out)
        base = "/repos/o/r/environments/rauc-signing"
        api, _ = self.serve({base: {"deployment_branch_policy": None}})
        self.assertEqual(self.run_main(api)[0], 1)

    def test_no_token_or_no_api_counts_as_not_restricted(self):
        self.assertEqual(self.run_main("http://127.0.0.1:9", token="")[0], 2)
        with mock.patch.dict(os.environ, {"GITHUB_TOKEN": ""}):
            self.assertEqual(self.run_main("http://127.0.0.1:9")[0], 2)      # nothing listens: unreadable


if __name__ == "__main__":
    unittest.main()
