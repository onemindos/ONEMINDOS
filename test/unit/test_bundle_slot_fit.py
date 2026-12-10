# SPDX-License-Identifier: Apache-2.0
"""The release bundle must fit both installed Dell slots before signing (#2080)."""
import argparse
import contextlib
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "os" / "assemble"))
import assemble  # noqa: E402

MIB = 1 << 20
ROOT_LIMIT = 10 * 1024 * MIB
EFI_LIMIT = 512 * MIB


class BundleSlotFit(unittest.TestCase):
    def setUp(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.root = tmp / "system.ext4"
        self.bundle = tmp / "test.raucb"
        self.args = argparse.Namespace(
            board="x86_64-efi", system=str(self.root), out=str(self.bundle),
            version="1.2.3", cert="test.pem", key="test.key", format="verity",
            uki_dir="signed-ukis",
        )
        self.signer = self.enterContext(mock.patch.object(assemble, "run"))
        self.enterContext(mock.patch.object(assemble, "presigned_ukis", return_value={}))

    def root_size(self, size):
        with self.root.open("wb") as image:
            image.truncate(size)

    def efi_size(self, size):
        def make_image(path, *_args, **_kwargs):
            with open(path, "wb") as image:
                image.truncate(size)

        self.enterContext(mock.patch.object(assemble, "fat_image", side_effect=make_image))

    def test_exact_installed_limits_are_allowed_and_logged_in_bytes(self):
        self.root_size(ROOT_LIMIT)
        self.efi_size(EFI_LIMIT)
        with contextlib.redirect_stdout(io.StringIO()) as log:
            assemble.cmd_bundle(self.args)
        self.signer.assert_called_once()
        self.assertEqual(self.signer.call_args.args[:2], ("rauc", "bundle"))
        self.assertIn(f"rootfs.ext4: {ROOT_LIMIT} bytes", log.getvalue())
        self.assertIn(f"efi.vfat: {EFI_LIMIT} bytes", log.getvalue())

    def test_root_one_byte_over_installed_limit_is_refused_before_signing(self):
        self.root_size(ROOT_LIMIT + 1)
        self.bundle.write_bytes(b"previous bundle")
        # A future image might enlarge its partitions. It must still fit the already-installed Dell.
        board = assemble.load_board(self.args.board)
        for slot in ("a", "b"):
            assemble.part(board["layout_data"], f"onemind-system-{slot}")["size"] = "11GiB"
        self.enterContext(mock.patch.object(assemble, "load_board", return_value=board))
        self.efi_size(EFI_LIMIT)
        with self.assertRaisesRegex(SystemExit, rf"rootfs.ext4: {ROOT_LIMIT + 1} bytes.*{ROOT_LIMIT} bytes"):
            assemble.cmd_bundle(self.args)
        self.signer.assert_not_called()
        self.assertEqual(self.bundle.read_bytes(), b"previous bundle")

    def test_efi_payload_one_byte_over_the_smaller_boot_slot_is_refused(self):
        self.root_size(ROOT_LIMIT)
        board = assemble.load_board(self.args.board)
        assemble.part(board["layout_data"], "onemind-boot-b")["size"] = "256MiB"
        self.enterContext(mock.patch.object(assemble, "load_board", return_value=board))
        self.efi_size(256 * MIB + 1)
        with self.assertRaisesRegex(SystemExit, rf"efi.vfat: {256 * MIB + 1} bytes.*{256 * MIB} bytes"):
            assemble.cmd_bundle(self.args)
        self.signer.assert_not_called()
