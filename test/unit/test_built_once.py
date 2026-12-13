# SPDX-License-Identifier: Apache-2.0
"""test/qemu/built-once.sh (BUILD ONCE, test/qemu/CRITERIA.md section 11): a leg uses a build made once per run only
when the archive has exactly the SHA-256 its build job published AND the unpacked set matches its own SHA256SUMS.
Each mutation test breaks one thing on purpose and expects the script to refuse. Needs GNU tar (CI's Linux runner)."""
import hashlib
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "test" / "qemu" / "built-once.sh"


def gnu_tar() -> bool:
    try:
        return "GNU tar" in subprocess.run(["tar", "--version"], capture_output=True, text=True).stdout
    except OSError:
        return False


@unittest.skipUnless(gnu_tar() and shutil.which("sha256sum"), "needs GNU tar and sha256sum")
class BuiltOnce(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        fx = self.tmp / "out" / "fx-x86_64-efi"
        fx.mkdir(parents=True)
        with open(fx / "disk.img", "wb") as f:          # sparse, like the 32 GiB fixture disk
            f.write(b"ESP")
            f.seek(64 * 1024 * 1024)
            f.write(b"DATA")
        (fx / "bundles.img").write_bytes(b"bundles")
        (fx / "t0.json").write_text('{"test": "T0", "pass": true}')
        subprocess.run("sha256sum disk.img bundles.img > SHA256SUMS", shell=True, cwd=fx, check=True)

    def sh(self, *args, check=True):
        r = subprocess.run(["sh", str(SCRIPT), *args], cwd=self.tmp, capture_output=True, text=True)
        if check:
            self.assertEqual(r.returncode, 0, r.stderr)
        return r

    def pack(self, name="fixtures-uki"):
        out = self.sh("pack", "fx-x86_64-efi", f"built-once/{name}.tar").stdout.strip().splitlines()[-1]
        self.assertTrue(out.startswith("sha256="), out)
        return out.split("=", 1)[1]

    def test_round_trip_keeps_the_set_and_its_sparseness(self):
        sha = self.pack()
        self.assertEqual(sha, hashlib.sha256((self.tmp / "built-once/fixtures-uki.tar").read_bytes()).hexdigest())
        before = (self.tmp / "out/fx-x86_64-efi/disk.img").read_bytes()
        shutil.rmtree(self.tmp / "out")
        self.sh("unpack", "built-once/fixtures-uki.tar", sha)
        disk = self.tmp / "out/fx-x86_64-efi/disk.img"
        self.assertEqual(disk.read_bytes(), before)
        self.assertLess(os.stat(disk).st_blocks * 512, 16 * 1024 * 1024, "the disk came back dense")
        self.assertTrue((self.tmp / "out/fx-x86_64-efi/t0.json").is_file())   # T0's verdict travels with the set
        self.assertFalse((self.tmp / "built-once/fixtures-uki.tar").exists())  # no second copy left on disk

    def test_a_wrong_checksum_is_refused(self):
        sha = self.pack()
        bad = ("0" if sha[0] != "0" else "1") + sha[1:]
        r = self.sh("unpack", "built-once/fixtures-uki.tar", bad, check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("refusing", r.stderr)

    def test_an_empty_checksum_is_refused(self):   # the build job failed: its output is empty
        self.pack()
        for value in ("", "missing"):
            r = self.sh("unpack", "built-once/fixtures-uki.tar", value, check=False)
            self.assertNotEqual(r.returncode, 0, value)

    def test_a_changed_archive_is_refused(self):
        sha = self.pack()
        with open(self.tmp / "built-once/fixtures-uki.tar", "r+b") as f:
            f.seek(600)
            f.write(b"X")
        self.assertNotEqual(self.sh("unpack", "built-once/fixtures-uki.tar", sha, check=False).returncode, 0)

    def test_a_set_that_does_not_match_its_sums_is_refused(self):
        (self.tmp / "out/fx-x86_64-efi/bundles.img").write_bytes(b"other bundles")
        r = self.sh("pack", "fx-x86_64-efi", "built-once/fixtures-uki.tar", check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("SHA256SUMS", r.stderr)

    def test_an_archive_with_two_top_folders_is_refused(self):
        (self.tmp / "out/other").mkdir()
        (self.tmp / "out/other/x").write_text("x")
        (self.tmp / "built-once").mkdir()
        subprocess.run(["tar", "-cf", "built-once/two.tar", "-C", "out", "fx-x86_64-efi", "other"], cwd=self.tmp, check=True)
        sha = hashlib.sha256((self.tmp / "built-once/two.tar").read_bytes()).hexdigest()
        self.assertNotEqual(self.sh("unpack", "built-once/two.tar", sha, check=False).returncode, 0)

    def test_pack_writes_sums_where_the_build_wrote_none(self):   # the Secure Boot test image has no SHA256SUMS
        (self.tmp / "out/fx-x86_64-efi/SHA256SUMS").unlink()
        sha = self.pack()
        shutil.rmtree(self.tmp / "out")
        self.sh("unpack", "built-once/fixtures-uki.tar", sha)
        sums = (self.tmp / "out/fx-x86_64-efi/SHA256SUMS").read_text()
        for f in ("disk.img", "bundles.img", "t0.json"):
            self.assertIn(f, sums)

    def test_check_and_sum_agree(self):
        f = self.tmp / "out/fx-x86_64-efi/bundles.img"
        sha = self.sh("sum", str(f)).stdout.strip().split("=", 1)[1]
        self.sh("check", str(f), sha)
        self.assertNotEqual(self.sh("check", str(f), "f" * 64, check=False).returncode, 0)


if __name__ == "__main__":
    unittest.main()
