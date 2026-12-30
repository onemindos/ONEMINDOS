# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
import stat
import subprocess
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

import noble_inputs as inputs


class ReachedAcquisition(Exception):
    pass


def metadata(**changes):
    return SimpleNamespace(**({
        "st_mode": stat.S_IFREG | 0o644, "st_uid": 0, "st_nlink": 1, "st_dev": 1,
        "st_ino": 2, "st_size": 3, "st_mtime_ns": 4, "st_ctime_ns": 5,
    } | changes))


class PinnedArchiveSigner(unittest.TestCase):
    def exercise(self, board, case):
        arch, machine, _ = inputs.BOARD[board]
        real_lstat = Path.lstat
        reads = 0
        commands = []

        def observe(path, *args, **kwargs):
            nonlocal reads
            if path in inputs.TRUST.parents:
                if case == "unsafe-parent" and path == inputs.TRUST.parent:
                    return metadata(st_mode=stat.S_IFDIR | 0o775)
                return metadata(st_mode=stat.S_IFDIR | 0o755)
            if path == inputs.TRUST:
                reads += 1
                if case == "missing":
                    raise FileNotFoundError(2, "synthetic")
                if case == "symlink":
                    return metadata(st_mode=stat.S_IFLNK | 0o777)
                if case == "hardlink":
                    return metadata(st_nlink=2)
                if case == "writable":
                    return metadata(st_mode=stat.S_IFREG | 0o664)
                return metadata(st_ino=3 if case == "substituted" and reads > 1 else 2)
            return real_lstat(path, *args, **kwargs)

        def fake_apt(config, command, *args, **kwargs):
            commands.append("install" if "--print-uris" in args else args[0])
            if args[0] != "update":
                return "synthetic authorized plan"
            directory = config.parent
            expected = "F6ECB3762474EDA9D21B7022871920D1991BC93C!"
            sources = (directory / "sources.list").read_text().splitlines()
            self.assertEqual(sources, [
                f"deb [arch={arch} signed-by={inputs.TRUST},{expected}] {origin} {suite} main universe"
                for origin, suite in inputs.suites(arch)
            ])
            self.assertIn('Acquire::Check-Valid-Until "true";', config.read_text())
            if case in ("wrong-signer", "malformed", "stale"):
                raise subprocess.CalledProcessError(100, command)
            for index, (origin, suite) in enumerate(inputs.suites(arch)):
                if case == "missing-pocket" and index == 2:
                    continue
                uri = urlsplit(origin)
                key = uri.netloc + uri.path.replace("/", "_")
                (directory / "lists" / f"{key}_dists_{suite}_InRelease").touch()
            return ""

        with TemporaryDirectory() as temp:
            directory = Path(temp).resolve()
            with (patch("sys.platform", "linux"),
                  patch("os.uname", return_value=SimpleNamespace(machine=machine)),
                  patch("pathlib.Path.lstat", autospec=True, side_effect=observe),
                  patch("noble_inputs.apt", side_effect=fake_apt),
                  patch("noble_inputs.resolve", return_value=[]),
                  patch("noble_inputs.acquire", side_effect=ReachedAcquisition) as acquire):
                if case == "accepted":
                    with self.assertRaises(ReachedAcquisition):
                        inputs.run(board, directory, "archives")
                    acquire.assert_called_once()
                    self.assertEqual(commands, ["update", "install"])
                else:
                    exception = {
                        "missing-pocket": ValueError, "wrong-signer": subprocess.CalledProcessError,
                        "malformed": subprocess.CalledProcessError, "stale": subprocess.CalledProcessError,
                    }.get(case, inputs.ArchiveTrustError)
                    with self.assertRaises(exception) as error:
                        inputs.run(board, directory, "archives")
                    acquire.assert_not_called()
                    if isinstance(error.exception, inputs.ArchiveTrustError):
                        self.assertEqual(error.exception.reason, {
                            "missing": inputs.TrustReason.MISSING,
                            "symlink": inputs.TrustReason.ALIAS,
                            "hardlink": inputs.TrustReason.ALIAS,
                            "unsafe-parent": inputs.TrustReason.WRITABLE,
                            "writable": inputs.TrustReason.WRITABLE,
                            "substituted": inputs.TrustReason.CHANGED,
                        }[case])
                    self.assertEqual(commands, ["update"] if case in (
                        "substituted", "missing-pocket", "wrong-signer", "malformed", "stale"
                    ) else [])

    def test_both_boards_require_pinned_acceptance_for_all_pockets(self):
        for board in inputs.BOARD:
            for case in ("accepted", "wrong-signer", "malformed", "stale", "missing-pocket", "substituted",
                         "missing", "symlink", "hardlink", "unsafe-parent", "writable"):
                with self.subTest(board=board, case=case):
                    self.exercise(board, case)
