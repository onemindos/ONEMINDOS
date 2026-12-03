# SPDX-License-Identifier: Apache-2.0
"""Persistent journal within a budget (rv7 OS-02): onemind-data-layout makes /var/log/journal on the data partition
and journal-keep trims older boots' journals (os/rootfs/layers/base/usr/lib/onemind/journal-keep). That a booted box
keeps its journal across a reboot (`journalctl -b -1`) is a QEMU check still to be pre-registered: UNVERIFIED here."""
import configparser, os, re, shutil, subprocess, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BASE = os.path.join(ROOT, "os", "rootfs", "layers", "base")
KEEP = os.path.join(BASE, "usr", "lib", "onemind", "journal-keep")
UNITS = os.path.join(BASE, "usr", "lib", "systemd", "system")


def rd(*p):
    with open(os.path.join(*p)) as f:
        return f.read()


def ini(text):
    c = configparser.ConfigParser(strict=False, interpolation=None)
    c.optionxform = str
    c.read_string(text)
    return c


class Wiring(unittest.TestCase):
    def test_layout_makes_the_folder_before_the_binds(self):
        drop = ini(rd(UNITS, "onemind-data-layout.service.d", "25-journal.conf"))
        self.assertEqual(drop["Service"]["ExecStartPost"], "-/usr/lib/onemind/journal-keep /data/state/var-log/journal")
        layout = rd(UNITS, "onemind-data-layout.service")
        self.assertRegex(layout, r"for d in [^;]*\bvar-log\b[^;]*; do mkdir -p")   # the parent exists first
        # /var/log is bound only after the layout service (so after its ExecStartPost) has finished
        for line in rd(BASE, "etc", "fstab").splitlines():
            if re.match(r"/data/state/var-log\s+/var/log\s", line):
                self.assertIn("x-systemd.requires=onemind-data-layout.service", line)
                break
        else:
            self.fail("no /var/log bind in the base fstab")
        self.assertTrue(os.access(KEEP, os.X_OK))

    def test_journald_keeps_auto_and_the_caps(self):
        j = ini(rd(BASE, "etc", "systemd", "journald.conf.d", "10-onemind.conf"))["Journal"]
        # auto, not persistent: recovery mode's tmpfs /var/log has no journal folder and keeps the journal in RAM
        self.assertEqual(j["Storage"], "auto")
        self.assertEqual((j["SystemMaxUse"], j["SystemKeepFree"], j["RuntimeMaxUse"]), ("500M", "512M", "64M"))
        # the older boots' budget is the same 500M (in KiB)
        self.assertIn("KEEP_KIB=${ONEMIND_JOURNAL_KEEP_KIB:-512000}", rd(KEEP))
        self.assertEqual(int(j["SystemMaxUse"][:-1]) * 1024, 512000)

    def test_recovery_mode_has_no_journal_folder(self):
        check = rd(ROOT, "os", "recovery", "onemind-data-check")
        self.assertIn("for t in /var/tmp /var/lib/systemd /var/log /home /root", check)   # tmpfs, made empty
        self.assertNotIn("journal", check)


@unittest.skipUnless(shutil.which("bash") and shutil.which("du"), "needs bash and du")
class Keep(unittest.TestCase):
    CUR = "c" * 32

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.j = os.path.join(self.tmp.name, "var-log", "journal")
        os.makedirs(os.path.dirname(self.j))
        self.mid = os.path.join(self.tmp.name, "machine-id")
        with open(self.mid, "w") as f:
            f.write(self.CUR + "\n")

    def run_keep(self, keep_kib=1000):
        env = {"PATH": os.environ["PATH"], "ONEMIND_JOURNAL_KEEP_KIB": str(keep_kib), "ONEMIND_MACHINE_ID_FILE": self.mid}
        r = subprocess.run(["bash", KEEP, self.j], capture_output=True, text=True, timeout=30, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r

    def boot(self, mid, kib, age):
        d = os.path.join(self.j, mid)
        os.makedirs(d)
        with open(os.path.join(d, "system.journal"), "wb") as f:
            f.write(os.urandom(kib * 1024))
        t = 1_700_000_000 - age
        os.utime(os.path.join(d, "system.journal"), (t, t))
        os.utime(d, (t, t))
        return d

    def test_makes_the_folder_setgid(self):
        self.run_keep()
        self.assertTrue(os.path.isdir(self.j))
        self.assertEqual(os.stat(self.j).st_mode & 0o7777, 0o2755)
        self.run_keep()                                              # again: nothing changes, no error
        self.assertEqual(os.listdir(self.j), [])

    def test_keeps_the_newest_older_boots_within_the_budget(self):
        os.makedirs(self.j)
        newest = self.boot("1" * 32, 400, 10)
        second = self.boot("2" * 32, 400, 20)
        third = self.boot("3" * 32, 400, 30)
        oldest = self.boot("4" * 32, 100, 40)
        cur = self.boot(self.CUR, 900, 50)                         # journald's own: never counted or touched
        other = os.path.join(self.j, "not-a-boot")
        os.makedirs(other)
        out = self.run_keep(keep_kib=1000).stdout
        for d in (newest, second, cur, other):
            self.assertTrue(os.path.isdir(d), d)
        for d in (third, oldest):
            self.assertFalse(os.path.exists(d), d)
        self.assertIn("removed the journal of an older boot", out)

    def test_always_keeps_the_last_boot(self):
        os.makedirs(self.j)
        last = self.boot("1" * 32, 300, 10)
        older = self.boot("2" * 32, 10, 20)
        self.run_keep(keep_kib=100)
        self.assertTrue(os.path.isdir(last))                         # journalctl -b -1 keeps working
        self.assertFalse(os.path.exists(older))

    def test_never_follows_a_symlink(self):
        target = os.path.join(self.tmp.name, "elsewhere")
        os.makedirs(os.path.join(target, "1" * 32))
        os.symlink(target, self.j)
        self.run_keep(keep_kib=0)
        self.assertTrue(os.path.isdir(os.path.join(target, "1" * 32)))
        os.unlink(self.j)
        os.makedirs(self.j)
        os.symlink(os.path.join(target, "1" * 32), os.path.join(self.j, "2" * 32))
        self.boot("3" * 32, 10, 10)
        self.run_keep(keep_kib=0)
        self.assertTrue(os.path.isdir(os.path.join(target, "1" * 32)))


if __name__ == "__main__":
    unittest.main()
