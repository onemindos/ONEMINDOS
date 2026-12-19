# SPDX-License-Identifier: Apache-2.0
"""The relay link in the image (TASKS-I I25, NETWORKING.md §4.4): wireguard-tools from Debian main, and the boot unit
that renders the saved systemd-networkd link into /run on networkd boards only. The renderer itself is tested in
internal/relay/link_test.go. Stdlib only."""
import os, re, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
UNIT = os.path.join(ROOT, "os/rootfs/layers/onemind/usr/lib/systemd/system/onemind-relay-link.service")


def rd(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return f.read()


class RelayLinkImage(unittest.TestCase):
    def test_wireguard_tools_from_debian(self):
        pkgs = [w for line in rd("os/rootfs/packages/debian-common.txt").splitlines()
                if not line.startswith("#") for w in line.split()]
        self.assertIn("wireguard-tools", pkgs)
        self.assertNotIn("wireguard", pkgs)            # no meta package: it Recommends a DKMS module
        self.assertIn('command -v wg >/dev/null || { echo "missing wg (wireguard-tools)"; exit 1; }', rd("os/rootfs/Containerfile"))

    def test_wireguard_tools_on_the_ubuntu_hedge_too(self):
        # The `command -v wg` check above runs on every leg, so the Ubuntu hedge list needs the package as well
        # (nightly ubuntu-hedge failed at rootfs 44/46 "missing wg (wireguard-tools)" from 2026-12-02 on).
        pkgs = [w for line in rd("os/rootfs/packages/ubuntu-common.txt").splitlines()
                if not line.startswith("#") for w in line.split()]
        self.assertIn("wireguard-tools", pkgs)
        self.assertNotIn("wireguard", pkgs)

    def test_unit_renders_the_saved_link_before_networkd(self):
        u = rd(UNIT)
        for line in ("ExecStart=/usr/bin/onemindd relay link apply", "Before=systemd-networkd.service",
                     "ConditionPathExists=/data/onemind/relay/link.json", "RequiresMountsFor=/data",
                     "WantedBy=systemd-networkd.service", "Type=oneshot"):
            self.assertIn(line, u)

    def test_enabled_only_on_networkd_boards(self):
        c = rd("os/rootfs/Containerfile")
        nm = re.search(r'if \[ "\$\(cat /usr/lib/onemind/network-stack\)" = networkmanager \]; then(.*?)\n\s*else (.*?); fi', c, re.S)
        self.assertIsNotNone(nm)
        self.assertNotIn("onemind-relay-link", nm.group(1))
        self.assertIn("onemind-relay-link.service", nm.group(2))

    def test_go_defaults_match_the_unit(self):
        link = rd("internal/relay/link.go")
        self.assertIn('DefaultLinkPath = "/data/onemind/relay/link.json"', link)
        self.assertIn('DefaultNetworkDir = "/run/systemd/network"', link)


if __name__ == "__main__":
    unittest.main()
