# SPDX-License-Identifier: Apache-2.0
"""#1719: every box gets its own name at first boot (onemind-<6 chars>), before avahi starts, and the QEMU check
F40 (CRITERIA-FIRSTBOOT.md section 37) judges it on a booted image. The name itself is derived and saved by
`onemindd host apply-hostname --seed` (internal/host/boxname.go, tested in boxname_test.go)."""
import hashlib, importlib.util, os, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DROPIN = os.path.join(ROOT, "os", "rootfs", "layers", "onemind", "usr", "lib", "systemd", "system",
                      "onemind-data-layout.service.d", "30-onemind-hostname.conf")


def rd(*p):
    with open(os.path.join(*p)) as f:
        return f.read()


def load_firstboot():
    spec = importlib.util.spec_from_file_location("firstboot_f40", os.path.join(ROOT, "test", "qemu", "firstboot.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


NAME = "onemind-3vx8hd"
GOOD = "\n".join([f"HOST={NAME}", f"SAVED={NAME}", f"BOX={NAME}", f"HUB=https://{NAME}.local", "LAN=10.0.2.15",
                  f"SAN=DNS:onemind.local,DNS:{NAME}.local,DNS:hub.onemind.internal,DNS:*.onemind.local,IP Address:10.0.2.15"])


class BootSeedsTheName(unittest.TestCase):
    def test_data_layout_seeds_before_it_applies(self):
        lines = [l.strip() for l in rd(DROPIN).splitlines() if l.strip() and not l.startswith("#")]
        self.assertIn("ExecStartPost=-/usr/bin/onemindd host apply-hostname --seed", lines)


class F40(unittest.TestCase):
    def setUp(self):
        self.fb = load_firstboot()

    def test_preregistered_and_wired(self):
        crit = rd(ROOT, "test", "qemu", "CRITERIA-FIRSTBOOT.md")
        self.assertIn("| F40 |", crit)
        self.assertIn(hashlib.sha256(crit.encode()).hexdigest() + "  CRITERIA-FIRSTBOOT.md",
                      rd(ROOT, "test", "qemu", "PREREGISTRATION.sha256"))
        self.assertIn("f40(vm)", rd(ROOT, "test", "qemu", "firstboot.py"))

    def test_own_name_everywhere_passes(self):
        c = self.fb.f40_judge(GOOD)
        self.assertTrue(all(c.values()), c)

    def test_no_private_lan_address_is_not_applicable(self):
        for lan in ("LAN=", "LAN=192.0.2.10"):
            c = self.fb.f40_judge(GOOD.replace("LAN=10.0.2.15", lan).replace(",IP Address:10.0.2.15", ""))
            self.assertTrue(all(c.values()), (lan, c))

    def test_each_missing_fact_fails(self):
        for bad in (GOOD.replace(f"HOST={NAME}", "HOST=onemind"),                      # the image's shared name
                    GOOD.replace(f"HOST={NAME}", "HOST=onemind-2"),                    # avahi's clash rename
                    GOOD.replace(f"HOST={NAME}", "HOST=onemind-3vx8hi"),               # not Crockford base32
                    GOOD.replace(f"SAVED={NAME}", "SAVED="),
                    GOOD.replace(f"BOX={NAME}", "BOX=onemind"),
                    GOOD.replace(f"HUB=https://{NAME}.local", "HUB=https://onemind.local"),
                    GOOD.replace(f"DNS:{NAME}.local,", ""),
                    GOOD.replace(",IP Address:10.0.2.15", ""),
                    GOOD.replace("SAN=", "SAN=\nNOSAN=")):
            self.assertFalse(all(self.fb.f40_judge(bad).values()), bad)


if __name__ == "__main__":
    unittest.main()


class DiscoveryListsEachBox(unittest.TestCase):
    """#1719 follow-up: the desktop app browses `_onemind._tcp` (desktop/src-tauri/src/discovery.rs SERVICE) and
    otherwise only tries the shared onemind.local, which on a LAN with two boxes reaches whichever claimed it first.
    The box announces that service on its HTTPS port, so avahi lists every box under its own <name>.local."""

    def test_the_box_announces_the_service_the_desktop_browses(self):
        import xml.etree.ElementTree as ET
        svc = ET.parse(os.path.join(ROOT, "os", "rootfs", "layers", "onemind", "etc", "avahi", "services",
                                    "onemind.service")).getroot()
        disc = rd(ROOT, "desktop", "src-tauri", "src", "discovery.rs")
        browsed = disc.split('pub const SERVICE: &str = "', 1)[1].split('"', 1)[0]      # "_onemind._tcp.local."
        found = [s for s in svc.iter("service") if s.findtext("type") + ".local." == browsed]
        self.assertEqual(len(found), 1, "the box must announce %s" % browsed)
        self.assertEqual(found[0].findtext("port"), "443")                             # the gateway's HTTPS port
        self.assertIn("tls=1", [t.text for t in found[0].iter("txt-record")])
