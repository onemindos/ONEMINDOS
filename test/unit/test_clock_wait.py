# SPDX-License-Identifier: Apache-2.0
"""rv7 OS-11: units that check certificate dates wait for a good clock, with a bounded wait so an offline box boots.

usr/lib/onemind/clock-wait waits for chrony (or systemd-timesyncd) at most N seconds and always exits 0;
onemind-clock-wait.service runs it before time-sync.target; the update, catalog and fabric-join units order after
time-sync.target; first boot waits before it makes the box CA. These tests run the script with a fake chronyc. That
a booted box reaches time-sync.target, and that chronyc reaches chronyd through the unit's sandbox, is proven only on a
booted box (UNVERIFIED here: `systemctl status onemind-clock-wait`, `journalctl -u onemind-clock-wait`)."""
import configparser, os, subprocess, sys, tempfile, time, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ONE = os.path.join(ROOT, "os", "rootfs", "layers", "onemind")
LIB = os.path.join(ONE, "usr", "lib", "onemind")
UNITS = os.path.join(ONE, "usr", "lib", "systemd", "system")
SCRIPT = os.path.join(LIB, "clock-wait")
sys.path.insert(0, LIB)
sys.path.insert(1, os.path.join(ROOT, "core"))
import onemind_firstboot as fb  # noqa: E402


def text(*p):
    with open(os.path.join(*p)) as f:
        return f.read()


def unit(name):
    c = configparser.ConfigParser(strict=False, interpolation=None)
    c.optionxform = str
    c.read(os.path.join(UNITS, name))
    return c


class Script(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.d = self.tmp.name
        self.count = os.path.join(self.d, "count")
        self.env = {"PATH": os.environ["PATH"], "COUNT": self.count,
                    "ONEMIND_CHRONYC": os.path.join(self.d, "none"), "ONEMIND_TIMESYNCD": os.path.join(self.d, "none"),
                    "ONEMIND_TIMESYNC_FLAG": os.path.join(self.d, "synchronized")}

    def chronyc(self, synced_after):
        """A fake chronyc: `waitsync` fails until it has been asked `synced_after` times."""
        p = os.path.join(self.d, "chronyc")
        with open(p, "w") as f:
            f.write('#!/bin/sh\necho "$*" >> "$COUNT"\n'
                    f'[ "$(wc -l < "$COUNT")" -ge {synced_after} ]\n')
        os.chmod(p, 0o755)
        self.env["ONEMIND_CHRONYC"] = p

    def run_it(self, *args):
        t = time.monotonic()
        r = subprocess.run(["sh", SCRIPT, *args], env=self.env, capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)         # never fails: the boot goes on either way
        return r, time.monotonic() - t

    def test_returns_as_soon_as_chrony_is_synchronised(self):
        self.chronyc(synced_after=2)
        r, took = self.run_it("20")
        self.assertIn("synchronised", r.stdout)
        self.assertLess(took, 10)
        asks = text(self.count).splitlines()
        self.assertEqual(len(asks), 2)
        self.assertEqual(asks[0], "-n waitsync 1 1.0 0 1")   # one check per call, no DNS, < 1 s left to correct

    def test_an_offline_box_goes_on_after_the_bound(self):
        self.chronyc(synced_after=10**6)
        r, took = self.run_it("2")
        self.assertIn("not synchronised after 2s", r.stderr)
        self.assertLess(took, 15)

    def test_timesyncd_is_read_from_its_flag_file(self):
        ts = os.path.join(self.d, "timesyncd")
        with open(ts, "w") as f:
            f.write("#!/bin/sh\n")
        os.chmod(ts, 0o755)
        self.env["ONEMIND_TIMESYNCD"] = ts
        r, _ = self.run_it("1")
        self.assertIn("not synchronised", r.stderr)
        open(self.env["ONEMIND_TIMESYNC_FLAG"], "w").close()
        r, _ = self.run_it("5")
        self.assertIn("synchronised", r.stdout)

    def test_no_time_service_does_not_wait_and_a_bad_argument_falls_back_to_60(self):
        r, took = self.run_it("abc")
        self.assertIn("no time service", r.stdout)
        self.assertLess(took, 5)


class Units(unittest.TestCase):
    def test_the_wait_unit_orders_time_sync_target_and_cannot_fail(self):
        u = unit("onemind-clock-wait.service")
        self.assertEqual(u["Unit"]["Before"], "time-sync.target")
        self.assertEqual(u["Unit"]["Wants"], "time-sync.target")
        self.assertIn("chrony.service", u["Unit"]["After"].split())
        s = u["Service"]
        self.assertEqual(s["Type"], "oneshot")
        argv = s["ExecStart"].split()
        self.assertEqual(argv[0], "-/usr/bin/timeout")       # '-': a timeout or an error never fails the unit
        hard, bound = int(argv[1]), int(argv[3])
        self.assertEqual(argv[2], "/usr/lib/onemind/clock-wait")
        self.assertLessEqual(bound, 60)                      # an offline box waits at most a minute
        self.assertLess(bound, hard)
        self.assertLess(hard, int(s["TimeoutStartSec"].rstrip("s")))   # systemd's own timeout would fail the unit
        self.assertEqual(s["ReadWritePaths"], "-/run/chrony")          # chronyc's socket; '-': none on timesyncd
        link = os.path.join(UNITS, "time-sync.target.wants", "onemind-clock-wait.service")
        self.assertEqual(os.readlink(link), "../onemind-clock-wait.service")

    def test_chrony_answers_only_on_its_unix_socket(self):
        """Why Debian's chrony-wait.service is not used: it asks over UDP on 127.0.0.1, which cmdport 0 closes."""
        conf = text(ROOT, "os", "rootfs", "layers", "debian-services", "etc", "chrony", "conf.d", "20-onemind-lan.conf")
        self.assertIn("cmdport 0", conf.splitlines())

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
        self.assertLess(body.index("wait_for_clock()"), body.index("make_ca(p, box)"))

    def test_wait_for_clock_runs_the_script_with_a_bound_and_is_never_fatal(self):
        with tempfile.TemporaryDirectory() as d:
            script = os.path.join(d, "clock-wait")
            with open(script, "w") as f:
                f.write("#!/bin/sh\n")
            os.chmod(script, 0o755)
            run = mock.Mock()
            fb.wait_for_clock(script, 7, runner=run)
            argv = run.call_args.args[0]
            self.assertEqual(argv, [script, "7"])
            self.assertGreater(run.call_args.kwargs["timeout"], 7)
            self.assertFalse(run.call_args.kwargs["check"])
            boom = mock.Mock(side_effect=subprocess.TimeoutExpired(script, 27))
            with mock.patch.object(fb, "log") as log:
                fb.wait_for_clock(script, 7, runner=boom)          # no exception
            self.assertIn("clock wait skipped", log.call_args.args[0])

    def test_no_script_means_no_wait(self):
        run = mock.Mock()
        fb.wait_for_clock("/nonexistent/clock-wait", 60, runner=run)
        run.assert_not_called()
        self.assertEqual(fb.CLOCK_WAIT, "/usr/lib/onemind/clock-wait")
        self.assertTrue(os.access(SCRIPT, os.X_OK))
