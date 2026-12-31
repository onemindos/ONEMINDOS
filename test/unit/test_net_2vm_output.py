# SPDX-License-Identifier: Apache-2.0
"""Public output contract for the two-VM proof, with inert guest and tool doubles."""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[2] / "test/net/two_vm.py"
SPEC = importlib.util.spec_from_file_location("two_vm", SOURCE)
HARNESS = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(HARNESS)
CANARY = "SYNTHETIC-PRIVATE-CANARY"
PLAN = "sha256:" + "1" * 64


class Guest:
    def __init__(self, root):
        self.console = str(root / "console.log")
        Path(self.console).write_text(CANARY)
        self.name = "hub"

    def ssh_base(self):
        return ["synthetic-ssh"]


class PublicOutput(unittest.TestCase):
    def trial(self, case, strict=True):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            results = root / "artifact" / "run.json"
            captured_out, captured_err = io.StringIO(), io.StringIO()
            suite_class = HARNESS.Suite
            filings, approvals = [], []

            class Fixture(suite_class):
                def boot(self):
                    self.hub = Guest(root)
                    self.token = CANARY
                    self.info = {"accel": "tcg"}
                    if hasattr(self, "logs"):
                        self.logs["install.txt"] = CANARY
                    if case == "abort":
                        raise HARNESS.Abort(CANARY)
                    if case == "unexpected":
                        try:
                            raise ValueError(CANARY)
                        except ValueError as cause:
                            raise RuntimeError(CANARY) from cause
                    if case == "command":
                        raise subprocess.CalledProcessError(2, [CANARY], stderr=CANARY)
                    if case == "timeout":
                        guest = HARNESS.VM("hub", 1, temp, "stub", 1, 1, "tcg", "listen", 1)
                        guest.guard = lambda: None
                        def incomplete(**kwargs):
                            raise subprocess.TimeoutExpired("inert command", 1, output=CANARY.encode())

                        child = SimpleNamespace(poll=lambda: None, kill=lambda: None, communicate=incomplete)
                        with patch.object(HARNESS.subprocess, "Popen", return_value=child):
                            with patch.object(HARNESS.time, "monotonic", side_effect=[0, 0, 1]):
                                guest.run(CANARY, timeout=0)

                def n20(self):
                    self.R.set("N2-0", "PASS", "private link ready")

                def ship(self, tree):
                    pass

                def n21(self):
                    self.R.set("N2-1", "PASS", "hub ready")

                def n25(self):
                    self.R.set("N2-5", "PASS", "plain HTTP refused")

                def n22(self):
                    self.R.set("N2-2", "PASS", "join ready")

                def n23(self):
                    self.R.set("N2-3", "PASS", "mesh ready")

                def n24(self):
                    self.R.set("N2-4", "PASS", "leaf TLS verified")

                def n28(self):
                    self.R.set("N2-8", "PASS", "pod verified TLS")

                def hubrun(self, script, timeout=300):
                    if "/v1/actions/" in script:
                        approvals.append(PLAN in script)
                        return 0, "{}\n201"
                    if "/v1/actions" in script:
                        filings.append(timeout)
                        if case == "filing-abort":
                            raise HARNESS.Abort(CANARY)
                        if case == "blocked":
                            return 18, CANARY + '\nONEMIND_NET_HTTP=201'
                        body = json.dumps({"id": CANARY, "plan_sha256": PLAN})
                        return 0, body + "\nONEMIND_NET_HTTP=201"
                    if "get svc -o json" in script:
                        service = {"items": [{"spec": {"selector": {"app": CANARY},
                                                         "ports": [{"port": 8080}]}}]}
                        return 0, json.dumps(service)
                    return 0, "ready"

                def noderun(self, script, timeout=300):
                    if "cgi-bin/echo" in script:
                        cookie = "__Host-onemind_session=" + CANARY if case == "failed" else "extra=" + CANARY
                        return 0, "cookie=[keep=1; " + cookie + "]"
                    if "--cacert" not in script:
                        return 0, "000"
                    if "Authorization:" in script:
                        return 0, CANARY if case == "partial-proxy" else "200"
                    return 0, "401"

            argv = [str(SOURCE), "--results", str(results)]
            if strict:
                argv.append("--strict")
            with contextlib.ExitStack() as stack:
                stack.enter_context(patch.object(sys, "argv", argv))
                stack.enter_context(patch.object(threading, "excepthook", threading.excepthook))
                stack.enter_context(patch.dict(os.environ, {"ONEMIND_NET_KEEP": "1", "ONEMIND_NET_STRICT": "0",
                                                           "ONEMIND_NET_SRC_REF": CANARY if case == "source-ref" else ""}))
                stack.enter_context(patch.object(HARNESS, "Suite", Fixture))
                stack.enter_context(patch.object(HARNESS, "build_tree", return_value=(None, None)))
                stack.enter_context(patch.object(HARNESS.shutil, "which", return_value="stub"))
                stack.enter_context(patch.object(HARNESS.time, "sleep"))
                stack.enter_context(patch.object(HARNESS.subprocess, "run", return_value=SimpleNamespace(stdout=CANARY.encode())))
                stack.enter_context(contextlib.redirect_stdout(captured_out))
                stack.enter_context(contextlib.redirect_stderr(captured_err))
                escaped = False
                try:
                    getattr(HARNESS, "cli", HARNESS.main)()
                except SystemExit as exc:
                    status = exc.code
                except Exception:
                    escaped = True
            self.assertFalse(escaped, "an exception escaped the CLI boundary")
            result = json.loads(results.read_text())
            files = [file for file in results.parent.rglob("*") if file.is_file()]
            evidence = [captured_out.getvalue(), captured_err.getvalue()]
            for file in files:
                evidence += [str(file.relative_to(results.parent)), file.read_text()]
            # The workflow summary projects only these fields from run.json.
            summary = [result["verdict"], result["info"].get("accel"), str(result["seconds"])]
            summary += [row["evidence"][:300].replace("|", "/") for row in result["criteria"]]
            self.assertFalse(any(CANARY in value for value in evidence + summary), "output boundary retained inert input")
            self.assertEqual([file.name for file in files], ["run.json"])
            return status, result, filings, approvals

    def test_guest_results(self):
        for case, expected, verdict, approves in (
            ("success", 0, "PASS", [True]),
            ("source-ref", 0, "PASS", [True]),
            ("failed", 1, "FAIL", [True]),
            ("partial-proxy", 1, "FAIL", [True]),
            ("blocked", 3, "BLOCKED", []),
        ):
            with self.subTest(case=case):
                status, result, filings, approvals = self.trial(case)
                self.assertEqual((status, result["verdict"], filings, approvals), (expected, verdict, [300], approves))
        self.assertEqual(self.trial("blocked", strict=False)[0], 0)

    def test_setup_and_invalid_arguments(self):
        for mode, expected in (("setup", 1), ("arguments", 2)):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as temp:
                result = Path(temp) / "artifact" / "run.json"
                out, err = io.StringIO(), io.StringIO()
                argv = [str(SOURCE), "--results", str(result)]
                if mode == "arguments":
                    argv += ["--unknown-" + CANARY]
                status = None
                with patch.object(sys, "argv", argv), patch.object(threading, "excepthook", threading.excepthook):
                    with patch.object(HARNESS.shutil, "which", side_effect=RuntimeError(CANARY)):
                        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                            try:
                                getattr(HARNESS, "cli", HARNESS.main)()
                            except SystemExit as exc:
                                status = exc.code
                            except Exception:
                                pass
                self.assertFalse(CANARY in out.getvalue() + err.getvalue(), "setup output retained inert input")
                self.assertEqual(status, expected)
                self.assertFalse(result.parent.exists())

    def test_errors(self):
        for case, reason, stage in (
            ("timeout", "guest command timed out", "boot"),
            ("abort", "stage aborted", "boot"),
            ("unexpected", "unexpected harness error", "boot"),
            ("command", "local tool failed", "boot"),
            ("filing-abort", "app.install filing command did not return an exit status", "app-proxy"),
        ):
            with self.subTest(case=case):
                status, result, filings, approvals = self.trial(case)
                self.assertEqual((status, result["verdict"], result["abort"]), (1, "BLOCKED", f"{stage}: {reason}"))
                self.assertEqual(filings, [300] if case == "filing-abort" else [])
                self.assertEqual(approvals, [])


if __name__ == "__main__":
    unittest.main()
