# SPDX-License-Identifier: Apache-2.0
"""rv7 OS-11: units that check certificate dates wait for a good clock, with a bounded wait so an offline box boots.

Debian native first (founder rule 2026-12-06, Debian-native audit row 3): the wait is Debian's own unit,
chrony-wait.service (shipped by the chrony package), pulled in by time-sync.target, with a OneMind drop-in that asks
chronyd on its Unix socket (OneMind's chrony has no UDP command port: cmdport 0), waits at most 60 s and never fails.
The Ubuntu CI hedge (systemd-timesyncd) uses systemd's systemd-time-wait-sync.service the same way. The update,
catalog and fabric-join units order after time-sync.target; first boot re-runs the wait unit before it makes the box
CA. That a booted box reaches time-sync.target, and that chronyc reaches chronyd through the sandbox, is proven only
on a booted box (UNVERIFIED here: `systemctl status chrony-wait`, `journalctl -u chrony-wait`)."""
import os, re, subprocess, sys, tempfile, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ONE = os.path.join(ROOT, "os", "rootfs", "layers", "onemind")
DEB = os.path.join(ROOT, "os", "rootfs", "layers", "debian-services")
LIB = os.path.join(ONE, "usr", "lib", "onemind")
UNITS = os.path.join(ONE, "usr", "lib", "systemd", "system")
CHRONY_WAIT = os.path.join(DEB, "usr", "lib", "systemd", "system", "chrony-wait.service.d", "10-onemind.conf")
TIME_WAIT_SYNC = os.path.join(UNITS, "systemd-time-wait-sync.service.d", "10-onemind.conf")
sys.path.insert(0, LIB)
sys.path.insert(1, os.path.join(ROOT, "core"))
import onemind_firstboot as fb  # noqa: E402


def text(*p):
    with open(os.path.join(*p)) as f:
        return f.read()


def directives(path):
    """{section: [(key, value), ...]} in file order, so a reset line (`ExecStart=`) stays visible."""
    out, section = {}, None
    for line in text(path).splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("["):
            section = line.strip("[]")
            out.setdefault(section, [])
            continue
        k, _, v = line.partition("=")
        out[section].append((k, v))
    return out


def values(d, section, key):
    return [v for k, v in d.get(section, []) if k == key]


def unit(name):
    import configparser
    c = configparser.ConfigParser(strict=False, interpolation=None)
    c.optionxform = str
    c.read(os.path.join(UNITS, name))
    return c


class DebianChronyWait(unittest.TestCase):
    def setUp(self):
        self.d = directives(CHRONY_WAIT)

    def test_the_custom_script_and_unit_are_gone(self):
        self.assertFalse(os.path.exists(os.path.join(LIB, "clock-wait")))
        self.assertFalse(os.path.exists(os.path.join(UNITS, "onemind-clock-wait.service")))
        self.assertFalse(os.path.lexists(os.path.join(UNITS, "time-sync.target.wants", "onemind-clock-wait.service")))

    def test_it_asks_chronyd_on_its_unix_socket_with_a_bound_and_cannot_fail(self):
        exec_start = values(self.d, "Service", "ExecStart")
        self.assertEqual(exec_start[0], "")                  # reset Debian's line (UDP on 127.0.0.1, 180 s)
        self.assertEqual(len(exec_start), 2)
        argv = exec_start[1].split()
        self.assertEqual(argv[:3], ["-/usr/bin/timeout", "80", "/usr/bin/chronyc"])   # '-': never fails the unit
        self.assertEqual(argv[3:6], ["-n", "-h", "/run/chrony/chronyd.sock"])        # no DNS, socket only
        self.assertEqual(argv[6], "waitsync")
        tries, max_correction, max_skew, interval = argv[7:11]
        self.assertEqual((max_correction, max_skew), ("1.0", "0"))  # synchronised, less than 1 s left to correct
        self.assertLessEqual(int(tries) * float(interval), 60)      # an offline box waits at most a minute
        self.assertLess(int(tries) * float(interval), int(argv[1]))
        timeout = int(values(self.d, "Service", "TimeoutStartSec")[-1].rstrip("s"))
        pre = values(self.d, "Service", "ExecStartPre")
        self.assertEqual(len(pre), 1)
        self.assertTrue(pre[0].startswith("-/usr/bin/timeout "), pre)              # bounded, never fatal
        self.assertIn("-S /run/chrony/chronyd.sock", pre[0])                       # chronyc needs the socket at start
        pre_bound = int(pre[0].split()[1])
        self.assertLess(pre_bound + int(argv[1]), timeout)   # systemd's own timeout would fail the unit

    def test_the_sandbox_lets_root_reach_the_socket_and_nothing_else(self):
        s = dict(self.d["Service"])
        self.assertEqual(s["DynamicUser"], "no")             # Debian's unit runs as a dynamic user over UDP
        self.assertEqual(s["PrivateUsers"], "no")
        # List settings merge with Debian's lines (AF_INET AF_INET6), so each is reset before OneMind's value.
        self.assertEqual(values(self.d, "Service", "CapabilityBoundingSet"), ["", "CAP_DAC_OVERRIDE"])  # /run/chrony: 0700
        self.assertEqual(values(self.d, "Service", "RestrictAddressFamilies"), ["", "AF_UNIX"])
        self.assertEqual(s["ReadWritePaths"], "-/run/chrony")             # chronyc makes its own socket there
        self.assertEqual(s["PrivateNetwork"], "yes")
        self.assertEqual(s["NoNewPrivileges"], "yes")
        self.assertEqual(values(self.d, "Service", "IPAddressAllow"), [""])  # drop Debian's localhost allowance

    def test_chrony_answers_only_on_its_unix_socket(self):
        """Why the drop-in changes Debian's ExecStart: the stock line asks over UDP, which cmdport 0 closes."""
        conf = text(DEB, "etc", "chrony", "conf.d", "20-onemind-lan.conf")
        self.assertIn("cmdport 0", conf.splitlines())

    def test_time_sync_target_pulls_in_the_wait_unit_of_each_leg(self):
        c = text(ROOT, "os", "rootfs", "Containerfile")
        debian = c[c.index("      cp -a /tmp/onemind/debian-services/. /; \\"):]
        debian, other = debian.split("    else ", 1)
        self.assertIn("systemctl add-wants time-sync.target chrony-wait.service >/dev/null;", debian)
        other = other.split("fi;", 1)[0]
        self.assertIn("systemctl enable systemd-timesyncd.service", other)
        self.assertIn("systemctl add-wants time-sync.target systemd-time-wait-sync.service >/dev/null;", other)


class UbuntuTimeWaitSync(unittest.TestCase):
    def test_bounded_and_never_fails(self):
        d = directives(TIME_WAIT_SYNC)
        self.assertIn("systemd-timesyncd.service", values(d, "Unit", "After"))
        exec_start = values(d, "Service", "ExecStart")
        self.assertEqual(exec_start[0], "")
        argv = exec_start[1].split()
        self.assertEqual(argv[0], "-/usr/bin/timeout")
        self.assertLessEqual(int(argv[1]), 60)
        self.assertEqual(argv[2], "/usr/lib/systemd/systemd-time-wait-sync")
        self.assertLess(int(argv[1]), int(values(d, "Service", "TimeoutStartSec")[-1].rstrip("s")))


class Units(unittest.TestCase):
    def test_units_that_check_certificate_dates_wait_for_the_clock(self):
        for name in ("onemind-update.service", "onemind-catalog.service", "onemind-fabric-join.service"):
            u = unit(name)["Unit"]
            self.assertIn("time-sync.target", u["After"].split(), name)
            self.assertIn("time-sync.target", u["Wants"].split(), name)

    def test_units_on_every_boot_of_a_lan_only_box_do_not_wait(self):
        for name in ("onemind-mesh-setup.service", "onemind-gateway.service", "onemind-firstboot.service"):
            self.assertNotIn("time-sync.target", text(UNITS, name), name)


class FirstBoot(unittest.TestCase):
    def test_the_box_ca_is_made_after_the_clock_wait(self):
        src = text(LIB, "onemind_firstboot.py")
        body = src[src.index("def configure("):]
        self.assertLess(body.index("wait_for_clock(p.units)"), body.index("make_ca(p, box)"))
        # Under a test root (fb.Paths(tmp)) there are no unit files, so tests never restart a unit on the runner.
        self.assertEqual(fb.Paths("/x").units, "/x/usr/lib/systemd/system")

    def wait_units(self, *names):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d = tmp.name
        for n in names:
            open(os.path.join(d, n), "w").close()
        return d

    def test_wait_for_clock_reruns_the_legs_wait_unit_with_a_bound_and_is_never_fatal(self):
        for present, expected in ((("chrony-wait.service", "systemd-time-wait-sync.service"), "chrony-wait.service"),
                                  (("systemd-time-wait-sync.service",), "systemd-time-wait-sync.service")):
            run = mock.Mock()
            fb.wait_for_clock(self.wait_units(*present), runner=run)
            # restart, not start: by the time the wizard runs, an offline boot's wait may be long over.
            self.assertEqual(run.call_args.args[0], ["systemctl", "restart", expected])
            self.assertGreater(run.call_args.kwargs["timeout"], 120)    # past the unit's own TimeoutStartSec
            self.assertFalse(run.call_args.kwargs["check"])
        boom = mock.Mock(side_effect=subprocess.TimeoutExpired("systemctl", 130))
        with mock.patch.object(fb, "log") as log:
            fb.wait_for_clock(self.wait_units("chrony-wait.service"), runner=boom)   # no exception
        self.assertIn("clock wait skipped", log.call_args.args[0])

    def test_no_wait_unit_means_no_wait(self):
        run = mock.Mock()
        fb.wait_for_clock(self.wait_units(), runner=run)
        run.assert_not_called()
        self.assertEqual(fb.CLOCK_WAIT_UNITS, ("chrony-wait.service", "systemd-time-wait-sync.service"))


if __name__ == "__main__":
    unittest.main()
