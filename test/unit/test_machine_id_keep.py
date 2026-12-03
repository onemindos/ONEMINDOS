# SPDX-License-Identifier: Apache-2.0
"""rv7 OS-07: one machine id per box, kept across reboots (os/rootfs/layers/base/usr/lib/onemind/machine-id-keep).

The image ships an empty /etc/machine-id (test_machine_id.py, #943), so systemd makes a new id at every boot on the
read-only root. machine-id-keep saves the first boot's id on /data and puts it back on later boots. These tests run the
script with a fake mount and systemctl; that the booted box keeps its id (`cat /etc/machine-id` before and after a
reboot, `journalctl -b -1`) is proven only by the QEMU battery (UNVERIFIED here)."""
import configparser, os, re, stat, subprocess, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BASE = os.path.join(ROOT, "os", "rootfs", "layers", "base")
SCRIPT = os.path.join(BASE, "usr", "lib", "onemind", "machine-id-keep")
UNIT = os.path.join(BASE, "usr", "lib", "systemd", "system", "onemind-machine-id.service")
A = "0123456789abcdef0123456789abcdef"
B = "fedcba9876543210fedcba9876543210"

FAKE_MOUNT = """#!/bin/sh
echo "mount $*" >> "$LOG"
if [ "$1" = --bind ]; then cp "$2" "$3"; fi
exit ${MOUNT_RC:-0}
"""
FAKE_SYSTEMCTL = """#!/bin/sh
echo "systemctl $*" >> "$LOG"
"""


def text(path):
    with open(path) as f:
        return f.read()


def unit():
    c = configparser.ConfigParser(strict=False, interpolation=None)
    c.optionxform = str
    c.read(UNIT)
    return c


class Script(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        d = self.tmp.name
        self.saved, self.etc, self.log, self.runf = (os.path.join(d, n) for n in
                                                     ("saved-machine-id", "etc-machine-id", "log", "run-machine-id"))
        for name, body in (("mount", FAKE_MOUNT), ("systemctl", FAKE_SYSTEMCTL)):
            p = os.path.join(d, name)
            with open(p, "w") as f:
                f.write(body)
            os.chmod(p, 0o755)
        self.env = {"PATH": os.environ["PATH"], "LOG": self.log, "ONEMIND_ETC_MACHINE_ID": self.etc,
                    "ONEMIND_RUN_MACHINE_ID": self.runf,
                    "ONEMIND_MOUNT": os.path.join(d, "mount"), "ONEMIND_SYSTEMCTL": os.path.join(d, "systemctl")}

    def put(self, path, text):
        with open(path, "w") as f:
            f.write(text)

    def run_it(self, **env):
        r = subprocess.run(["sh", SCRIPT, self.saved], env={**self.env, **env}, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)        # never fails the boot
        return r

    def calls(self):
        return text(self.log).splitlines() if os.path.exists(self.log) else []

    def test_first_boot_saves_this_boots_id_read_only_and_changes_nothing_else(self):
        self.put(self.etc, A + "\n")
        self.run_it()
        self.assertEqual(text(self.saved), A + "\n")
        self.assertEqual(stat.S_IMODE(os.stat(self.saved).st_mode), 0o444)
        self.assertEqual(self.calls(), [])                 # no mount, no journald restart on the first boot
        self.assertFalse(os.path.exists(self.saved + ".new"))

    def test_a_later_boot_puts_the_saved_id_back_and_restarts_journald(self):
        self.put(self.saved, A + "\n")
        self.put(self.etc, B + "\n")                       # the new per-boot id systemd made
        self.run_it()
        self.assertEqual(text(self.etc).strip(), A)
        calls = self.calls()
        self.assertEqual(calls[0], f"mount --bind {self.runf} {self.etc}")   # a /run copy: nothing holds /data
        self.assertEqual(text(self.runf), A + "\n")
        self.assertEqual(stat.S_IMODE(os.stat(self.runf).st_mode), 0o444)
        self.assertEqual(calls[1], f"mount -o remount,bind,ro {self.etc}")
        self.assertEqual(calls[-1], "systemctl restart systemd-journald.service")
        os.remove(self.log)
        self.run_it()                                      # the same id again: nothing to do
        self.assertEqual(self.calls(), [])

    def test_a_failed_mount_does_not_restart_journald(self):
        self.put(self.saved, A + "\n")
        self.put(self.etc, B + "\n")
        r = self.run_it(MOUNT_RC="32")
        self.assertEqual(self.calls(), [f"mount --bind {self.runf} {self.etc}"])
        self.assertIn("keeps its own", r.stderr)

    def test_a_damaged_saved_id_is_replaced_by_this_boots_id(self):
        for bad in ("", "xyz\n", "0" * 32 + "\n", A[:-1] + "\n", A.upper() + "\n"):
            with self.subTest(bad=bad):
                if os.path.exists(self.saved):
                    os.chmod(self.saved, 0o644)
                self.put(self.saved, bad)
                self.put(self.etc, B + "\n")
                self.run_it()
                self.assertEqual(text(self.saved), B + "\n")
                self.assertEqual(self.calls(), [])

    def test_no_valid_id_anywhere_writes_nothing(self):
        self.put(self.etc, "")
        r = self.run_it()
        self.assertFalse(os.path.exists(self.saved))
        self.assertIn("no valid machine id", r.stderr)

    def test_a_symlink_or_a_folder_is_left_alone(self):
        self.put(self.etc, B + "\n")
        target = os.path.join(self.tmp.name, "elsewhere")
        self.put(target, A + "\n")
        os.symlink(target, self.saved)
        self.run_it()
        self.assertEqual(text(target), A + "\n")
        self.assertEqual(self.calls(), [])
        os.remove(self.saved)
        os.mkdir(self.saved)
        self.run_it()
        self.assertEqual(os.listdir(self.saved), [])


class Unit(unittest.TestCase):
    def test_runs_after_data_and_before_everything_that_reads_the_id(self):
        u = unit()["Unit"]
        self.assertEqual(u["DefaultDependencies"], "no")
        self.assertIn("onemind-data-layout.service", u["After"].split())
        before = set(" ".join(re.findall(r"(?m)^Before=(.*)$", text(UNIT))).split())
        for t in ("sysinit.target", "systemd-journal-flush.service", "systemd-networkd.service",
                  "NetworkManager.service"):
            self.assertIn(t, before)
        self.assertEqual(u["ConditionPathIsMountPoint"], "/data")
        self.assertNotIn("Requires", u)                     # a missing /data skips it; recovery mode is unchanged

    def test_never_fails_the_boot_and_is_enabled(self):
        s = unit()["Service"]
        self.assertEqual(s["Type"], "oneshot")
        self.assertTrue(s["ExecStart"].startswith("-/usr/lib/onemind/machine-id-keep "))
        self.assertTrue(os.access(SCRIPT, os.X_OK))
        link = os.path.join(BASE, "usr", "lib", "systemd", "system", "sysinit.target.wants", "onemind-machine-id.service")
        self.assertEqual(os.readlink(link), "../onemind-machine-id.service")

    def test_the_image_still_ships_an_empty_id_so_every_box_gets_its_own(self):
        body = text(os.path.join(ROOT, "os", "assemble", "assemble.py"))
        self.assertIn('open(etc, "w").close()', body)       # reset_machine_id, pinned in detail by test_machine_id.py

