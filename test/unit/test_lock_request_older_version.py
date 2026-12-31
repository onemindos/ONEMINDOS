# SPDX-License-Identifier: Apache-2.0
"""The files that the older version left in the display folder (0640), read by an account that may not open them.

As root or with sudo the reader is really `nobody`. On a Mac without them an access rule takes the reading away from this
account; the mode stays 0640. Elsewhere the test is skipped: an account that can read the file proves nothing."""
import getpass
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SOURCE = os.path.join(ROOT, "os", "rootfs", "layers", "onemind", "usr", "lib", "onemind", "onemind_display.py")
READER = """
import importlib.util, json, sys
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("display", sys.argv[1])
disp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(disp)
def refused(name):
    try:
        open(f"{sys.argv[2]}/{name}").close()
    except PermissionError:
        return True
    return False
request = disp.lock_requested(sys.argv[2])
print(json.dumps({"refused": [refused(disp.LOCK_REQUEST), refused(disp.SEAT_ENDED)],
                  "request": "unavailable" if request is disp.REQUEST_UNAVAILABLE else request,
                  "ended": disp.seat_ended_ago(sys.argv[2], clock=lambda: 107.0)}))
"""
OLD = "2026-12-28T08:47:35.123456Z\n"
NEW = f"pending {'-'.join('a' * n for n in (8, 4, 4, 4, 12))} 1 {'1' * 32} 1\nowner {'2' * 32}\n"


class OlderVersionFiles(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.work = work.name
        os.chmod(self.work, 0o755)
        self.source = shutil.copy(SOURCE, self.work)
        os.chmod(self.source, 0o644)
        self.rule = False
        if os.geteuid() == 0:
            self.reader, self.options = ["/usr/bin/python3"], {"user": "nobody", "group": "nogroup", "extra_groups": []}
        elif subprocess.run(["sudo", "-n", "-u", "nobody", "true"], capture_output=True, check=False).returncode == 0:
            self.reader, self.options = ["sudo", "-n", "-u", "nobody", "/usr/bin/python3"], {}
        elif sys.platform == "darwin":
            self.reader, self.options, self.rule = [sys.executable], {}, True
        else:
            self.skipTest("needs root or sudo to read as another account")

    def write(self, name, text):
        path = os.path.join(self.work, name)
        with open(path, "w", encoding="ascii") as f:
            f.write(text)
        os.chmod(path, 0o640)
        os.utime(path, (100, 100))
        if self.rule:
            subprocess.run(["/bin/chmod", "+a", f"user:{getpass.getuser()} deny read", path], check=True)

    def read(self, request):
        self.write("lock-request", request)
        self.write("seat-ended", OLD)
        done = subprocess.run([*self.reader, "-I", "-c", READER, self.source, self.work], cwd="/", check=True,
                              capture_output=True, text=True, **self.options)
        result = json.loads(done.stdout)
        self.assertEqual(result["refused"], [True, True], "the reader must not be able to open the files")
        return result

    def test_an_old_request_is_known_by_its_size_mode_and_time(self):
        self.assertEqual(self.read(OLD)["request"], [100 * 10**9, len(OLD), [None, None]])

    def test_a_new_request_that_cannot_be_read_stays_unavailable(self):
        self.assertEqual(self.read(NEW)["request"], "unavailable")

    def test_only_the_time_of_seat_ended_is_used(self):
        self.assertEqual(self.read(OLD)["ended"], 7.0)


if __name__ == "__main__":
    unittest.main()
