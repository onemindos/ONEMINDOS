# SPDX-License-Identifier: Apache-2.0
"""#1659 (QEMU dataenc E8): power-profiles-daemon, which the host operating modes drive (internal/host/mode.go,
powerprofilesctl), has StateDirectory=power-profiles-daemon in its unit. systemd cannot create /var/lib/... on the
read-only root, so the daemon failed to start and stayed a failed unit. The state directory is bound from /data like
every other daemon state (docs/leap/BUILDER-BRIEFING.md item 3). Static checks, stdlib only."""
import os, re, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BASE = "os/rootfs/layers/base"
SRC, DST = "var-lib-power-profiles-daemon", "/var/lib/power-profiles-daemon"


def rd(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return f.read()


class PowerProfilesState(unittest.TestCase):
    def test_the_daemon_is_in_the_image_and_used(self):
        self.assertIn("power-profiles-daemon", re.sub(r"#.*", "", rd("os/rootfs/packages/debian-common.txt")).split())
        self.assertIn("/usr/bin/powerprofilesctl", rd("internal/host/mode.go"))
        self.assertNotRegex(rd("os/rootfs/Containerfile"), r"systemctl mask [^\n]*power-profiles")

    def test_state_directory_is_bound_from_data_on_every_board_with_a_fstab(self):
        for f in (BASE + "/etc/fstab", "os/boards/rpi5/rootfs/etc/fstab"):
            self.assertRegex(rd(f), r"(?m)^/data/state/%s\s+%s\s+none bind,nofail,x-systemd\.requires=onemind-data-layout\.service 0 0$"
                             % (SRC, re.escape(DST)), f)

    def test_layout_makes_the_source_and_the_image_has_the_mount_point(self):
        self.assertRegex(rd(BASE + "/usr/lib/systemd/system/onemind-data-layout.service"),
                         r"for d in [^;]*\b%s\b[^;]*; do mkdir -p" % SRC)
        self.assertRegex(rd("os/rootfs/Containerfile"), r"mkdir -p /data /boot/efi [^;]*%s[;\s]" % re.escape(DST))


if __name__ == "__main__":
    unittest.main()
