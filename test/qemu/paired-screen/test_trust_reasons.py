# SPDX-License-Identifier: Apache-2.0
from contextlib import redirect_stdout
import errno
from io import StringIO
import json
import stat
import subprocess
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import admit
import noble_inputs

CANARY = "private-canary-never-emit"


class TrustReasons(unittest.TestCase):
    def receipt(self, run, board="x86_64-efi"):
        output = StringIO()
        with (patch("sys.argv", ["admit.py", board, "/inert"]),
              patch("admit.run", side_effect=run),
              patch("signal.signal"), patch("signal.alarm"),
              patch("time.monotonic", return_value=1),
              redirect_stdout(output), self.assertRaises(SystemExit) as stop):
            admit.main()
        self.assertEqual(stop.exception.code, 1)
        self.assertNotIn(CANARY, output.getvalue())
        value = json.loads(output.getvalue())
        self.assertEqual(set(value), {"stage", "board", "revision", "status", "elapsed_ms", "check", "reason"})
        self.assertEqual(value["status"], "blocked")
        return value

    def test_one_following_stat_classifies_refusals_and_exceptions(self):
        for detail, reason in (
            (FileNotFoundError(errno.ENOENT, CANARY), "missing-or-unresolvable"),
            (NotADirectoryError(errno.ENOTDIR, CANARY), "missing-or-unresolvable"),
            (OSError(errno.ELOOP, CANARY), "missing-or-unresolvable"),
            (PermissionError(errno.EACCES, CANARY), "access-denied"),
            (OSError(errno.EIO, CANARY), "metadata-failure"),
            (SimpleNamespace(st_mode=stat.S_IFDIR | 0o755, st_uid=0, st_nlink=1), "non-regular"),
            (SimpleNamespace(st_mode=stat.S_IFREG | 0o644, st_uid=123, st_nlink=1), "wrong-owner"),
            (SimpleNamespace(st_mode=stat.S_IFREG | 0o664, st_uid=0, st_nlink=1), "group-or-other-writable"),
            (SimpleNamespace(st_mode=stat.S_IFREG | 0o646, st_uid=0, st_nlink=1), "group-or-other-writable"),
            (SimpleNamespace(st_mode=CANARY, st_uid=0), "evaluation-error"),
            (RuntimeError(CANARY), "evaluation-error"),
            (TimeoutError(CANARY), "timeout"),
        ):
            with self.subTest(reason=reason):
                directory = Mock()
                directory.resolve.return_value = directory
                directory.iterdir.return_value = iter(())
                directory.lstat.return_value = SimpleNamespace(st_mode=stat.S_IFDIR | 0o700, st_uid=123)
                trust = Mock()
                trust.parents = ()
                trust.lstat.side_effect = [detail]
                def run(board, _path, mark):
                    noble_inputs.run(board, directory, "archives", mark=mark)

                with (patch("noble_inputs.TRUST", trust), patch("sys.platform", "linux"),
                      patch("os.getuid", return_value=123), patch("os.uname", return_value=SimpleNamespace(machine="x86_64")),
                      patch("noble_inputs.apt_config") as configure, patch("noble_inputs.apt") as apt,
                      patch("noble_inputs.acquire") as acquire):
                    result = self.receipt(run)
                self.assertEqual((result["check"], result["reason"]), ("archive-trust", reason))
                trust.lstat.assert_called_once_with()
                trust.is_file.assert_not_called()
                configure.assert_not_called()
                apt.assert_not_called()
                acquire.assert_not_called()

    def test_good_metadata_only_one_stat(self):
        trust = Mock()
        trust.parents = ()
        trust.lstat.return_value = SimpleNamespace(st_mode=stat.S_IFREG | 0o644, st_uid=0, st_nlink=1,
                                              st_dev=1, st_ino=2, st_size=3, st_mtime_ns=4, st_ctime_ns=5)
        with patch("noble_inputs.TRUST", trust):
            noble_inputs.check_archive_trust()
        trust.lstat.assert_called_once_with()
        trust.is_file.assert_not_called()

    def test_later_errors_keep_only_fixed_phase_and_reason(self):
        for phase, error, safe_phase, reason in (
            ("package-index", subprocess.CalledProcessError(1, CANARY, output=CANARY), "package-index", "subprocess-failed"),
            ("isolated-preflight", subprocess.TimeoutExpired(CANARY, 1, output=CANARY), "isolated-preflight", "timeout"),
            ("package-plan", ValueError(CANARY), "package-plan", "check-refused"),
            ("firmware", OSError(errno.EIO, CANARY), "firmware", "filesystem-or-io-failure"),
            (CANARY, RuntimeError(CANARY), "unknown", "evaluation-error"),
        ):
            with self.subTest(reason=reason):
                def run(_board, _path, mark):
                    mark(phase)
                    raise error
                value = self.receipt(run)
                self.assertEqual((value["check"], value["reason"]), (safe_phase, reason))
