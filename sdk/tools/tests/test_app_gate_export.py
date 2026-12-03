# SPDX-License-Identifier: Apache-2.0
"""Real subprocesses stand in for the registry client."""
import runpy
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))
EXPORT = runpy.run_path(str(TOOLS / "app-gate"))["export_image"]


class ExportTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "scan"
        self.root.mkdir()
        self.crane = Path(temp.name) / "crane"

    def fake_crane(self, program):
        self.crane.write_text(f"#!{sys.executable}\n{program}", encoding="utf-8")
        self.crane.chmod(0o700)

    def test_noisy_stderr_does_not_stall_valid_image(self):
        self.fake_crane('''import io, sys, tarfile
sys.stderr.buffer.write(b'x' * (1024 * 1024))
with tarfile.open(fileobj=sys.stdout.buffer, mode='w|') as tar:
    item = tarfile.TarInfo('app/readme.txt')
    item.size = 5
    tar.addfile(item, io.BytesIO(b'hello'))
''')
        self.assertEqual(EXPORT(str(self.crane), "fixture", "amd64", self.root, timeout=3), 1)
        self.assertEqual((self.root / "app/readme.txt").read_bytes(), b"hello")

    def test_timeout_covers_waiting_for_the_first_tar_block(self):
        self.fake_crane("import time\ntime.sleep(30)\n")
        with self.assertRaisesRegex(RuntimeError, "exceeded 0.1s"):
            EXPORT(str(self.crane), "fixture", "arm64", self.root, timeout=0.1)

    def test_failed_export_keeps_trailing_registry_diagnostic(self):
        self.fake_crane("import sys\nsys.stderr.write('x' * 10000 + '429 too many requests')\nsys.exit(3)\n")
        with self.assertRaisesRegex(RuntimeError, "429 too many requests"):
            EXPORT(str(self.crane), "fixture", "amd64", self.root, timeout=3)
