# SPDX-License-Identifier: Apache-2.0
from contextlib import redirect_stdout
from io import StringIO
import json
import stat
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, call, patch

import admit
import noble_inputs


class AdmissionReceipt(unittest.TestCase):
    def check(self, board, state, expected, *, platform="linux", machine=None, idle_load=0,
              free=200 << 30, uid=1001):
        machine = machine or noble_inputs.BOARD[board][1]
        output = StringIO()
        apt = Mock(side_effect=AssertionError("inert package boundary"))
        with (patch("sys.argv", ["admit.py", board, str(state)]),
              patch("sys.platform", platform),
              patch("os.getuid", return_value=uid),
              patch("os.uname", return_value=SimpleNamespace(machine=machine)),
              patch("os.sched_getaffinity", return_value={0, 1}, create=True),
              patch("os.getloadavg", return_value=(idle_load, 0, 0)),
              patch("shutil.disk_usage", return_value=SimpleNamespace(free=free)),
              patch("pathlib.Path.stat", autospec=True, side_effect=self.owned_stat),
              patch("noble_inputs.apt", apt),
              patch("signal.signal"),
              patch("signal.alarm") as alarm,
              patch("time.monotonic", return_value=1),
              redirect_stdout(output),
              self.assertRaises(SystemExit) as stop):
            admit.main()
        self.assertEqual(stop.exception.code, 1)
        self.assertEqual(alarm.call_args_list, [call(720), call(0)])
        self.assertEqual(json.loads(output.getvalue()), {
            "stage": "shared-prerequisite", "board": board, "revision": admit.REVISION,
            "status": "blocked", "elapsed_ms": 0, "check": expected,
            "reason": "missing-or-unresolvable" if expected == "archive-trust" else "check-refused",
        })
        apt.assert_not_called()
        self.assertFalse((state / "admitted").exists())

    def owned_stat(self, path, *args, **kwargs):
        details = self.real_stat(path, *args, **kwargs)
        return SimpleNamespace(st_mode=details.st_mode, st_uid=1001) if path == self.state else details

    def test_both_native_matrices_reach_trust_with_nominal_inert_inputs(self):
        for board in noble_inputs.BOARD:
            with self.subTest(board=board), tempfile.TemporaryDirectory() as directory:
                self.state = Path(directory).resolve()
                self.real_stat = Path.stat
                absent_trust = self.state / "absent-trust"
                real_lstat = Path.lstat
                # Noble checks the source child's UID independently of the outer scratch stat.
                def owned_child(path, *args, **kwargs):
                    if path in absent_trust.parents:
                        return SimpleNamespace(st_uid=0, st_mode=stat.S_IFDIR | 0o755)
                    details = real_lstat(path, *args, **kwargs)
                    if path == self.state / "packages":
                        return SimpleNamespace(st_uid=1001, st_mode=details.st_mode)
                    return details
                with patch("noble_inputs.TRUST", absent_trust), patch("pathlib.Path.lstat", autospec=True, side_effect=owned_child):
                    self.check(board, self.state, "archive-trust")

    def test_distinct_zero_millisecond_receipts_before_external_work(self):
        for expected, changes in (
            ("native-platform", {"platform": "darwin"}),
            ("native-platform", {"machine": "aarch64"}),
            ("cpu-headroom", {"idle_load": 2}),
            ("disk-headroom", {"free": 1}),
            ("scratch", {"uid": 1002}),
        ):
            with self.subTest(expected=expected), tempfile.TemporaryDirectory() as directory:
                self.state = Path(directory).resolve()
                self.real_stat = Path.stat
                self.check("x86_64-efi", self.state, expected, **changes)
