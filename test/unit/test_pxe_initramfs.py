# SPDX-License-Identifier: Apache-2.0
import gzip
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


@unittest.skipUnless(shutil.which("cpio") and shutil.which("sha256sum"), "needs cpio and sha256sum")
class PxeInitramfsTest(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.work = Path(work.name)
        self.base = self.work / "base.initrd"
        self.base.write_bytes(b"unchanged base initramfs fixture")
        self.manifest = self.work / "base-files"
        self.manifest.write_text(
            "".join(f"usr/lib/modules/kernel/{name}.ko.xz\n"
                    for name in ("realtek", "r8169", "libphy", "e1000e", "igc"))
            + "usr/lib/firmware/rtl_nic/rtl8168h-2.fw\n"
        )
        lsinitramfs = self.work / "lsinitramfs"
        lsinitramfs.write_text('#!/bin/sh\ncat "${1%/*}/base-files"\n')
        lsinitramfs.chmod(0o755)
        self.busybox = self.work / "busybox-static"
        self.busybox.write_text(
            '#!/bin/sh\n'
            'case "$1" in\n'
            '    wget) [ "${FAIL_STAGE:-}" != http ] ;;\n'
            '    sha256sum) printf "%s  installer.iso\\n" "$ISO_DIGEST" ;;\n'
            '    losetup) [ "$2 $3" = "-r /dev/loop0" ] ;;\n'
            '    grep) shift; grep "$@" ;;\n'
            '    tr) shift; tr "$@" ;;\n'
            '    ip) [ "$2 $3 $4 $6" = "link set dev up" ] ;;\n'
            '    *) exit 1 ;;\n'
            'esac\n'
        )
        self.iso = self.work / "installer.iso"
        self.iso.write_bytes(b"installer ISO fixture")
        self.output = self.work / "pxe.initrd"
        self.digest = hashlib.sha256(self.iso.read_bytes()).hexdigest()

    def build(self, digest, *extra):
        script = Path(__file__).resolve().parents[2] / "lab-kits/LT-X86-05540/build-pxe-initramfs.sh"
        return subprocess.run(
            ["bash", script, self.base, self.busybox, self.iso, digest,
             "http://pxe.example/installer.iso", self.output, *extra],
            capture_output=True,
            env={**os.environ, "PATH": f"{self.work}{os.pathsep}{os.environ['PATH']}"},
        )

    def extract_overlay(self, *extra):
        result = self.build(self.digest, *extra)
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        base = self.base.read_bytes()
        assembled = self.output.read_bytes()
        self.assertTrue(assembled.startswith(base))
        overlay = self.work / "overlay"
        overlay.mkdir()
        subprocess.run(["cpio", "-id"], cwd=overlay, input=gzip.decompress(assembled[len(base):]),
                       capture_output=True, check=True)
        return overlay

    def test_overlay_registers_fetch_and_keeps_the_base(self):
        overlay = self.extract_overlay()
        local_top = overlay / "scripts/local-top"
        self.assertEqual((local_top / "ORDER").read_text(), '/scripts/local-top/onemind-lab-netboot "$@"\n')
        self.assertEqual((overlay / "scripts/local-bottom/ORDER").read_text(),
                         "/scripts/local-top/onemind-lab-netboot mounted\n")
        hook = local_top / "onemind-lab-netboot"
        subprocess.run(["sh", "-n", hook], check=True)
        self.assertIn(f"iso_sha256='{self.digest}'", hook.read_text())
        self.assertIn('"$bb" losetup -r /dev/loop0', hook.read_text())
        canonical_busybox = overlay / "usr/lib/onemind-netboot/busybox"
        self.assertEqual(canonical_busybox.read_bytes(), self.busybox.read_bytes())
        self.assertTrue(canonical_busybox.stat().st_mode & 0o111)

    def run_dispatchers(self, fail_stage="", digest=None, *, nics=None, cmdline="", expected="eth0"):
        overlay = self.extract_overlay()
        hook = overlay / "scripts/local-top/onemind-lab-netboot"
        if nics is None:
            nics = [("eth0", "e1000e", "02:00:00:00:00:01", "1")]
        for name, driver, mac, carrier in nics:
            nic = self.work / "sys/class/net" / name
            (nic / "device").mkdir(parents=True)
            (nic / "device/driver").symlink_to(f"/drivers/{driver}")
            (nic / "address").write_text(f"{mac}\n")
            (nic / "carrier").write_text(f"{carrier}\n")
        (self.work / "cmdline").write_text(cmdline + "\n")
        (self.work / "run").mkdir()
        (self.work / "functions").write_text(
            'modprobe() { printf "%s\\n" "$1" >> "$FIXTURE/modules"; }\n'
            'udevadm() { :; }\n'
            'sleep() { :; }\n'
            'mount() { :; }\n'
            'configure_networking() {\n'
            '    [ "$IP" = ":::::$EXPECTED_IFACE:dhcp" ] || return 1\n'
            '    printf "%s\\n" "lease acquired" > "$FIXTURE/run/net-$EXPECTED_IFACE.conf"\n'
            '}\n'
            'panic() { printf "recovery shell: %s\\n" "$*"; }\n'
        )
        mounts = "" if fail_stage == "mount" else "/dev/loop0 /root iso9660 ro,relatime 0 0\n"
        (self.work / "mounts").write_text(mounts)
        script = hook.read_text()
        for original, replacement in {
            "/scripts/functions": f"{self.work}/functions",
            "/usr/lib/onemind-netboot/busybox": f"{overlay}/usr/lib/onemind-netboot/busybox",
            "/sys/class/net": f"{self.work}/sys/class/net",
            "/run/": f"{self.work}/run/",
            "/proc/mounts": f"{self.work}/mounts",
            "/proc/cmdline": f"{self.work}/cmdline",
            "> /dev/kmsg": f">> {self.work}/kmsg",
        }.items():
            script = script.replace(original, replacement)
        hook.write_text(script)
        for order in overlay.glob("scripts/*/ORDER"):
            order.write_text(order.read_text().replace("/scripts/local-top/onemind-lab-netboot", str(hook)))
        result = subprocess.run(
            ["sh", "-c", 'set -e; dispatch() { order=$1; shift; . "$order"; }; dispatch "$1"; dispatch "$2"',
             "dispatcher",
             overlay / "scripts/local-top/ORDER", overlay / "scripts/local-bottom/ORDER"],
            env={**os.environ, "FIXTURE": str(self.work), "FAIL_STAGE": fail_stage,
                 "ISO_DIGEST": digest or self.digest, "rootmnt": "/root", "EXPECTED_IFACE": expected},
            capture_output=True, text=True,
        )
        return result, (self.work / "kmsg").read_text().splitlines()

    def test_dispatchers_report_milestones_in_boot_order(self):
        result, log = self.run_dispatchers()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(log, [f"<5>ONEMIND-NETBOOT: {step}" for step in (
            "NIC driver bound: e1000e",
            "interface selected: eth0",
            "requesting DHCP lease",
            "DHCP lease acquired on eth0",
            "HTTP fetch started",
            "HTTP fetch finished",
            "checking ISO SHA-256",
            "ISO SHA-256 verified",
            "mounting installer root",
            "root mounted: ISO9660 on /dev/loop0",
            "handing off to installer",
        )])

    def test_http_failure_reports_step_and_calls_recovery_shell(self):
        result, log = self.run_dispatchers(fail_stage="http")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("recovery shell: ONEMIND-NETBOOT: FAILED HTTP fetch", result.stdout)
        self.assertEqual(log[-1], "<5>ONEMIND-NETBOOT: FAILED HTTP fetch")

    def test_corrupt_download_stops_before_root_mount(self):
        result, log = self.run_dispatchers(digest="0" * 64)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("recovery shell:", result.stdout)
        self.assertEqual(log[-1], "<5>ONEMIND-NETBOOT: FAILED ISO SHA-256: checksum mismatch")

    def test_mount_failure_stops_before_hand_off(self):
        result, log = self.run_dispatchers(fail_stage="mount")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("recovery shell:", result.stdout)
        self.assertEqual(log[-1], "<5>ONEMIND-NETBOOT: FAILED root mount: expected read-only ISO9660 on /dev/loop0")

    def test_wrong_payload_digest_leaves_no_output(self):
        result = self.build("0" * 64)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"Installer ISO checksum mismatch", result.stderr)
        self.assertFalse(self.output.exists())

    def test_bootif_takes_priority_over_other_mac_and_carrier(self):
        result, log = self.run_dispatchers(
            nics=[("enp1s0", "igc", "02:00:00:00:00:01", "1"),
                  ("enp2s0", "r8169", "02:00:00:00:00:ab", "0")],
            cmdline="pxe_mac=02:00:00:00:00:01 BOOTIF=01-02-00-00-00-00-AB",
            expected="enp2s0",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("<5>ONEMIND-NETBOOT: NIC driver bound: r8169", log)
        self.assertIn("<5>ONEMIND-NETBOOT: DHCP lease acquired on enp2s0", log)
        self.assertEqual((self.work / "modules").read_text().splitlines()[:2], ["realtek", "r8169"])
        self.assertEqual(
            (self.work / "overlay/etc/modprobe.d/onemind-netboot.conf").read_text(),
            "softdep r8169 pre: realtek\n",
        )

    def test_pxe_mac_selects_the_matching_nic(self):
        result, log = self.run_dispatchers(
            nics=[("eth0", "e1000e", "02:00:00:00:00:01", "1"),
                  ("enp2s0", "igc", "02:00:00:00:00:02", "0")],
            cmdline="pxe_mac=02:00:00:00:00:02",
            expected="enp2s0",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("<5>ONEMIND-NETBOOT: NIC driver bound: igc", log)

    def test_carrier_fallback_skips_unsupported_and_disconnected_nics(self):
        result, log = self.run_dispatchers(
            nics=[("enp1s0", "virtio_net", "02:00:00:00:00:01", "1"),
                  ("enp2s0", "e1000e", "02:00:00:00:00:02", "0"),
                  ("enp3s0", "igc", "02:00:00:00:00:03", "1"),
                  ("enp4s0", "r8169", "02:00:00:00:00:04", "1")],
            expected="enp3s0",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("<5>ONEMIND-NETBOOT: interface selected: enp3s0", log)

    def test_unsupported_boot_mac_stops_before_dhcp(self):
        result, log = self.run_dispatchers(
            nics=[("enp1s0", "virtio_net", "02:00:00:00:00:01", "1"),
                  ("enp2s0", "e1000e", "02:00:00:00:00:02", "1")],
            cmdline="BOOTIF=01-02-00-00-00-00-01",
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("recovery shell: ONEMIND-NETBOOT: FAILED NIC driver bind", result.stdout)
        self.assertFalse(any("DHCP" in step for step in log))

    def test_legacy_base_gets_firmware_from_debian_package_directory(self):
        self.manifest.write_text(self.manifest.read_text().split("usr/lib/firmware/")[0])
        result = self.build(self.digest)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"missing rtl_nic firmware", result.stderr)
        firmware = self.work / "rtl_nic"
        firmware.mkdir()
        (firmware / "rtl8168h-2.fw").write_bytes(b"firmware fixture")
        overlay = self.extract_overlay(firmware)
        self.assertEqual(
            (overlay / "usr/lib/firmware/rtl_nic/rtl8168h-2.fw").read_bytes(), b"firmware fixture",
        )

    def test_base_missing_phy_module_is_rejected(self):
        self.manifest.write_text(self.manifest.read_text().replace("usr/lib/modules/kernel/realtek.ko.xz\n", ""))
        result = self.build(self.digest)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"missing realtek.ko", result.stderr)


if __name__ == "__main__":
    unittest.main()
