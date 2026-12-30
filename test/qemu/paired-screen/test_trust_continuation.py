# SPDX-License-Identifier: Apache-2.0
"""Exercise the actual pre-Apt code with inert metadata on both native shapes."""
import stat
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import noble_inputs


class ReachedAptConfiguration(Exception):
    pass


class TrustContinuation(unittest.TestCase):
    def test_good_metadata_reaches_only_the_fake_next_stage(self):
        for board, (arch, machine, _) in noble_inputs.BOARD.items():
            with self.subTest(board=board):
                directory = Mock()
                directory.resolve.return_value = directory
                directory.iterdir.return_value = iter(())
                directory.lstat.return_value = SimpleNamespace(st_mode=stat.S_IFDIR | 0o700, st_uid=123)
                trust = Mock()
                trust.parents = ()
                trust.is_file.return_value = True
                trust.lstat.return_value = SimpleNamespace(st_mode=stat.S_IFREG | 0o644, st_uid=0, st_nlink=1,
                                              st_dev=1, st_ino=2, st_size=3, st_mtime_ns=4, st_ctime_ns=5)
                with (patch("noble_inputs.TRUST", trust),
                      patch("sys.platform", "linux"),
                      patch("os.getuid", return_value=123),
                      patch("os.uname", return_value=SimpleNamespace(machine=machine)),
                      patch("noble_inputs.apt_config", side_effect=ReachedAptConfiguration) as configure,
                      patch("noble_inputs.apt") as apt, patch("noble_inputs.acquire") as acquire,
                      self.assertRaises(ReachedAptConfiguration)):
                    noble_inputs.run(board, directory, "archives")
                configure.assert_called_once_with(directory, arch)
                apt.assert_not_called()
                acquire.assert_not_called()
