# SPDX-License-Identifier: Apache-2.0
import gzip
import hashlib
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


@unittest.skipUnless(shutil.which("cpio") and shutil.which("sha256sum"), "needs cpio and sha256sum")
class PxeInitramfsTest(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.work = Path(work.name)
        self.base = self.work / "base.initrd"
        self.base.write_bytes(b"unchanged base initramfs fixture")
        self.busybox = self.work / "busybox-static"
        self.busybox.write_bytes(b"static helper fixture")
        self.iso = self.work / "installer.iso"
        self.iso.write_bytes(b"installer ISO fixture")
        self.output = self.work / "pxe.initrd"
        self.digest = hashlib.sha256(self.iso.read_bytes()).hexdigest()

    def build(self, digest):
        script = Path(__file__).with_name("build-pxe-initramfs.sh")
        return subprocess.run(
            ["bash", script, self.base, self.busybox, self.iso, digest,
             "http://pxe.example/installer.iso", self.output],
            capture_output=True,
        )

    def test_overlay_registers_fetch_and_keeps_the_base(self):
        result = self.build(self.digest)
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        base = self.base.read_bytes()
        assembled = self.output.read_bytes()
        self.assertTrue(assembled.startswith(base))
        overlay = self.work / "overlay"
        overlay.mkdir()
        subprocess.run(["cpio", "-id"], cwd=overlay, input=gzip.decompress(assembled[len(base):]),
                       capture_output=True, check=True)
        local_top = overlay / "scripts/local-top"
        self.assertEqual((local_top / "ORDER").read_text(), '/scripts/local-top/onemind-lab-netboot "$@"\n')
        hook = local_top / "onemind-lab-netboot"
        subprocess.run(["sh", "-n", hook], check=True)
        self.assertIn(f"iso_sha256='{self.digest}'", hook.read_text())
        self.assertIn('"$bb" losetup -r /dev/loop0', hook.read_text())
        canonical_busybox = overlay / "usr/lib/onemind-netboot/busybox"
        self.assertEqual(canonical_busybox.read_bytes(), self.busybox.read_bytes())
        self.assertTrue(canonical_busybox.stat().st_mode & 0o111)

    def test_wrong_payload_digest_leaves_no_output(self):
        result = self.build("0" * 64)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"Installer ISO checksum mismatch", result.stderr)
        self.assertFalse(self.output.exists())


if __name__ == "__main__":
    unittest.main()
