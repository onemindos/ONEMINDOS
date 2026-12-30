# SPDX-License-Identifier: Apache-2.0
"""Exercise the offline basemap artifact extraction without GitHub access."""

import importlib.util
from pathlib import Path
import stat
import tempfile
import unittest
from zipfile import ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("unpack_basemap_inputs", ROOT / "os/rootfs/unpack-basemap-inputs.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class BasemapRecovery(unittest.TestCase):
    def unpack_fixture(self, entries, should_fail=False):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            dest = root / "inputs"
            dest.mkdir()
            with ZipFile(root / "artifact.zip", "w") as archive:
                for member, content in entries:
                    archive.writestr(member, content)
            sizes = {"cities1000.zip": 4, "admin1.txt": 5}
            if should_fail:
                with self.assertRaises(ValueError):
                    module.unpack(root / "artifact.zip", dest, sizes)
                self.assertEqual(list(dest.iterdir()), [])
            else:
                module.unpack(root / "artifact.zip", dest, sizes)
                self.assertEqual((dest / "cities1000.zip").read_bytes(), b"city")
                self.assertEqual((dest / "admin1.txt").read_bytes(), b"admin")

    def test_unpacks_both_expected_members(self):
        self.unpack_fixture([("cities1000.zip", b"city"), ("admin1.txt", b"admin")])

    def test_each_missing_or_wrong_length_member_is_rejected_before_extraction(self):
        for entries in (
            [("cities1000.zip", b"city")],
            [("admin1.txt", b"admin")],
            [("cities1000.zip", b"wrong"), ("admin1.txt", b"admin")],
            [("cities1000.zip", b"city"), ("admin1.txt", b"wrong size")],
        ):
            with self.subTest(entries=entries):
                self.unpack_fixture(entries, should_fail=True)

    def test_symlink_or_traversal_member_is_rejected(self):
        link = ZipInfo("cities1000.zip")
        link.create_system = 3
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        self.unpack_fixture([(link, b"city"), ("admin1.txt", b"admin")], should_fail=True)
        self.unpack_fixture([("../cities1000.zip", b"city"), ("admin1.txt", b"admin")], should_fail=True)
