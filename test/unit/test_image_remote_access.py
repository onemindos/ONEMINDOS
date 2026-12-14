# SPDX-License-Identifier: Apache-2.0
"""Remote access in the image, host side (NETWORKING.md §4.4): the relay link removal unit, the router-port opening and
its firewall chain. The Go side is tested in internal/host/remoteaccess_test.go and internal/relay/hostlink_test.go."""
import os, re, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
UNITS = "os/rootfs/layers/onemind/usr/lib/systemd/system"
RULES = "os/rootfs/layers/onemind/usr/lib/onemind/host.nft"


def rd(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return f.read()


def directives(text):
    out = {}
    for m in re.finditer(r"^(\w+)=(.*)$", text, re.M):
        out.setdefault(m.group(1), []).append(m.group(2))
    return out


class RemoteAccessImage(unittest.TestCase):
    def test_remote_port_chain_is_empty_and_reached_by_neither_pods_nor_the_relay(self):
        r = rd(RULES)
        self.assertRegex(r, r"chain remote_port \{\s*\}")
        inp = re.search(r"chain input \{(.*?)\n  \}", r, re.S).group(1)
        lines = [l.strip() for l in inp.splitlines() if l.strip() and not l.strip().startswith("#")]
        i = lines.index("jump remote_port")
        self.assertGreater(i, lines.index('iifname "om-relay" jump relay'))
        self.assertGreater(i, lines.index("ip saddr @pod4 jump pods"))
        self.assertLess(i, lines.index("ip saddr @lan4 jump lan"))
        for chain in ("relay", "pods"):  # both end in drop, so their traffic never reaches remote_port
            body = re.search(r"chain %s \{(.*?)\n  \}" % chain, r, re.S).group(1)
            self.assertEqual([l.strip() for l in body.splitlines() if l.strip() and not l.strip().startswith("#")][-1], "drop")

    def test_go_writes_only_the_two_ports_into_that_chain(self):
        go = rd("internal/host/remoteaccess.go")
        self.assertIn('RemotePortChain = "remote_port"', go)
        self.assertIn('var remotePortRules = []string{"tcp dport 8444 accept", "udp dport 3478 accept"}', go)

    def test_firewall_remote_unit_loads_only_its_file_with_net_admin_only(self):
        d = directives(rd(UNITS, "onemind-firewall-remote.service"))
        self.assertEqual(d["ExecStart"], ["/usr/sbin/nft -f /data/onemind/firewall/remote.nft"])
        self.assertEqual(d["ExecStartPre"], ["/usr/sbin/nft -c -f /data/onemind/firewall/remote.nft"])
        self.assertEqual(d["CapabilityBoundingSet"], ["CAP_NET_ADMIN"])
        self.assertEqual(d["ReadOnlyPaths"], ["/data"])
        self.assertEqual(d["PartOf"], ["onemind-firewall.service"])
        self.assertIn('Path: filepath.Join(*fwDir, "remote.nft")', rd("cmd/onemindd/host.go"))
        self.assertIn('"onemind-firewall-remote.service"', rd("cmd/onemindd/host.go"))

    def test_removal_unit_runs_relay_link_remove_and_tolerates_missing_run_folders(self):
        d = directives(rd(UNITS, "onemind-relay-link-remove.service"))
        self.assertEqual(d["ExecStart"], ["/usr/bin/onemindd relay link remove"])
        self.assertEqual(d["ReadWritePaths"], ["/data/onemind/relay -/run/NetworkManager -/run/systemd/network -/run/onemind-relay"])
        self.assertNotIn("WantedBy", d)  # never at boot: only when the owner turns Remote access off or changes it
        go = rd("internal/relay/hostlink.go")
        for unit in ("onemind-relay-link.service", "onemind-relay-link-nm.service", "onemind-relay-link-remove.service"):
            self.assertIn(f'"{unit}"', go)
            self.assertTrue(os.path.exists(os.path.join(ROOT, UNITS, unit)), unit)

    def test_registry_lists_both_units(self):
        reg = rd("os/rootfs/layers/onemind/usr/lib/onemind/services.yaml")
        for unit in ("onemind-relay-link-remove.service", "onemind-firewall-remote.service"):
            self.assertIn(f"unit: {unit}", reg)


if __name__ == "__main__":
    unittest.main()


class MeshReachFollowsTheRelay(unittest.TestCase):
    """While the hub has a relay link, the DERP map must not name the hub's LAN address (an away device on an
    overlapping 192.168.1.x network would dial a stranger's machine): the path unit reruns the mesh setup on a change."""

    def test_the_path_unit_watches_the_link_and_reruns_the_mesh_setup(self):
        d = directives(rd(UNITS, "onemind-mesh-reach.path"))
        self.assertEqual(d["PathChanged"], ["/data/onemind/relay/link.json"])
        self.assertEqual(d["Unit"], ["onemind-mesh-setup.service"])
        self.assertEqual(d["RequiresMountsFor"], ["/data"])
        self.assertEqual(d["WantedBy"], ["paths.target"])
        self.assertIn("    systemctl enable onemind-mesh-reach.path >/dev/null; \\\n", rd("os/rootfs/Containerfile"))

    def test_the_mesh_setup_it_runs_is_the_idempotent_every_boot_one(self):
        d = directives(rd(UNITS, "onemind-mesh-setup.service"))
        self.assertEqual(d["Type"], ["oneshot"])
        self.assertEqual(d["ExecStart"], ["/usr/lib/onemind/onemind-firstboot mesh"])
        fb = rd("os/rootfs/layers/onemind/usr/lib/onemind/onemind_firstboot.py")
        self.assertIn('self.relay_link = j("data", "onemind", "relay", "link.json")', fb)
        self.assertIn("reach_mode(st, os.path.exists(p.relay_link))", fb)
        self.assertIn('DefaultLinkPath = "/data/onemind/relay/link.json"', rd("internal/relay/link.go"))
