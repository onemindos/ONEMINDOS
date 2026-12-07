# SPDX-License-Identifier: Apache-2.0
"""Time with no internet (founder call 2026-12-07 #5): static checks on the files that let chrony take its time from a
USB GPS receiver through Debian's gpsd, and the QEMU check F74 (test/qemu/CRITERIA-FIRSTBOOT.md section 54). Stdlib only.

chrony carries a GPS reference clock on System V shared-memory segment 0, which chronyd creates as _chrony with mode
0660; onemind-gpsd.service (started only when a receiver is plugged in) is ordered after chrony and joins the _chrony
group, so gpsd can write the segment without a new capability. The booted proof with a real receiver is a hardware check
(LT-GPS-01); F74 proves the VM side: the refclock is loaded, the segment is chrony's, and gpsd stays off."""
import hashlib, importlib.util, os, re, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CONF = "os/rootfs/layers/debian-services/etc/chrony/conf.d/30-onemind-gps.conf"
GPSD = "os/rootfs/layers/onemind/usr/lib/systemd/system/onemind-gpsd.service"
CHRONY = "os/rootfs/layers/debian-services/usr/lib/systemd/system/chrony.service"


def rd(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return f.read().replace("\r\n", "\n")


def code(text):
    return [l.strip() for l in text.splitlines() if l.strip() and not l.lstrip().startswith("#")]


class ChronyGps(unittest.TestCase):
    def test_the_drop_in_names_the_gps_refclock_on_segment_0_for_chronys_group_only(self):
        lines = code(rd(CONF))
        refclocks = [l for l in lines if l.startswith("refclock ")]
        self.assertEqual(len(refclocks), 1, refclocks)
        f = refclocks[0].split()
        self.assertEqual(f[1:3], ["SHM", "0:perm=0660"])          # never 0666: no other local user feeds the clock
        opts = dict(zip(f[3::2], f[4::2]))
        self.assertEqual(opts.get("refid"), "GPS")
        self.assertGreaterEqual(float(opts.get("delay", "0")), 0.2)  # NMEA is coarse: network servers stay preferred
        self.assertNotIn("noselect", f)                              # offline, the GPS must be selectable
        self.assertIn("rtcsync", lines)                              # the hardware clock stays the fallback
        self.assertFalse([l for l in lines if l.split()[0] in ("local", "makestep", "server", "pool")], lines)

    def test_the_drop_in_says_where_a_second_source_goes(self):
        self.assertRegex(rd(CONF), r"(?i)mesh radio")

    def test_chrony_runs_as_chrony_and_may_use_system_v_ipc(self):
        unit = rd(CHRONY)
        self.assertRegex(unit, r"(?m)^User=_chrony$")
        self.assertNotRegex(unit, r"(?m)^PrivateIPC=yes")          # would hide the segment from gpsd
        self.assertRegex(unit, r"(?m)^SystemCallFilter=@system-service")  # @system-service carries @ipc (shmget, shmat)


class GpsdFeedsChrony(unittest.TestCase):
    def setUp(self):
        self.unit = rd(GPSD)

    def test_gpsd_starts_after_chrony_and_joins_its_group(self):
        self.assertRegex(self.unit, r"(?m)^After=chrony\.service$")
        self.assertRegex(self.unit, r"(?m)^SupplementaryGroups=_chrony$")
        self.assertNotRegex(self.unit, r"(?m)^(Wants|Requires)=.*chrony")  # ordering only: chrony never starts gpsd

    def test_no_new_capability_and_no_private_ipc(self):
        caps = re.search(r"(?m)^CapabilityBoundingSet=(.*)$", self.unit).group(1).split()
        self.assertEqual(sorted(caps), ["CAP_CHOWN", "CAP_SETGID", "CAP_SETUID"])
        self.assertNotRegex(self.unit, r"(?m)^PrivateIPC=yes")
        self.assertNotRegex("\n".join(code(self.unit)), r"(?m)^\[Install\]")   # still never enabled at boot


class F74Registered(unittest.TestCase):
    def test_f74_is_pre_registered_and_its_hash_recorded(self):
        crit = rd("test/qemu/CRITERIA-FIRSTBOOT.md")
        self.assertIn("## 54. Amendment (2026-12-07): F74", crit)
        self.assertIn("| F74 |", crit)
        self.assertIn(hashlib.sha256(crit.encode()).hexdigest() + "  CRITERIA-FIRSTBOOT.md",
                      rd("test/qemu/PREREGISTRATION.sha256"))

    def test_f74_runs_right_after_f17_in_the_harness_and_the_smoke_list(self):
        fb = rd("test/qemu/firstboot.py")
        self.assertLess(fb.index("f17(vm)\n"), fb.index("f74(vm)\n"))
        self.assertIn('"F17", "F74", "F18"', rd("test/qemu/smoke_legs.py"))


def load_firstboot():
    spec = importlib.util.spec_from_file_location("firstboot_f74", os.path.join(ROOT, "test", "qemu", "firstboot.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class F74(unittest.TestCase):
    def setUp(self):
        self.fb = load_firstboot()
        self.good = "\n".join([
            "OSID=debian", "ACTIVE=active", "NRESTARTS=0", "SOURCES_RC=0",
            "SRC|^,?,203.0.113.15,2,6,0,0,0.000001,0.000001,0.0001",
            "SRC|#,?,GPS,0,3,0,0,0.000000000,0.000000000,0.000000000",
            "SHM|1314148400          0   660      80   812     0      1   998   998   998   998 0 0 0 4096 4096",
            "SHM|1314148401          1   600      80   900     0      1     0     0     0     0 0 0 0 4096 4096",
            "CHRONY_UID=998", "GPSD_ACTIVE=inactive", "PGREP=none", "GPSD_GROUPS=_chrony", "FAILED_RC=0", "FAILED="])

    def test_a_correct_box_passes(self):
        c = self.fb.f74_judge(self.good)
        self.assertTrue(all(c.values()), c)

    def test_each_missing_fact_fails(self):
        seg = "SHM|1314148400          0   660      80   812     0      1   998   998   998   998"
        for bad, key in ((self.good.replace("ACTIVE=active", "ACTIVE=failed"), "chrony_active"),
                         (self.good.replace("NRESTARTS=0", "NRESTARTS=4"), "chrony_active"),
                         (self.good.replace("SRC|#,?,GPS", "SRC|#,?,PPS"), "gps_refclock"),
                         (self.good.replace("SOURCES_RC=0", "SOURCES_RC=1"), "gps_refclock"),
                         (self.good.replace(seg, seg.replace(" 660 ", " 666 ")), "shm_owned_by_chrony"),
                         (self.good.replace(seg, seg.replace("998   998   998   998", "  0     0     0     0")), "shm_owned_by_chrony"),
                         (self.good.replace("SHM|1314148400", "SHM|1314148409"), "shm_owned_by_chrony"),
                         (self.good.replace("CHRONY_UID=998", "CHRONY_UID="), "shm_owned_by_chrony"),
                         (self.good.replace("GPSD_ACTIVE=inactive", "GPSD_ACTIVE=active"), "gpsd_off"),
                         (self.good.replace("PGREP=none", "PGREP=found-0"), "gpsd_off"),
                         (self.good.replace("GPSD_GROUPS=_chrony", "GPSD_GROUPS="), "gpsd_group"),
                         (self.good.replace("FAILED=", "FAILED=chrony.service loaded failed failed"), "no_failed"),
                         (self.good.replace("FAILED_RC=0", "FAILED_RC=1"), "no_failed")):
            c = self.fb.f74_judge(bad)
            self.assertFalse(c[key], key)

    def test_the_ubuntu_hedge_is_not_applicable(self):
        self.assertIsNone(self.fb.f74_judge("OSID=ubuntu"))


class Firmware(unittest.TestCase):
    """The same PR's firmware additions (research-output/debian-deep 01, section 4.3): MediaTek Wi-Fi/Bluetooth and Intel
    laptop sound ship on every x86 image, each with a licence row (test_firmware.py checks the rows in general)."""

    def test_new_laptop_firmware_is_in_the_shared_x86_list(self):
        listed = set(re.sub(r"#.*", "", rd("os/rootfs/firmware/debian-amd64.txt")).split())
        self.assertTrue({"firmware-mediatek", "firmware-sof-signed", "firmware-intel-sound"} <= listed)


if __name__ == "__main__":
    unittest.main()
