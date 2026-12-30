# SPDX-License-Identifier: Apache-2.0
"""Inject a pending handler synchronously; no real timer or external action."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

CANARY = "synthetic-alarm-canary"
DRIVER = """
import inspect
import sys
from unittest.mock import patch
import admit

case = sys.argv[1]
board = sys.argv[2]
sys.argv[:] = ["admit.py", board, "/inert"]
installed = []
ticks = []
reason = admit.failure_reason
def register(_signal, handler):
    installed.append(handler)
def deliver():
    installed[0](None, None)
def alarm(seconds):
    ticks.append(seconds)
    if seconds == 0 and case in ("teardown", "success"):
        deliver()
def run(_board, _directory, mark):
    mark("archive-trust")
    if case == "active":
        deliver()
    elif case != "success":
        raise PermissionError("synthetic-alarm-canary")
def classify(error):
    if case == "classification":
        deliver()
    if sys.exc_info()[0] is not None:
        raise AssertionError("synthetic-alarm-canary")
    return reason(error)
if case == "teardown-entry":
    lines, first = inspect.getsourcelines(admit.main)
    mask_lines = [first + i for i, line in enumerate(lines) if line.strip() == "armed = False"]
    cancel_lines = [first + i for i, line in enumerate(lines) if line.strip() == "signal.alarm(0)"]
    entry = mask_lines[-1] if mask_lines else cancel_lines[0]
    def trace(frame, event, arg):
        if frame.f_code is admit.main.__code__ and event == "line" and frame.f_lineno == entry:
            deliver()
        return trace
    sys.settrace(trace)
with (patch("admit.run", side_effect=run),
      patch("admit.failure_reason", side_effect=classify),
      patch("admit.signal.signal", side_effect=register),
      patch("admit.signal.alarm", side_effect=alarm),
      patch("admit.time.monotonic", return_value=1)):
    try:
        admit.main()
    finally:
        sys.settrace(None)
        assert ticks == [720, 0]
"""


class AlarmBoundary(unittest.TestCase):
    def test_pending_and_active_alarm_boundaries(self):
        for case, expected in (("classification", "access-denied"), ("teardown", "access-denied"),
                               ("teardown-entry", "timeout"), ("active", "timeout"), ("success", None)):
            for board in ("x86_64-efi", "arm64-efi"):
                with self.subTest(case=case, board=board):
                    result = subprocess.run(
                        [sys.executable, "-E", "-s", "-B", "-c", DRIVER, case, board],
                        cwd=Path(__file__).resolve().parent, text=True, capture_output=True, timeout=10,
                    )
                    self.assertEqual(result.stderr, "", result.stderr[-3600:])
                    self.assertNotIn(CANARY, result.stdout)
                    self.assertEqual(result.returncode, int(expected is not None))
                    self.assertEqual(len(result.stdout.splitlines()), 1)
                    receipt = {"stage": "shared-prerequisite", "board": board,
                               "revision": "fc7fb2c3e0f49275ed91ee397771554bf4e8213f",
                               "status": "admitted" if expected is None else "blocked", "elapsed_ms": 0}
                    if expected is not None:
                        receipt.update(check="archive-trust", reason=expected)
                    self.assertEqual(json.loads(result.stdout), receipt)
