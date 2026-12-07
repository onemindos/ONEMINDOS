# SPDX-License-Identifier: Apache-2.0
"""GitHub refuses a release asset of 2 GiB or more (release preflight, 2026-12-07: the x86_64-efi bundle was 1.86 GiB
and the release stick 2.04 GiB). scripts/release/asset-size.sh fails at or above 2 GiB and warns above 1.9 GiB, and
the security nightly runs it on every bundle and on the stick in the job that makes them, before any tag is pushed.

Run: python3 -I -m unittest discover -s test/unit -p 'test_release_asset_size.py' (needs PyYAML).
"""
import os
import subprocess
import tempfile
import unittest

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPT = os.path.join(ROOT, "scripts", "release", "asset-size.sh")
NIGHTLY = os.path.join(ROOT, ".github", "workflows", "security-nightly.yml")
GIB = 1 << 30


class AssetSize(unittest.TestCase):
    def run_on(self, size):
        d = tempfile.mkdtemp()
        self.addCleanup(subprocess.run, ["rm", "-rf", d])
        f = os.path.join(d, "x.raucb")
        with open(f, "wb") as fh:
            fh.truncate(size)                      # sparse: no disk used
        return subprocess.run(["sh", SCRIPT, f], capture_output=True, text=True)

    def test_under_the_warning_line_passes_quietly(self):
        r = self.run_on(int(1.5 * GIB))
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertNotIn("::warning::", r.stdout)

    def test_above_1_9_gib_warns_but_passes(self):
        r = self.run_on(int(1.95 * GIB))
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("::warning::", r.stdout)

    def test_2_gib_and_more_fails(self):
        for size in (2 * GIB, 2 * GIB + 1, 2191248724):     # the last: the rehearsal's release stick
            r = self.run_on(size)
            self.assertEqual(r.returncode, 1, (size, r.stdout))
            self.assertIn("::error::", r.stdout)

    def test_just_under_2_gib_passes(self):
        self.assertEqual(self.run_on(2 * GIB - 1).returncode, 0)


class NightlyRunsIt(unittest.TestCase):
    def setUp(self):
        with open(NIGHTLY, encoding="utf-8") as f:
            self.jobs = yaml.safe_load(f)["jobs"]

    def runs(self, job):
        return "\n".join(s.get("run", "") for s in self.jobs[job]["steps"])

    def test_each_bundle_and_the_stick_are_checked_in_their_own_job(self):
        self.assertIn('scripts/release/asset-size.sh "rel/onemind-$BOARD-$VERSION.raucb"', self.runs("build"))
        self.assertIn('scripts/release/asset-size.sh "rel/onemind-$BOARD-$VERSION.raucb"', self.runs("bundle-x86_64-efi"))
        self.assertIn("scripts/release/asset-size.sh out/installer-x86_64/onemind-installer-*.img.xz", self.runs("installer"))


class StickPayload(unittest.TestCase):
    """The stick's payload is compressed hard enough to fit, with a window the installer decodes without flags."""

    def test_payload_level_and_window(self):
        import re
        with open(os.path.join(ROOT, "os", "boards", "installer-x86_64", "build.sh"), encoding="utf-8") as f:
            lines = [l for l in f if re.match(r"\s*zstd\s", l)]
        self.assertEqual(len(lines), 1, lines)
        level = int(re.search(r"\s-(\d+)\s", lines[0]).group(1))
        self.assertGreaterEqual(level, 12, lines[0])            # -6 made a 2.04 GiB stick
        m = re.search(r"--long(?:=(\d+))?", lines[0])
        self.assertTrue(m, lines[0])
        self.assertLessEqual(int(m.group(1) or 27), 27, "a window above 2^27 needs --long/--memory to decode")

    def test_installer_unpacks_with_plain_zstd_dc(self):
        p = os.path.join(ROOT, "os", "boards", "installer-x86_64", "rootfs", "usr", "lib", "onemind-installer",
                         "onemind_installer.py")
        with open(p, encoding="utf-8") as f:
            self.assertIn('["zstd", "-dc", "-q", payload["path"]]', f.read())


if __name__ == "__main__":
    unittest.main()
