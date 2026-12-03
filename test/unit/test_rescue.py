# SPDX-License-Identifier: Apache-2.0
"""Lane S part S-R: the rescue system in the recovery partition (os/assemble/rescue.py, os/recovery/rescue/,
os/rauc/onemind-efi-entries, test/qemu/rescue.py). What only a boot proves is in test/qemu/CRITERIA-RESCUE.md."""
import hashlib, importlib.util, os, re, shutil, subprocess, sys, tempfile, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "os", "assemble"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import assemble  # noqa: E402
import rescue  # noqa: E402
import uki  # noqa: E402
import test_uki  # noqa: E402  (its fake efibootmgr; only the module is imported, so its tests do not run twice)

SRC = os.path.join(ROOT, "os", "recovery", "rescue")


def rd(*p):
    with open(os.path.join(ROOT, *p)) as f:
        return f.read()


def src(name):
    with open(os.path.join(SRC, name)) as f:
        return f.read()


def harness():
    spec = importlib.util.spec_from_file_location("rescue_harness", os.path.join(ROOT, "test", "qemu", "rescue.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Criteria(unittest.TestCase):
    def test_criteria_are_preregistered_and_unchanged(self):
        digest = hashlib.sha256(rd("test", "qemu", "CRITERIA-RESCUE.md").encode()).hexdigest()
        self.assertIn(f"{digest}  CRITERIA-RESCUE.md", rd("test", "qemu", "PREREGISTRATION.sha256"))


class Build(unittest.TestCase):
    def test_command_line_is_signed_hardened_and_names_no_slot(self):
        c = rescue.cmdline("console=tty0 console=ttyS0,115200")
        self.assertIn(uki.CMDLINE_HARDENING, c)
        self.assertIn("onemind.rescue=1", c)
        for w in ("root=", "rauc.slot=", "init=", "rw"):
            self.assertNotIn(w, c.split()[2:] if w == "rw" else c)

    def test_no_tpm_library_and_no_tpm_unlock_in_the_initrd(self):
        progs = set(rescue.PROGRAMS) | set(rescue.LINKS)
        for bad in ("systemd-cryptsetup", "systemd-cryptenroll", "tpm2_unseal", "clevis"):
            self.assertNotIn(bad, progs)

    def test_every_program_the_scripts_call_is_carried(self):
        progs = set(rescue.PROGRAMS) | set(rescue.LINKS)
        for p in ("blkid", "cryptsetup", "efibootmgr", "rauc", "dbus-daemon", "e2fsck", "fsck.fat", "btrfs",
                  "smartctl", "setsid", "stty", "od", "dd", "sha256sum", "awk", "modprobe", "lsblk", "mount",
                  "umount", "mountpoint", "sed", "grep", "tr", "cut", "readlink", "basename", "uname", "sleep"):
            self.assertIn(p, progs)
        self.assertIn("tpm_tis", rescue.MODULES)
        self.assertIn("dm_verity", rescue.MODULES)    # RAUC's verity bundles

    def test_parse_ldd_and_show_depends(self):
        out = ("\tlinux-vdso.so.1 (0x00007ffd)\n\tlibc.so.6 => /lib/x86_64-linux-gnu/libc.so.6 (0x7f)\n"
               "\t/lib64/ld-linux-x86-64.so.2 (0x7f)\n")
        self.assertEqual(rescue.parse_ldd(out), ["/lib/x86_64-linux-gnu/libc.so.6", "/lib64/ld-linux-x86-64.so.2"])
        with self.assertRaises(SystemExit):
            rescue.parse_ldd("\tlibfoo.so.1 => not found\n")
        dep = "builtin crc32c\ninsmod /lib/modules/6.12/kernel/a/libahci.ko.xz \ninsmod /lib/modules/6.12/kernel/a/ahci.ko.xz \n"
        self.assertEqual(rescue.parse_show_depends(dep), ["/lib/modules/6.12/kernel/a/libahci.ko.xz",
                                                          "/lib/modules/6.12/kernel/a/ahci.ko.xz"])

    def test_rauc_keeps_its_state_in_ram_with_the_images_own_config(self):
        conf = assemble.render_rauc_conf(assemble.load_board("x86_64-efi"), "efi")
        r = rescue.rescue_rauc_conf(conf)
        self.assertIn("data-directory=/run/onemind-rescue/rauc", r)
        self.assertNotIn("data-directory=/data", r)
        self.assertEqual(r.replace("/run/onemind-rescue/rauc", "/data/rauc"), conf)   # nothing else changes
        with self.assertRaises(SystemExit):
            rescue.rescue_rauc_conf("[system]\ncompatible=x\n")

    def test_initrd_names_are_sorted_and_links_are_not_followed(self):
        d = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, d)
        rescue.skeleton(d)
        open(os.path.join(d, "usr", "bin", "b"), "w").close()
        open(os.path.join(d, "init"), "w").close()
        names = rescue.cpio_names(d)
        self.assertEqual(names, sorted(names, key=os.fsencode))
        self.assertIn("./bin", names)
        self.assertNotIn("./bin/b", names)       # bin -> usr/bin is a link, packed as a link
        self.assertIn("./usr/bin/b", names)

    def test_disk_builds_the_rescue_uki_only_for_boards_with_the_partition(self):
        board = assemble.load_board("x86_64-efi")
        with mock.patch.object(rescue, "build", return_value={rescue.UKI_PATH: "/x"}) as b:
            self.assertEqual(assemble.rescue_partition_files(board, "/t", "/s", "k", "c"), {rescue.UKI_PATH: "/x"})
            self.assertEqual(b.call_args.args[:5], (board, "/t", "/s", "k", "c"))
            no = dict(board, layout_data=dict(board["layout_data"], partitions=[
                p for p in board["layout_data"]["partitions"] if p["label"] != rescue.PART]))
            self.assertEqual(assemble.rescue_partition_files(no, "/t", "/s", "k", "c"), {})
        self.assertEqual(rescue.UKI_PATH, "EFI/Linux/onemind-rescue.efi")
        self.assertIn("rescue.PART and secure", rd("os", "assemble", "assemble.py"))   # GRUB disks keep it empty


class Tpm(unittest.TestCase):
    """os/recovery/rescue/rescue-tpm: the TPM2_PCR_Extend bytes, against TPM 2.0 Part 3 §22.2."""

    def sh(self, script, **env):
        if not shutil.which("bash"):
            self.skipTest("needs bash")
        return subprocess.run(["bash", "-c", f'. "{os.path.join(SRC, "rescue-tpm")}"; {script}'],
                              env=dict(os.environ, **env), capture_output=True, text=True)

    def want(self, digest):
        import struct
        body = struct.pack(">II", 0x182, 7) + struct.pack(">I", 9) + struct.pack(">IHBH", 0x40000009, 0, 0, 0)
        body += struct.pack(">IH", 1, 0x000B) + bytes.fromhex(digest)
        return struct.pack(">HI", 0x8002, 6 + len(body)) + body

    def test_command_bytes(self):
        dg = hashlib.sha256(b"onemind-rescue").hexdigest()
        r = self.sh(f"pcr7_extend_hex {dg}")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(bytes.fromhex(r.stdout.strip()), self.want(dg))
        self.assertEqual(len(self.want(dg)), 65)
        for bad in ("", "00", "Z" * 64, dg.upper()):
            self.assertNotEqual(self.sh(f"pcr7_extend_hex '{bad}'").returncode, 0, bad)

    def fake_tpm(self, rc):
        d = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, d)
        dev = os.path.join(d, "tpm0")
        # A regular file stands in for /dev/tpm0: the command overwrites the first 65 bytes, the response follows.
        rsp = bytes.fromhex("8002" "00000013") + rc.to_bytes(4, "big") + bytes.fromhex("00000000" "0000" "01" "0000")
        with open(dev, "wb") as f:
            f.write(b"\0" * 65 + rsp)
        return dev

    def test_extend_writes_the_command_and_checks_the_answer(self):
        dg = hashlib.sha256(b"onemind-rescue").hexdigest()
        dev = self.fake_tpm(0)
        r = self.sh(f"pcr7_extend {dg}", TPM_DEV=dev)
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(dev, "rb") as f:
            self.assertEqual(f.read()[:65], self.want(dg))
        self.assertNotEqual(self.sh(f"pcr7_extend {dg}", TPM_DEV=self.fake_tpm(0x101)).returncode, 0)
        self.assertNotEqual(self.sh(f"pcr7_extend {dg}", TPM_DEV="/nonexistent/tpm0").returncode, 0)

    def test_pcr_read_is_lowercase_hex(self):
        d = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, d)
        p = os.path.join(d, "7")
        test_uki.wr(p, "AB" * 32 + "\n")
        self.assertEqual(self.sh("pcr7_read", PCR7=p).stdout, "ab" * 32)


class Scripts(unittest.TestCase):
    def test_shell_syntax(self):
        if not shutil.which("bash"):
            self.skipTest("needs bash")
        for f in ("init", "onemind-rescue", "rescue-tpm"):
            r = subprocess.run(["bash", "-n", os.path.join(SRC, f)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, f + r.stderr)

    def fn(self, text, name):
        m = re.search(rf"^{name}\(\) \{{\n(.*?)^\}}", text, re.M | re.S)
        self.assertTrue(m, name)
        return m.group(1)

    def test_data_changes_only_after_the_owners_confirmation(self):
        t = src("onemind-rescue")
        for name in ("status", "check", "slot_line", "data_line", "fw_line"):
            body = self.fn(t, name)
            for w in ("cryptsetup open", "data_rw", "rauc install", "remount", "-o rw", "e2fsck -p", "e2fsck -y"):
                self.assertNotIn(w, body, f"{name}: {w}")
        self.assertRegex(self.fn(t, "check"), r"e2fsck -n")
        opened = self.fn(t, "open_data")
        self.assertRegex(opened, r"-o ro,nologreplay")
        self.assertRegex(opened, r"-o ro,noload")
        r = self.fn(t, "reinstall")
        order = [r.index(w) for w in ('"reinstall $slot" ]', "data_rw", "start_rauc", "rauc install")]
        self.assertEqual(order, sorted(order))
        self.assertIn("stty -echo", opened)                   # the recovery key is never echoed
        self.assertIn("--keyring=/etc/rauc/keyring.pem", r)   # bundles verified by the image's own CA

    def test_efivarfs_is_mounted_after_its_module_is_loaded(self):
        # efivarfs ships as a module (rescue.MODULES); the first CI boot mounted it before the module loop, the mount
        # failed silently, and RS4 (RESCUE-FW secure_boot=1) and RS5 (RAUC's efibootmgr, exit 2) saw no EFI variables.
        self.assertIn("efivarfs", rescue.MODULES)
        t = src("init")
        self.assertEqual(t.count("mount -t efivarfs"), 1)
        self.assertLess(t.index('modprobe -q "$m"'), t.index("mount -t efivarfs"))
        self.assertLess(t.index("mount -t efivarfs"), t.index('say "ready"'))
        self.assertNotIn("efivarfs efivarfs /sys/firmware/efi/efivars 2>/dev/null", t)

    def test_init_seals_before_ready_and_console_needs_the_seal(self):
        t = src("init")
        self.assertLess(t.index("pcr7_extend"), t.index('say "ready"'))
        self.assertLess(t.index('say "ready"'), t.index("respawn \"$t\""))
        self.assertIn("tpm seal FAILED", t)
        self.assertIn('!= 1 ]', self.fn(src("onemind-rescue"), "console"))


class RescueEntry(unittest.TestCase):
    """os/rauc/onemind-efi-entries adds the Rescue entry after the first slot entry (test_uki's fake efibootmgr)."""
    setUp = test_uki.FirmwareEntries.setUp
    state, calls, entries, num = (test_uki.FirmwareEntries.state, test_uki.FirmwareEntries.calls,
                                  test_uki.FirmwareEntries.entries, test_uki.FirmwareEntries.num)

    def recovery(self, label):
        real = os.path.join(self.d, "devices", "vda", "vda6"); os.makedirs(real)
        test_uki.wr(os.path.join(real, "partition"), "6\n")
        os.symlink(real, os.path.join(self.d, "sys", "vda6"))
        test_uki.wr(os.path.join(self.d, "dev", "vda6"), "")
        os.symlink(os.path.join(self.d, "dev", "vda6"), os.path.join(self.d, "by-partlabel", "onemind-recovery"))
        b = os.path.join(self.d, "bin", "blkid")
        test_uki.wr(b, f"#!/bin/sh\necho '{label}'\n"); os.chmod(b, 0o755)

    def test_fresh_box_gets_rescue_right_after_a(self):
        self.recovery("RESCUE")
        r = self.entries()
        self.assertEqual(r.returncode, 0, r.stderr)
        c = [x for x in self.calls() if "--label" in x and "Rescue" in x]
        self.assertEqual(len(c), 1)
        opt = dict(zip(c[0][1::2], c[0][2::2]))
        self.assertEqual(opt, {"--disk": "/dev/vda", "--part": "6", "--label": "Rescue",
                               "--loader": "\\EFI\\Linux\\onemind-rescue.efi"})
        self.assertEqual(self.state()["order"], [self.num("A"), self.num("Rescue"), "0001", "0000"])
        n = len(self.calls())
        self.assertEqual(self.entries().returncode, 0)
        self.assertFalse([x for x in self.calls()[n:] if x])      # a second boot writes nothing

    def test_empty_recovery_partition_gets_no_entry(self):
        self.recovery("")
        self.assertEqual(self.entries().returncode, 0)
        self.assertNotIn("Rescue", [l for l, _ in self.state()["entries"].values()])

    def test_updated_box_puts_rescue_after_the_committed_slot(self):
        self.entries()                                           # no rescue partition yet: A and B only
        s = self.state(); a, b = self.num("A"), self.num("B"); s["order"] = [b, a, "0001"]; self.state(s)
        self.recovery("RESCUE")
        self.assertEqual(self.entries().returncode, 0)
        self.assertEqual(self.state()["order"], [b, self.num("Rescue"), a, "0001"])


class Harness(unittest.TestCase):
    """test/qemu/rescue.py's verdicts on made-up console text (the harness itself only runs under KVM in CI)."""

    @classmethod
    def setUpClass(cls):
        cls.h = harness()

    EFI = ("BootCurrent: 0003\nBootOrder: 0003,0005,0001\nBoot0001* UEFI Misc Device\tPciRoot(0x0)\n"
           "Boot0003* A\tHD(2,GPT,x)/File(\\EFI\\Linux\\onemind-A.efi)\n"
           "Boot0004* B\tHD(3,GPT,x)/File(\\EFI\\Linux\\onemind-B.efi)\n"
           "Boot0005* Rescue\tHD(6,GPT,x)/File(\\EFI\\Linux\\onemind-rescue.efi)\n")

    def test_rs1(self):
        st = self.h.parse_entries(self.EFI)
        self.assertTrue(self.h.rs1_verdict(st))
        self.assertFalse(self.h.rs1_verdict(self.h.parse_entries(self.EFI.replace("0003,0005,0001", "0003,0001,0005"))))
        self.assertFalse(self.h.rs1_verdict(self.h.parse_entries(self.EFI.replace("0003,0005", "0003,0005,0004"))))
        self.assertFalse(self.h.rs1_verdict(self.h.parse_entries(self.EFI + "Boot0006* Rescue\tHD(6)\n")))

    def test_rs2_rs3(self):
        b, a1, a2 = "1" * 64, "2" * 64, "3" * 64
        ok = (f"BdsDxe: failed to load Boot0003 \"A\": Access Denied\nEFI stub: UEFI Secure Boot is enabled.\n"
              f"ONEMIND-RESCUE: tpm sealed pcr7 sha256 before={b} after={a1}\nONEMIND-RESCUE: ready\n")
        self.assertTrue(self.h.rs2_verdict(ok))
        self.assertFalse(self.h.rs2_verdict(ok + "HEALTH-GATE: x RESULT committed-boot slot=A version=1\n"))
        self.assertFalse(self.h.rs2_verdict(ok.replace("Access Denied", "")))
        self.assertTrue(self.h.rs3_verdict(ok, a2))
        self.assertFalse(self.h.rs3_verdict(ok, a1))                  # same as the value /data is bound to
        self.assertFalse(self.h.rs3_verdict(ok.replace(a1, b), a2))   # PCR 7 did not move
        moved = ok.replace(f"ONEMIND-RESCUE: tpm sealed pcr7 sha256 before={b} after={a1}\nONEMIND-RESCUE: ready\n",
                           f"ONEMIND-RESCUE: ready\nONEMIND-RESCUE: tpm sealed pcr7 sha256 before={b} after={a1}\n")
        self.assertFalse(self.h.rs3_verdict(moved, a2))               # sealed only after ready

    def test_rs4(self):
        status = ("RESCUE-SLOT A root=ok version=1 uki=present\nRESCUE-SLOT B root=empty version=- uki=absent\n"
                  "RESCUE-DATA type=crypto_LUKS state=locked\nRESCUE-FW secure_boot=1 current=0005 next= order=0003\n")
        check = "RESCUE-CHECK onemind-system-a ok\nRESCUE-CHECK done\n"
        self.assertTrue(self.h.rs4_verdict(status, check, True, "x", "x"))
        self.assertFalse(self.h.rs4_verdict(status, check, True, "x", "y"))
        self.assertFalse(self.h.rs4_verdict(status, check, False, "x", "x"))
        self.assertFalse(self.h.rs4_verdict(status.replace("locked", "unlocked"), check, True, "x", "x"))
        self.assertFalse(self.h.rs4_verdict(status, check.replace("a ok", "a errors rc=4"), True, "x", "x"))

    def test_rs5(self):
        t = "RESCUE-REINSTALL ok slot=B version=2\nRESCUE-FW secure_boot=1 current=0005 next=0004 order=0003,0005\n"
        self.assertTrue(self.h.rs5_fw_next(t, "0004"))
        self.assertFalse(self.h.rs5_fw_next(t, "0003"))
        self.assertFalse(self.h.rs5_fw_next(t.replace(" ok ", " FAILED "), "0004"))
        after = self.h.parse_entries(self.EFI.replace("BootCurrent: 0003", "BootCurrent: 0004")
                                     .replace("0003,0005,0001", "0004,0003,0005,0001"))
        self.assertTrue(self.h.rs5_after(after, "0005"))
        self.assertFalse(self.h.rs5_after(after, "0007"))


if __name__ == "__main__":
    unittest.main()
