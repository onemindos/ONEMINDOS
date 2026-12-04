# SPDX-License-Identifier: Apache-2.0
"""dpkg-db-backup must not run on the image.

Debian's dpkg-db-backup.service copies /var/lib/dpkg into /var/backups every night. Our root is read-only and the
dpkg database is part of the image (an update swaps the whole image and RAUC keeps the previous slot), so there is
nothing to back up and no writable /var/backups: the unit failed at midnight in the T5 battery serial logs. The
image masks the timer and the service. This pins that, in the same place the other Debian units are masked.
"""
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
with open(os.path.join(ROOT, "os", "rootfs", "Containerfile")) as f:
    CONTAINERFILE = f.read()


class DpkgDbBackup(unittest.TestCase):
    def masked_units(self):
        names = set()
        for m in re.finditer(r"systemctl mask ([^;>]*)", CONTAINERFILE):
            names.update(m.group(1).replace("\\\n", " ").split())
        return names

    def test_timer_and_service_are_masked(self):
        masked = self.masked_units()
        self.assertIn("dpkg-db-backup.timer", masked)
        self.assertIn("dpkg-db-backup.service", masked)

    def test_the_mask_runs_in_the_image_build_and_explains_why(self):
        i = CONTAINERFILE.index("systemctl mask dpkg-db-backup.timer")
        self.assertIn("read-only", CONTAINERFILE[i - 600:i])

    def test_nothing_in_the_image_layers_re_enables_it(self):
        layers = os.path.join(ROOT, "os", "rootfs", "layers")
        for dirpath, _, files in os.walk(layers):
            for name in files:
                self.assertNotIn("dpkg-db-backup", name, os.path.join(dirpath, name))


if __name__ == "__main__":
    unittest.main()
