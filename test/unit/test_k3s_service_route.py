# SPDX-License-Identifier: Apache-2.0
"""k3s-service-route: k3s's service network gets a route that does not depend on the LAN having a router.

Train alpha-6 F42: on a box with no default route (an offline LAN, or the battery's QEMU restrict=on network) every
connection from the gateway to an app's ClusterIP failed before kube-proxy could rewrite it, so the app proxy said
"installed but not answering" (502). Reproduced on an R530 lab VM by deleting the default route; the route this script
adds made the same request answer 200, with and without a default route. Proven here without a VM: what the script
runs, that it is idempotent, and that it is wired before k3s and kept out of every LAN and NetworkManager view."""
import os
import re
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "os/rootfs/layers/base/usr/lib/onemind/k3s-service-route"
UNIT = ROOT / "os/rootfs/layers/base/usr/lib/systemd/system/k3s.service"
NM = ROOT / "os/rootfs/layers/networkmanager/etc/NetworkManager/conf.d/10-onemind.conf"
LIB = ROOT / "os/rootfs/layers/onemind/usr/lib/onemind"


class ServiceRoute(unittest.TestCase):
    def run_script(self, link_exists, default="", addrs=""):
        """Run the script with a fake `ip`: (the calls it made, the node-ip env file's text or None)."""
        with tempfile.TemporaryDirectory() as d:
            log, env = os.path.join(d, "calls"), os.path.join(d, "run", "k3s-node-ip.env")
            for name, text in (("default", default), ("addrs", addrs)):
                with open(os.path.join(d, name), "w") as f:
                    f.write(text)
            fake = os.path.join(d, "ip")
            with open(fake, "w") as f:
                f.write("#!/bin/sh\necho \"$*\" >> %s\n" % log
                        + ('[ "$1 $2" = "link show" ] && exit %d\n' % (0 if link_exists else 1))
                        + '[ "$*" = "-4 route show default" ] && exec cat %s/default\n' % d
                        + '[ "$*" = "-4 -o addr show scope global" ] && exec cat %s/addrs\n' % d + "exit 0\n")
            os.chmod(fake, stat.S_IRWXU)
            subprocess.run(["sh", str(SCRIPT)], env={"PATH": d + ":/usr/bin:/bin", "ONEMIND_K3S_NODE_ENV": env},
                           check=True)
            with open(log) as f:
                calls = f.read().splitlines()
            return calls, (Path(env).read_text() if os.path.exists(env) else None)

    def test_makes_the_link_once_and_replaces_the_route(self):
        calls, _ = self.run_script(False, default="default via 192.0.2.1 dev eth0\n")
        self.assertEqual(calls[:4], ["link show kube-svc0", "link add kube-svc0 type dummy", "link set kube-svc0 up",
                                     "route replace 10.43.0.0/16 dev kube-svc0"])
        calls, _ = self.run_script(True, default="default via 192.0.2.1 dev eth0\n")
        self.assertEqual(calls[:3], ["link show kube-svc0", "link set kube-svc0 up",
                                     "route replace 10.43.0.0/16 dev kube-svc0"])

    # `ip -4 -o addr show scope global` lines (TEST-NET addresses stand for the LAN's).
    LAN = "2: enp0s1    inet 192.0.2.15/24 brd 192.0.2.255 scope global dynamic enp0s1\\       valid_lft 86000sec\n"
    PLUMBING = ("5: cni0    inet 198.51.100.1/24 brd 198.51.100.255 scope global cni0\\       valid_lft forever\n"
                "6: tailscale0    inet 203.0.113.1/32 scope global tailscale0\\       valid_lft forever\n")

    def test_no_ipv4_router_pins_the_node_to_its_lan_ipv4_address(self):
        # Train alpha-6 F42: with only an IPv6 default route, k3s took its IPv6 address and built an IPv6-only cluster.
        _, env = self.run_script(True, default="", addrs=self.LAN + self.PLUMBING)
        self.assertEqual(env, "ONEMIND_K3S_NODE_ARGS=--node-ip=192.0.2.15 --flannel-iface=enp0s1\n")

    def test_a_normal_lan_leaves_k3s_to_choose_as_before(self):
        _, env = self.run_script(True, default="default via 192.0.2.1 dev enp0s1 proto dhcp\n", addrs=self.LAN)
        self.assertIsNone(env)

    def test_no_address_or_two_addresses_pins_nothing(self):
        self.assertIsNone(self.run_script(True, addrs=self.PLUMBING)[1])
        two = self.LAN + self.LAN.replace("enp0s1", "enp0s2").replace("192.0.2.15", "192.0.2.16")
        self.assertIsNone(self.run_script(True, addrs=two)[1])

    def test_k3s_reads_the_file_after_the_script_wrote_it(self):
        unit = UNIT.read_text()
        self.assertIn("EnvironmentFile=-/run/onemind/k3s-node-ip.env\n", unit)
        self.assertIn("/run/onemind/k3s-node-ip.env", SCRIPT.read_text())  # the default the unit reads
        # systemd reads an EnvironmentFile again for every command it starts (verified on the box: a file written by
        # ExecStartPre is in ExecStart's environment). `k3s server` has no environment variable for --node-ip, so the
        # flag rides on the command line; K3S_EXTRA_ARGS stays free for the image and the battery's bad-k3s bundles.
        self.assertRegex(unit, r"ExecStart=/usr/local/bin/k3s server .* \$K3S_EXTRA_ARGS \$ONEMIND_K3S_NODE_ARGS\n")

    def test_only_the_service_range_never_a_default_route(self):
        text = SCRIPT.read_text()
        self.assertNotRegex(text, r"route (add|replace) default")
        code = [l for l in text.splitlines() if not l.lstrip().startswith("#")]
        self.assertFalse([l for l in code if re.search(r"(link|route) \S+.*\b(address|src)\b", l)], "the kernel picks the source")
        nft = (LIB / "host.nft").read_text()
        self.assertIn("10.43.0.0/16", re.search(r"set pod4 \{[^}]*\}", nft).group(0))

    def test_wired_before_k3s_and_never_fatal(self):
        unit = UNIT.read_text()
        self.assertIn("ExecStartPre=-/usr/lib/onemind/k3s-service-route\n", unit)
        self.assertLess(unit.index("k3s-service-route"), unit.index("ExecStart=/usr/local/bin/k3s"))
        self.assertTrue(os.access(SCRIPT, os.X_OK))

    def test_the_link_is_cluster_plumbing_everywhere(self):
        self.assertIn("interface-name:kube-svc0", NM.read_text())
        fb = (LIB / "onemind_firstboot.py").read_text()
        virtual = re.search(r"VIRTUAL_IFACES = \(([^)]*)\)", fb).group(1)
        self.assertIn('"kube"', virtual)  # never taken for the LAN address
        screen = (LIB / "onemind_screen.py").read_text()
        self.assertRegex(screen, r'skip = \([^)]*"kube"')  # never shown as a network on the box screen


if __name__ == "__main__":
    unittest.main()
