# SPDX-License-Identifier: Apache-2.0
"""Offline checks of the network harness's first proxy-app filing."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import shlex
import unittest


SOURCE = Path(__file__).resolve().parents[2] / "test/net/two_vm.py"
SPEC = importlib.util.spec_from_file_location("two_vm", SOURCE)
HARNESS = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(HARNESS)
TRAILER = "\nONEMIND_NET_HTTP="
ACTION_ID = "act_synthetic"
PLAN = "sha256:" + "1" * 64
RECEIPT = json.dumps({"id": ACTION_ID, "plan_sha256": PLAN})


class ReachedApproval(Exception):
    """The harness reached the fake approval boundary."""


class ProxyFiling(unittest.TestCase):
    def suite(self, rc, output, *, abort=False, joined=True):
        suite = HARNESS.Suite(None, None)
        suite.token = "SYNTHETIC-HEADER-VALUE"
        if joined:
            with contextlib.redirect_stdout(io.StringIO()):
                suite.R.set("N2-2", "PASS", "fixture")
        commands = []

        def hubrun(command, timeout=300):
            commands.append((shlex.split(command), timeout))
            if len(commands) > 1:
                raise ReachedApproval
            if abort:
                raise HARNESS.Abort("SYNTHETIC-UNSAFE-COMMAND")
            args = commands[-1][0]
            if args[args.index("-w") + 1] == r"\n%{http_code}":
                return rc, output.replace(TRAILER, "\n", 1)
            return rc, output

        suite.hubrun = hubrun
        return suite, commands

    def test_blocked_filing_keeps_only_bounded_evidence(self):
        cases = [
            ("missing status", 0, RECEIPT, "absent", True, True),
            ("unavailable exit", None, RECEIPT + TRAILER + "201", "201", True, True),
            ("no response", 7, TRAILER + "000", "000", False, False),
            ("refused", 0, '{"reason":"SYNTHETIC-UNSAFE-BODY"}' + TRAILER + "409", "409", True, False),
            ("refused with id", 0, RECEIPT + TRAILER + "403", "403", True, True),
            ("partial transfer", 18, RECEIPT + TRAILER + "201", "201", True, True),
            ("truncated JSON", 0, '{"id":"SYNTHETIC-UNSAFE-ID"' + TRAILER + "201", "201", False, False),
            ("malformed trailer", 0, RECEIPT + TRAILER + "201 SYNTHETIC-UNSAFE-STDERR", "malformed", True, True),
            ("out-of-range status", 0, RECEIPT + TRAILER + "700", "malformed", True, True),
            ("no plan", 0, json.dumps({"id": ACTION_ID}) + TRAILER + "201", "201", True, True),
            ("unsafe id", 0, json.dumps({"id": "SYNTHETIC-UNSAFE-ID /", "plan_sha256": PLAN}) + TRAILER + "201",
             "201", True, True),
        ]
        for label, rc, output, status, parsed, has_id in cases:
            with self.subTest(label=label):
                suite, commands = self.suite(rc, output)
                public = io.StringIO()
                with contextlib.redirect_stdout(public):
                    suite.n26_27()
                self.assertEqual(len(commands), 1)
                for case in ("N2-6", "N2-7"):
                    self.assertEqual(suite.R.r[case]["result"], "BLOCKED")
                self.assertEqual(suite.probes["N2-6-filing"], {
                    "command_exit": rc, "http_status": status,
                    "response_parsed": parsed, "action_id_present": has_id,
                })
                evidence = json.dumps([suite.probes, suite.R.r, public.getvalue()])
                for forbidden in ("SYNTHETIC-", ACTION_ID, PLAN, "/v1/actions", "127.0.0.1", "Authorization"):
                    self.assertNotIn(forbidden, evidence)

    def test_success_preserves_filing_and_plan_bound_approval(self):
        for status in ("200", "201"):
            with self.subTest(status=status):
                suite, commands = self.suite(0, RECEIPT + TRAILER + status)
                with self.assertRaises(ReachedApproval):
                    suite.n26_27()
                (filed, timeout), (approved, _) = commands
                self.assertEqual(filed[:4], ["curl", "-s", "-m", "20"])
                self.assertEqual(timeout, 300)
                self.assertTrue(filed[-1].endswith("/v1/actions"))
                self.assertIn("Authorization: Bearer SYNTHETIC-HEADER-VALUE", filed)
                self.assertIn("Content-Type: application/json", filed)
                body = json.loads(filed[filed.index("-d") + 1])
                self.assertEqual(body["type"], "app.install")
                self.assertEqual(body["params"], {"app_id": HARNESS.APP})
                self.assertRegex(body["idempotency_key"], r"^net2vm-app-[0-9a-f]{32}$")
                self.assertRegex(body["expires_at"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
                self.assertTrue(approved[-1].endswith(f"/v1/actions/{ACTION_ID}/approve"))
                self.assertIn("POST", approved)
                self.assertEqual(json.loads(approved[approved.index("-d") + 1]), {"plan_sha256": PLAN})
                self.assertEqual(suite.probes["N2-6-filing"], {
                    "command_exit": 0, "http_status": status, "response_parsed": True, "action_id_present": True,
                })

    def test_no_exit_keeps_abort_and_scrubs_command_details(self):
        suite, commands = self.suite(None, "", abort=True)
        with self.assertRaisesRegex(HARNESS.Abort, r"^app\.install filing command did not return an exit status$"):
            suite.n26_27()
        self.assertEqual(len(commands), 1)
        self.assertEqual(suite.probes["N2-6-filing"], {
            "command_exit": None, "http_status": "absent", "response_parsed": False, "action_id_present": False,
        })

    def test_join_gate_stays_first(self):
        suite, commands = self.suite(0, "", joined=False)
        with contextlib.redirect_stdout(io.StringIO()):
            suite.n26_27()
        self.assertEqual(commands, [])
        self.assertNotIn("N2-6-filing", suite.probes)
        self.assertEqual([suite.R.r[i]["result"] for i in ("N2-6", "N2-7")], ["BLOCKED", "BLOCKED"])

    def test_other_api_calls_keep_the_original_command_and_return_shape(self):
        suite, commands = self.suite(0, '{"ok":true}\n200')
        self.assertEqual(suite.api("/healthz"), (200, '{"ok":true}'))
        args, _ = commands[0]
        self.assertEqual(args[args.index("-w") + 1], r"\n%{http_code}")


if __name__ == "__main__":
    unittest.main()
