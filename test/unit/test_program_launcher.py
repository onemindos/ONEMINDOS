# SPDX-License-Identifier: Apache-2.0
"""The program launcher at the box's own screen ends as soon as it has started the program a person chose. What it
started must live on, and the launcher's own service must end once nothing of it runs any more."""

import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

LAYERS = Path(__file__).resolve().parents[2] / "os/rootfs/layers"
SCRIPT = LAYERS / "desktop-pc/usr/lib/onemind/onemind-desktop"
with patch.object(sys, "path", [str(LAYERS / "onemind/usr/lib/onemind"), str(SCRIPT.parent), *sys.path]):
    DESKTOP = runpy.run_path(str(SCRIPT))
FUZZEL = "/usr/bin/fuzzel"
NATIVE = "/usr/lib/onemind/onemind-native-apps"


def user_manager() -> bool:
    try:
        return subprocess.run(["/usr/bin/systemd-run", "--user", "--wait", "--collect", "--quiet", "/bin/true"],
                              check=False, timeout=10, capture_output=True).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


class ProgramLauncher(unittest.TestCase):
    def unit_of(self, command, **more):
        return DESKTOP["user_unit"](command, dict(os.environ, ONEMIND_SCREEN_READY="/nonexistent"), **more)

    def test_systemd_waits_for_what_a_command_that_hands_over_has_started(self):
        for command in ([FUZZEL], [NATIVE, "open", "xarchiver"]):
            self.assertIn("--property=ExitType=cgroup", self.unit_of(command), command)

    def test_a_program_that_stays_ends_its_service_with_itself(self):
        home = Path("/srv/x")
        for name in ("browser", "terminal", "files"):
            self.assertNotIn("--property=ExitType=cgroup", self.unit_of(DESKTOP["app_command"](name, [], home)), name)

    @unittest.skipUnless(user_manager(), "needs a systemd user manager")
    def test_the_started_program_outlives_the_launcher_and_then_the_service_ends(self):
        with tempfile.TemporaryDirectory() as folder:
            for number, command in enumerate(([FUZZEL], [NATIVE, "open", "xarchiver"])):
                with self.subTest(command=command):
                    done, unit = Path(folder) / str(number), f"onemind-helper-{os.urandom(8).hex()}.service"
                    argv = self.unit_of(command, unit=unit, scope=f"onemind-seat-{os.urandom(8).hex()}.slice", guard="/bin/true")
                    # A stand-in for the command, in the very service made for it: it starts a child and ends at once.
                    argv[argv.index("--") + 1:] = ["/bin/sh", "-c", f"(sleep 1; echo lived > {done}) & exit 0"]
                    self.assertEqual(subprocess.run(argv, check=False, timeout=10).returncode, 0)
                    until = time.monotonic() + 10
                    while DESKTOP["unit_runs"](unit, dict(os.environ)) and time.monotonic() < until:
                        time.sleep(0.05)
                    self.assertLess(time.monotonic(), until, "the service ends by itself")
                    self.assertTrue(done.exists(), "the child was ended with the launcher")


if __name__ == "__main__":
    unittest.main()
