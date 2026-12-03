# SPDX-License-Identifier: Apache-2.0
"""Gate review #1458: the Radicale user (onemind-pim-dav) is declared in sysusers.d, not with a fixed id."""

import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CONTAINERFILE = os.path.join(ROOT, "os", "rootfs", "Containerfile")
CONF = os.path.join(ROOT, "os", "rootfs", "layers", "onemind", "usr", "lib", "sysusers.d", "onemind-pim-dav.conf")
UNIT = os.path.join(ROOT, "os", "rootfs", "layers", "onemind", "usr", "lib", "systemd", "system", "onemind-pim-dav.service")


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


class PimDavUser(unittest.TestCase):
    def test_sysusers_declares_the_user_with_an_allocated_id(self):
        lines = [l.split() for l in read(CONF).splitlines() if l.strip() and not l.startswith("#")]
        self.assertEqual(len(lines), 1)
        kind, name, uid = lines[0][:3]
        self.assertEqual((kind, name, uid), ("u", "onemind-pim-dav", "-"))  # "-": systemd-sysusers picks a free id
        self.assertTrue(lines[0][-1].endswith("nologin"))

    def test_the_image_applies_it_at_build_time_without_a_fixed_id(self):
        # The root is read-only at boot (F15, test_owner_shell.KioskUserExistsInTheImage): the account must be in
        # the image, so systemd-sysusers runs in the Containerfile, on the Debian leg where Radicale is installed.
        c = read(CONTAINERFILE)
        self.assertNotRegex(c, r"--(uid|gid) 966\b")
        self.assertNotRegex(c, r"(useradd|groupadd)[^;]*onemind-pim-dav")
        debian = re.search(r'if \[ "\$\{LEG\}" = debian \]; then \\\n(.*?)\n    else rm -f /usr/lib/sysusers.d/onemind-pim-dav.conf; fi;',
                           c, re.S)
        self.assertIsNotNone(debian, "the Debian branch applies the file; other legs drop it")
        self.assertIn("systemd-sysusers /usr/lib/sysusers.d/onemind-pim-dav.conf;", debian.group(1))
        self.assertIn("getent passwd onemind-pim-dav", debian.group(1))

    def test_the_service_runs_as_that_user(self):
        unit = read(UNIT)
        self.assertIn("User=onemind-pim-dav", unit)
        self.assertIn("Group=onemind-pim-dav", unit)


if __name__ == "__main__":
    unittest.main()
