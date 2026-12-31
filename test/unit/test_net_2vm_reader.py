# SPDX-License-Identifier: Apache-2.0
"""Deadline and status regression tests using only inert child-process doubles."""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[2] / "test/net/two_vm.py"
SPEC = importlib.util.spec_from_file_location("two_vm", SOURCE)
HARNESS = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(HARNESS)
DIGITS = "819672345137"
CANARY = "INERT-READER-PAYLOAD"


class Child:
    """Script completion and pipe completion can differ."""

    def __init__(self, events):
        self.events = iter(events)
        self.now = 0
        self.returncode = None
        self.calls = []
        self.killed = False

    def poll(self):
        return self.returncode

    def communicate(self, input, timeout):
        self.calls.append((input is not None, timeout))
        elapsed, kind, rc, payload = next(self.events)
        self.now += elapsed
        self.returncode = rc
        if kind == "waiting":
            raise subprocess.TimeoutExpired(CANARY, timeout, output=payload)
        if kind == "error":
            raise OSError(CANARY)
        return payload, None

    def kill(self):
        self.killed = True


class Reader(unittest.TestCase):
    def run_case(self, events, deadline):
        child = Child(events)
        vm = HARNESS.VM("hub", 1, "", "", 1, 1, "tcg", "listen", 1)
        vm.guard = lambda: None
        streams = io.StringIO(), io.StringIO()
        result = error = None
        with patch.object(HARNESS.subprocess, "Popen", return_value=child) as spawn:
            with patch.object(HARNESS.time, "monotonic", side_effect=lambda: child.now):
                with contextlib.redirect_stdout(streams[0]), contextlib.redirect_stderr(streams[1]):
                    try:
                        result = vm.run(CANARY, deadline)
                    except HARNESS.Abort as exc:
                        error = str(exc)
        self.assertEqual(spawn.call_count, 1)
        self.assertFalse(any(CANARY in stream.getvalue() for stream in streams))
        self.assertFalse(error and CANARY in error)
        return result, error, child

    def test_complete_near_deadline_and_empty(self):
        result, error, child = self.run_case([
            (2, "waiting", 0, b"first bytes"),
            (0.875, "done", 0, b"first bytes and rest"),
        ], 3)
        self.assertEqual((result, error, child.calls, child.killed),
                         ((0, "first bytes and rest"), None, [(True, 2), (False, 1)], False))
        result, error, _ = self.run_case([(0, "done", 12, b"")], 3)
        self.assertEqual((result, error), ((12, ""), None))
        result, error, _ = self.run_case([(0, "done", 0, b"")], 3)
        self.assertEqual((result, error), ((0, ""), None))

    def test_timeout_does_not_accept_partial_or_late_success(self):
        for label, second in (("expired", (1, "waiting", 0, CANARY.encode())),
                              ("after deadline", (1.25, "done", 0, CANARY.encode())),
                              ("at deadline", (1, "done", 0, CANARY.encode()))):
            with self.subTest(label=label):
                result, error, child = self.run_case([(2, "waiting", None, b""), second], 3)
                self.assertEqual((result, error, child.killed), (None, "guest command timed out", True))
                self.assertEqual(child.calls, [(True, 2), (False, 1)])

    def test_reader_error_cannot_return_success(self):
        result, error, child = self.run_case([
            (2, "waiting", 0, CANARY.encode()),
            (0.25, "error", 0, b""),
        ], 3)
        self.assertEqual((result, error, child.killed), (None, "guest output unavailable", True))


class RouterOutput(unittest.TestCase):
    def test_status_only_with_valid_trailer_and_safe_output(self):
        for label, output, code, shown in (
            ("undelimited digits", DIGITS, 0, "unavailable"),
            ("digit string trailer", "body\n" + DIGITS, 0, "unavailable"),
            ("padded success", "{}\n0200", 0, "unavailable"),
            ("partial status", "{}\n20", 0, "unavailable"),
            ("status with unexpected suffix", "{}\n404 " + CANARY, 0, "unavailable"),
            ("valid refusal", "{}\n404", 404, "404"),
            ("valid success", "{}\n200", 200, None),
        ):
            with self.subTest(label=label):
                self.check_output(output, code, shown)

    def check_output(self, output, code, shown):
        fixture_root = Path(tempfile.mkdtemp(prefix="router-proof-"))
        result_path = fixture_root / "upload" / "run.json"
        captured_out, captured_err = io.StringIO(), io.StringIO()
        suite_class = HARNESS.Suite

        class Fixture(suite_class):
            def boot(self):
                self.probes = {"P-INSTALL": False, "P-CLI": True}

            def ship(self, tree):
                pass

            def n20(self):
                self.R.set("N2-0", "PASS", "private link ready")

            def n21(self):
                self.R.set("N2-1", "PASS", "hub ready")

            def n25(self):
                self.R.set("N2-5", "PASS", "plain HTTP refused")

            def hubrun(self, script, timeout=300):
                return 0, output

        with contextlib.ExitStack() as stack:
            stack.enter_context(patch.object(sys, "argv", ["two_vm", "--results", str(result_path), "--strict"]))
            stack.enter_context(patch.dict(os.environ, {"ONEMIND_NET_KEEP": "1", "ONEMIND_NET_SRC_REF": ""}))
            stack.enter_context(patch.object(HARNESS, "Suite", Fixture))
            stack.enter_context(patch.object(HARNESS, "build_tree", return_value=(None, None)))
            stack.enter_context(patch.object(HARNESS.shutil, "which", return_value="stub"))
            stack.enter_context(contextlib.redirect_stdout(captured_out))
            stack.enter_context(contextlib.redirect_stderr(captured_err))
            with self.assertRaises(SystemExit) as stopped:
                HARNESS.cli()
        result = json.loads(result_path.read_text())
        files = sorted(p for p in result_path.parent.rglob("*") if p.is_file())
        summary = [result["verdict"], str(result["info"].get("accel")), str(result["seconds"])]
        for row in result["criteria"]:
            summary += [row["id"], row["title"], row["result"], row["evidence"][:300].replace("|", "/")]
        surfaces = [captured_out.getvalue(), captured_err.getvalue(), *summary]
        for file in files:
            surfaces.extend((str(file.relative_to(result_path.parent)), file.read_text()))
        self.assertFalse(any(DIGITS in text or CANARY in text for text in surfaces), "inert input reached output")
        self.assertTrue(stopped.exception.code == 3 and result["verdict"] == "BLOCKED")
        self.assertEqual([file.name for file in files], ["run.json"])
        observed_code, _ = Fixture(None, None).api("/v1/fabric")
        self.assertTrue(observed_code == code, "HTTP status acceptance differed")
        self.assertIs(result["probes"]["P-ROUTER"], code == 200)
        join = next(row for row in result["criteria"] if row["id"] == "N2-2")
        if shown:
            self.assertTrue("answers " + shown + ";" in join["evidence"], "safe status was not rendered")
        else:
            self.assertNotIn("P-ROUTER", join["evidence"])


if __name__ == "__main__":
    unittest.main()
