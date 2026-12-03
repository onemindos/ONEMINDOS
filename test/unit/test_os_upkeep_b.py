# SPDX-License-Identifier: Apache-2.0
"""Final review 2, OS upkeep B: OS-14 no suspend, OS-15 log rotation, OS-20 cloud CUPS (already masked), OS-21 firewall
stays loaded on stop, OS-22 carrier NAT is not the LAN. Static checks, stdlib only."""
import os, re, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LAYER = "os/rootfs/layers/onemind"


def rd(p):
    with open(os.path.join(ROOT, p), encoding="utf-8") as f:
        return f.read()


def words(p):
    return set(re.sub(r"#.*", "", rd(p)).split())


class NoSuspend(unittest.TestCase):
    def test_logind_ignores_lid_suspend_key_and_idle(self):
        c = rd(f"{LAYER}/usr/lib/systemd/logind.conf.d/10-onemind-no-suspend.conf")
        for k in ("HandleLidSwitch", "HandleLidSwitchExternalPower", "HandleLidSwitchDocked", "HandleSuspendKey", "IdleAction"):
            self.assertRegex(c, rf"(?m)^{k}=ignore$")

    def test_sleep_targets_are_masked(self):
        m = re.search(r"systemctl mask (sleep\.target[^;]*?) >/dev/null", rd("os/rootfs/Containerfile"))
        self.assertIsNotNone(m)
        self.assertTrue({"sleep.target", "suspend.target", "hibernate.target", "hybrid-sleep.target"} <= set(m.group(1).split()))


class LogRotation(unittest.TestCase):
    def test_logrotate_is_installed_and_its_timer_enabled(self):
        for leg in ("debian", "ubuntu"):
            self.assertIn("logrotate", words(f"os/rootfs/packages/{leg}-common.txt"), leg)
        self.assertIn("systemctl enable logrotate.timer", rd("os/rootfs/Containerfile"))

    def test_gate_logs_are_capped(self):
        c = rd(f"{LAYER}/etc/logrotate.d/onemind")
        self.assertIn("/data/onemind/gate.log", c)
        self.assertIn("/data/onemind/data-failures.log", c)
        self.assertRegex(c, r"(?m)^\s*rotate \d+$")
        self.assertRegex(c, r"(?m)^\s*size \d+k$")
        self.assertIn("copytruncate", c)       # the writers append with >> and hold no file handle

    def test_the_drop_in_does_not_repeat_the_stock_wtmp_btmp_stanzas(self):
        self.assertNotRegex(rd(f"{LAYER}/etc/logrotate.d/onemind"), r"/var/log/(wtmp|btmp)")  # duplicate entries make logrotate fail


class CloudPrinting(unittest.TestCase):
    def test_cloud_boards_still_mask_cups(self):   # OS-20 was fixed earlier; keep it pinned
        for board in ("cloud", "vm-do"):
            self.assertRegex(rd(f"os/boards/{board}/post-install.sh"), r"(?m)^systemctl mask cups\.service cups\.socket")


class FirewallStays(unittest.TestCase):
    def test_stop_does_not_delete_the_table(self):
        u = rd(f"{LAYER}/usr/lib/systemd/system/onemind-firewall.service")
        self.assertNotRegex(u, r"(?m)^ExecStop=")
        self.assertNotIn("delete table", u)
        self.assertIn("ExecStart=/usr/sbin/nft -f /usr/lib/onemind/host.nft", u)

    def test_load_is_a_replace_so_restart_has_no_gap(self):
        r = rd(f"{LAYER}/usr/lib/onemind/host.nft")
        self.assertRegex(r, r"(?m)^add table inet onemind_host\nflush table inet onemind_host$")


class CarrierNat(unittest.TestCase):
    def test_lan4_has_no_carrier_nat_range(self):
        r = rd(f"{LAYER}/usr/lib/onemind/host.nft")
        elems = re.search(r"set lan4 \{[^}]*elements = \{([^}]*)\}", r).group(1)
        self.assertNotIn("100.64.0.0/10", elems)
        self.assertIn("10.0.0.0/8", elems)

    def test_mesh_still_has_its_own_interface_rules(self):
        r = rd(f"{LAYER}/usr/lib/onemind/host.nft")
        self.assertRegex(r, r'iifname "tailscale0" tcp dport \{ 443, 8443, 7422 \} accept')


if __name__ == "__main__":
    unittest.main()
