# SPDX-License-Identifier: Apache-2.0
"""assemble.link_or_copy: the bundle step hard-links the rootfs when it can and copies it when link(2) refuses,
even when st_dev says both sides are on one filesystem (container bind mounts; security nightly 2026-12-07)."""
import errno, os, sys, tempfile, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "os", "assemble"))
import assemble  # noqa: E402


class LinkOrCopy(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.src = os.path.join(self.d, "system.ext4")
        with open(self.src, "wb") as f:
            f.write(b"rootfs-bytes")

    def test_links_on_one_filesystem(self):
        dst = os.path.join(self.d, "rootfs.ext4")
        assemble.link_or_copy(self.src, dst)
        self.assertEqual(os.stat(self.src).st_ino, os.stat(dst).st_ino)

    def test_copies_when_link_says_exdev_although_st_dev_matches(self):
        dst = os.path.join(self.d, "rootfs.ext4")
        with mock.patch("os.link", side_effect=OSError(errno.EXDEV, "Invalid cross-device link")):
            assemble.link_or_copy(self.src, dst)
        self.assertNotEqual(os.stat(self.src).st_ino, os.stat(dst).st_ino)
        with open(dst, "rb") as f:
            self.assertEqual(f.read(), b"rootfs-bytes")

    def test_other_link_errors_are_not_hidden(self):
        dst = os.path.join(self.d, "rootfs.ext4")
        with mock.patch("os.link", side_effect=OSError(errno.EIO, "I/O error")):
            with self.assertRaises(OSError):
                assemble.link_or_copy(self.src, dst)


if __name__ == "__main__":
    unittest.main()
