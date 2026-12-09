# SPDX-License-Identifier: Apache-2.0
"""Exercise the CLI used by image and security-nightly with real file sizes."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class SizeGateTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.policy = self.directory / "budget.yaml"
        self.policy.write_text("warn_bytes: 8\nmax_bytes: 10\n")
        self.bundle = self.directory / "test.raucb"

    def gate(self, *args):
        gate = Path(__file__).resolve().parents[2] / "os/update/size_gate.py"
        return subprocess.run([sys.executable, "-I", gate, "--budget", self.policy, *args],
                              capture_output=True, text=True)

    def test_boundaries(self):
        for size, status, annotation in [(7, 0, ""), (8, 0, "::warning::"), (10, 0, "::warning::"),
                                         (11, 1, "::error::")]:
            with self.subTest(size=size):
                self.bundle.write_bytes(bytes(size))
                for args in [(self.bundle,), ("--fixture-bytes", str(size))]:
                    result = self.gate(*args)
                    self.assertEqual(result.returncode, status, result.stderr)
                    self.assertTrue(result.stdout.startswith(annotation or ("test." if len(args) == 1 else "firstboot")))
                    self.assertIn(f"{size} bytes", result.stdout)

    def test_missing_or_empty_bundle_and_bad_budget(self):
        self.assertEqual(self.gate(self.bundle).returncode, 2)
        self.bundle.touch()
        self.assertEqual(self.gate(self.bundle).returncode, 2)
        self.policy.write_text("warn_bytes: 8\nmax_bytes: 2147483648\n")
        self.assertEqual(self.gate("--fixture-bytes", "10").returncode, 2)
