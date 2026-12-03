# SPDX-License-Identifier: Apache-2.0
"""IMG-03 site-board QEMU evidence parsing and preregistration."""
import hashlib
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

QEMU = Path(__file__).resolve().parents[1] / "qemu"
_spec = importlib.util.spec_from_file_location("realtime", QEMU / "realtime.py")
realtime = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(realtime)

SAMPLE = "T: 0 ( 2345) P:80 I:1000 C:  10000 Min:      4 Act:   12 Avg:   15 Max:     230"
POLKIT = "POLKIT_UNIT=masked\nPOLKIT_START=1\nPOLKIT_OWNER=b false\n"


class Realtime(unittest.TestCase):
    def test_current_criteria_hash_is_registered(self):
        criteria = QEMU / "CRITERIA-REALTIME.md"
        digest = hashlib.sha256(criteria.read_bytes()).hexdigest()
        registered = (QEMU / "PREREGISTRATION.sha256").read_text()
        self.assertIn(f"{digest}  {criteria.name}  ", registered)

    def test_cyclictest_summary(self):
        self.assertEqual(realtime.latency_stats(f"shell output\n{SAMPLE}\n"), {
            "priority": 80, "interval_us": 1000, "samples": 10000,
            "min_us": 4, "avg_us": 15, "max_us": 230,
        })
        self.assertIsNone(realtime.latency_stats(SAMPLE.split("Max:")[0]))
        self.assertIsNone(realtime.latency_stats(f"{SAMPLE}\n{SAMPLE}\n"))

    def test_cyclictest_count_priority_and_exit_are_required(self):
        cases = [(0, SAMPLE, True), (124, SAMPLE, False),
                 (0, SAMPLE.replace("10000", "9999"), False),
                 (0, SAMPLE.replace("P:80", "P: 0"), False)]
        for status, output, expected in cases:
            with self.subTest(status=status, output=output), patch.object(realtime.fb, "record") as record:
                realtime.rt2(Mock(**{"run.return_value": (status, output)}))
                self.assertEqual(record.call_args.args[:2], ("RT2", expected))

    def test_polkit_must_be_masked_and_unactivatable(self):
        cases = [(0, POLKIT, True), (0, POLKIT.replace("masked", "static"), False),
                 (0, POLKIT.replace("START=1", "START=0"), False),
                 (0, POLKIT.replace("b false", "b true"), False), (1, POLKIT, False)]
        for status, output, expected in cases:
            with self.subTest(status=status, output=output), patch.object(realtime.fb, "record") as record:
                realtime.rt3(Mock(**{"run.return_value": (status, output)}))
                self.assertEqual(record.call_args.args[:2], ("RT3", expected))


if __name__ == "__main__":
    unittest.main()
