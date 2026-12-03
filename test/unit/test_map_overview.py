# SPDX-License-Identifier: Apache-2.0
"""scripts/map-overview.sh: real go-pmtiles on the committed fixture; skipped if the pmtiles tool is absent."""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/map-overview.sh"
FIXTURE = ROOT / "core/tests/fixtures/roads.pmtiles"
TOOL = shutil.which("pmtiles") or shutil.which("go-pmtiles")


def run(*args, **env):
    return subprocess.run(["bash", str(SCRIPT), *args], capture_output=True, text=True,
                          env={**os.environ, "PMTILES": TOOL or "pmtiles", **env})


@unittest.skipUnless(TOOL, "go-pmtiles is not installed")
class MapOverview(unittest.TestCase):
    def test_build_from_a_local_planet_then_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "overview.pmtiles"
            done = run("build", str(FIXTURE), str(out), "6")
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertIn("ok:", done.stdout)
            self.assertTrue(out.is_file() and not Path(str(out) + ".partial").exists())
            self.assertEqual(run("check", str(out)).returncode, 0)
            self.assertNotEqual(run("build", str(FIXTURE), str(out)).returncode, 0, "never overwrite")

    def test_size_budget_is_enforced_and_a_bad_build_leaves_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "overview.pmtiles"
            over = run("build", str(FIXTURE), str(out), OVERVIEW_MAX_BYTES="100")
            self.assertNotEqual(over.returncode, 0)
            self.assertIn("over the budget", over.stderr)
            self.assertFalse(out.exists())

    def test_refuses_bad_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            junk = Path(tmp) / "junk.pmtiles"
            junk.write_bytes(b"not a pmtiles file")
            self.assertNotEqual(run("check", str(junk)).returncode, 0)
            self.assertNotEqual(run("build", "http://example.test/p.pmtiles", str(Path(tmp) / "o")).returncode, 0)
            self.assertNotEqual(run("build", str(FIXTURE), str(Path(tmp) / "o"), "99").returncode, 0)
            self.assertNotEqual(run("build", str(Path(tmp) / "none"), str(Path(tmp) / "o")).returncode, 0)


if __name__ == "__main__":
    unittest.main()
