# SPDX-License-Identifier: Apache-2.0
"""I2: static checks on the files that put gpsd on the image for the box's own position. Stdlib only.

gpsd is installed but never runs until a GNSS receiver appears; it listens on loopback only; the heavy and python3-pulling
packages stay off the image. The booted proof (a recorded NMEA feed, a receiver hot-plug) is a device and CI-image check."""
import os, re, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
UNITS = "os/rootfs/layers/onemind/usr/lib/systemd/system"
RULES = "os/rootfs/layers/onemind/usr/lib/udev/rules.d/71-onemind-gnss.rules"


def rd(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return f.read().replace("\r\n", "\n")


def code(text):
    return re.sub(r"(?m)^\s*#.*$", "", text)


class Gpsd(unittest.TestCase):
    def test_gpsd_is_in_the_debian_list_and_the_heavy_packages_are_not(self):
        words = set(re.sub(r"#.*", "", rd("os/rootfs/packages/debian-common.txt")).split())
        self.assertIn("gpsd", words)
        self.assertFalse({"gpsd-clients", "gpsd-tools", "python3-gps"} & words)  # 410 MB of GTK/SciPy; python3

    def test_debian_units_are_masked_so_nothing_listens_without_a_receiver(self):
        cf = rd("os/rootfs/Containerfile")
        m = re.search(r"systemctl mask ([^;\\]*gpsd\.service[^;\\]*)>/dev/null", cf)
        self.assertIsNotNone(m)
        self.assertTrue({"gpsd.service", "gpsd.socket", "gpsdctl@.service"} <= set(m.group(1).split()))
        self.assertNotRegex(cf, r"systemctl (enable|unmask)[^;]*gpsd")

    def test_the_daemon_is_loopback_only(self):
        unit = rd(UNITS, "onemind-gpsd.service")
        exec_start = re.search(r"(?m)^ExecStart=(.*)$", unit).group(1)
        self.assertNotRegex(exec_start, r"(^|\s)-G(\s|$)")      # -G would listen on every address
        self.assertNotIn("0.0.0.0", unit)
        self.assertIn("-S 2947", exec_start)
        self.assertRegex(unit, r"(?m)^IPAddressDeny=any$")
        self.assertRegex(unit, r"(?m)^IPAddressAllow=localhost$")
        self.assertNotRegex(code(unit), r"(?m)^\[Install\]")      # never enabled at boot
        self.assertNotIn("gpsd.socket", code(unit))

    def test_the_receiver_unit_is_bound_to_the_device_and_adds_it_by_name(self):
        unit = rd(UNITS, "onemind-gpsd-add@.service")
        self.assertIn("BindsTo=dev-%i.device", unit)
        self.assertIn("Requires=onemind-gpsd.service", unit)
        self.assertIn("ExecStart=/usr/sbin/gpsdctl add /dev/%I", unit)
        self.assertIn("gpsdctl remove /dev/%I", unit)
        self.assertNotRegex(code(unit), r"(?m)^\[Install\]")

    def test_the_udev_rule_starts_the_unit_only_for_a_gnss_receiver_on_a_tty(self):
        rules = code(rd(RULES))
        self.assertIn('SUBSYSTEM!="tty", GOTO="onemind_gnss_end"', rules)
        self.assertIn('KERNEL!="ttyUSB[0-9]*|ttyACM[0-9]*", GOTO="onemind_gnss_end"', rules)
        self.assertIn('ENV{SYSTEMD_WANTS}+="onemind-gpsd-add@%k.service"', rules)
        # The only line that starts the unit is reached through a receiver match.
        self.assertEqual(rules.count("SYSTEMD_WANTS"), 1)
        self.assertRegex(rules, r'(?m)^GOTO="onemind_gnss_end"$')  # an unmatched tty falls through to the end


if __name__ == "__main__":
    unittest.main()
