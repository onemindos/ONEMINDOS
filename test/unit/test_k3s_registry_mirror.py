# SPDX-License-Identifier: Apache-2.0
"""Market 3.0 task 9: the k3s embedded registry mirror, so a worker pulls an app's image from a peer.

Static checks of the three image files (no VM needed): k3s is told to run the mirror, every registry takes
part with no endpoint of ours (so a box without peers pulls as before), and the peer port 5001 is open on the
mesh interface only. That two machines really share an image is the two-node QEMU test, UNVERIFIED for now.
"""
import os, re, unittest

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BASE = os.path.join(ROOT, "os", "rootfs", "layers", "base")
ONE = os.path.join(ROOT, "os", "rootfs", "layers", "onemind")


def rd(*p):
    with open(os.path.join(*p)) as f:
        return f.read()


class RegistryMirror(unittest.TestCase):
    def test_k3s_runs_the_embedded_mirror(self):
        cfg = yaml.safe_load(rd(BASE, "etc/rancher/k3s/config.yaml.d/30-onemind-registry-mirror.yaml"))
        self.assertEqual(cfg, {"embedded-registry": True})

    def test_every_registry_takes_part_with_no_endpoint_of_ours(self):
        reg = yaml.safe_load(rd(BASE, "etc/rancher/k3s/registries.yaml"))
        self.assertEqual(reg, {"mirrors": {"*": None}})  # no endpoint: peers first, then the registry itself

    def test_the_peer_port_is_open_on_the_mesh_only(self):
        rules = [ln for ln in rd(BASE, "etc/onemind/host.d/20-k3s-registry-mirror.nft").splitlines()
                 if ln.strip() and not ln.lstrip().startswith("#")]
        self.assertEqual(rules, ['add rule inet onemind_host input iifname "tailscale0" tcp dport 5001 accept'])
        self.assertNotRegex(rd(ONE, "usr/lib/onemind/host.nft"), r"\b5001\b")  # nothing else offers it
        unit = rd(ONE, "usr/lib/systemd/system/onemind-firewall.service")
        self.assertRegex(unit, r"/etc/onemind/host\.d/\*\.nft")  # the drop-in is loaded after host.nft


if __name__ == "__main__":
    unittest.main()
