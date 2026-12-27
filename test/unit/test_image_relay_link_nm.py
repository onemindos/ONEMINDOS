# SPDX-License-Identifier: Apache-2.0
"""The relay link on NetworkManager boards and its keep-up check in the image (NETWORKING.md §4.4). The Go side
(keyfile render, key secrecy, backoff) is tested in internal/relay/nm_test.go. Stdlib only."""
import os, re, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
UNITS = "os/rootfs/layers/onemind/usr/lib/systemd/system"


def rd(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return f.read()


def directives(text):
    return {m.group(1): m.group(2) for m in re.finditer(r"^(\w+)=(.*)$", text, re.M)}


class RelayLinkNetworkManager(unittest.TestCase):
    def test_nm_unit_renders_before_networkmanager(self):
        u = rd(UNITS, "onemind-relay-link-nm.service")
        for line in ("ExecStart=/usr/bin/onemindd relay link apply-nm", "Before=NetworkManager.service",
                     "ConditionPathExists=/data/onemind/relay/link.json", "RequiresMountsFor=/data",
                     "WantedBy=NetworkManager.service", "Type=oneshot", "UMask=0077", "PrivateNetwork=yes",
                     "ReadWritePaths=/data/onemind/relay", "RuntimeDirectory=NetworkManager/system-connections",
                     "RuntimeDirectoryMode=0700", "RuntimeDirectoryPreserve=yes"):
            self.assertIn(line + "\n", u)

    def test_go_default_is_networkmanagers_runtime_folder(self):
        self.assertIn('DefaultNMDir = "/run/NetworkManager/system-connections"', rd("internal/relay/nm.go"))

    def test_enabled_on_networkmanager_boards_only(self):
        c = rd("os/rootfs/Containerfile")
        m = re.search(r'if \[ "\$\(cat /usr/lib/onemind/network-stack\)" = networkmanager \]; then systemctl enable onemind-relay-link-nm\.service >/dev/null; fi;', c)
        self.assertIsNotNone(m, "onemind-relay-link-nm.service must be enabled on NetworkManager boards, and only there")
        self.assertEqual(c.count("onemind-relay-link-nm.service"), 1)

    def test_check_timer_on_every_board_and_never_fast(self):
        c = rd("os/rootfs/Containerfile")
        self.assertIn("    systemctl enable onemind-relay-link-check.timer >/dev/null; \\\n", c)
        t = directives(rd(UNITS, "onemind-relay-link-check.timer"))
        self.assertEqual(t.get("OnUnitActiveSec"), "1min")    # the floor; the check backs off up to 30 min itself
        self.assertEqual(t.get("OnBootSec"), "2min")
        self.assertNotIn("ConditionPathExists", t)           # a link set after boot is still watched
        s = rd(UNITS, "onemind-relay-link-check.service")
        d = directives(s)
        self.assertEqual(d.get("ExecStart"), "/usr/bin/onemindd relay link check")
        self.assertEqual(d.get("Type"), "oneshot")            # no Restart=: a failure waits for the next tick
        self.assertNotIn("Restart", d)
        self.assertEqual(d.get("RuntimeDirectory"), "onemind-relay")  # the backoff file (DefaultCheckState)
        self.assertEqual(d.get("RuntimeDirectoryPreserve"), "yes")
        self.assertIn('DefaultCheckState = "/run/onemind-relay/check.json"', rd("internal/relay/check.go"))
        self.assertEqual(d.get("CapabilityBoundingSet"), "CAP_NET_ADMIN")
        self.assertEqual(d.get("ReadOnlyPaths"), "/data/onemind/relay")


if __name__ == "__main__":
    unittest.main()
