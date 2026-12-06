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
    def run_script(self, link_exists):
        with tempfile.TemporaryDirectory() as d:
            log = os.path.join(d, "calls")
            fake = os.path.join(d, "ip")
            with open(fake, "w") as f:
                f.write("#!/bin/sh\necho \"$*\" >> %s\n" % log
                        + ('[ "$1 $2" = "link show" ] && exit %d\n' % (0 if link_exists else 1)) + "exit 0\n")
            os.chmod(fake, stat.S_IRWXU)
            env = {"PATH": d + ":/usr/bin:/bin"}
            subprocess.run(["sh", str(SCRIPT)], env=env, check=True)
            with open(log) as f:
                return f.read().splitlines()

    def test_makes_the_link_once_and_replaces_the_route(self):
        self.assertEqual(self.run_script(False), ["link show kube-svc0", "link add kube-svc0 type dummy",
                                                  "link set kube-svc0 up", "route replace 10.43.0.0/16 dev kube-svc0"])
        self.assertEqual(self.run_script(True), ["link show kube-svc0", "link set kube-svc0 up",
                                                 "route replace 10.43.0.0/16 dev kube-svc0"])

    def test_only_the_service_range_never_a_default_route(self):
        text = SCRIPT.read_text()
        self.assertNotRegex(text, r"route (add|replace) default")
        code = [l for l in text.splitlines() if not l.lstrip().startswith("#")]
        self.assertFalse([l for l in code if re.search(r"\baddr(ess)?\b|\bsrc\b", l)], "the kernel picks the source")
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
