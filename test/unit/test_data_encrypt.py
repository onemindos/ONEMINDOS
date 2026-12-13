# SPDX-License-Identifier: Apache-2.0
"""IMG-LUKS-01 / IMG-05 (#152): /data as btrfs (subvolumes @ and @storage, with @storage/.snapshots for snapper), inside LUKS2 when the box has a TPM,
TPM2 + recovery-key unlock, and the founder's rule of 2026-11-22: no TPM means unencrypted unless the owner opts in to a
passphrase. data_encrypt.py decides everything; these tests run it with a fake command runner and check the command
sequence, the secrets handling and the 'never touch data that is already there' rules. The real boot (swtpm) is
test/qemu/dataenc.py, run in CI."""
import copy, hashlib, json, importlib.util, os, re, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BASE = os.path.join(ROOT, "os", "rootfs", "layers", "base", "usr", "lib")
spec = importlib.util.spec_from_file_location("data_encrypt", os.path.join(BASE, "onemind", "data_encrypt.py"))
de = importlib.util.module_from_spec(spec)
spec.loader.exec_module(de)
sys.path.insert(0, os.path.join(ROOT, "os", "assemble"))

RECOVERY = "cccccccd-cccccccd-cccccccd-cccccccd-cccccccd-cccccccd-cccccccd-cccccccd"
PASSPHRASE = "correct horse battery staple"
PARTUUID = "6f1d0000-0000-4000-8000-0000000000aa"
LUKS_UUID = "11110000-0000-4000-8000-00000000bbbb"


def rd(*p):
    with open(os.path.join(ROOT, *p)) as f:
        return f.read()


class FakeRunner:
    """Records every command; `fail` is a substring of a command that should fail; `answers` are what
    systemd-ask-password returns, one per call (None = the person gave up)."""
    def __init__(self, fail=None, enroll_out=None, answers=(), partuuid=PARTUUID):
        self.calls, self.fail, self.answers, self.partuuid = [], fail, list(answers), partuuid
        self.enroll_out = f"A secret recovery key has been generated:\n\n    {RECOVERY}\n" if enroll_out is None else enroll_out

    def __call__(self, cmd, input=None, check=True):
        line = " ".join(cmd)
        self.calls.append((cmd, input))
        rc = 1 if self.fail and self.fail in line else 0
        out = self.enroll_out if "--recovery-key" in line and rc == 0 else ""
        if cmd[0] == "blkid" and "export" in cmd:
            out = f"UUID={LUKS_UUID.upper()}\nTYPE=crypto_LUKS\n" + (f"PART_ENTRY_UUID={self.partuuid}\n" if self.partuuid else "")
        if cmd[0] == "systemd-ask-password":
            ans = self.answers.pop(0) if self.answers else None
            rc, out = (1, "") if ans is None else (0, ans + "\n")
        if rc and check:
            raise subprocess.CalledProcessError(rc, cmd, output="", stderr="boom")
        return subprocess.CompletedProcess(cmd, rc, stdout=out, stderr="")

    def lines(self):
        return [" ".join(c) for c, _ in self.calls]


class Classify(unittest.TestCase):
    def test_only_a_zero_head_with_no_signature_is_blank(self):
        self.assertEqual(de.classify("", True), "blank")
        self.assertEqual(de.classify("", False), "unknown")          # random or foreign data: never formatted
        self.assertEqual(de.classify("xfs", True), "unknown")
        self.assertEqual(de.classify("ntfs", False), "unknown")

    def test_ext4_btrfs_and_luks_are_recognised(self):
        self.assertEqual(de.classify("ext4", False), "ext4")
        self.assertEqual(de.classify("btrfs", False), "btrfs")        # a box without a TPM: plain btrfs, left alone
        self.assertEqual(de.classify("crypto_LUKS", False), "luks")

    def test_recovery_key_is_found_in_cryptenroll_output(self):
        self.assertEqual(de.parse_recovery_key(f"noise\n  {RECOVERY}\nmore"), RECOVERY)
        self.assertIsNone(de.parse_recovery_key("no key here"))
        self.assertIsNone(de.parse_recovery_key("aaaaaaaa-aaaaaaaa"))  # 'a' is not a modhex letter; too short anyway


class FounderRule(unittest.TestCase):
    """2026-11-22: TPM -> encrypted, unlocks by itself. No TPM -> unencrypted, unless the owner opts in to a
    passphrase typed at every restart (a home hub must come back by itself after a power cut)."""
    def test_a_tpm_means_encrypted_with_tpm2_unlock(self):
        self.assertEqual(de.plan(True, False), "tpm2")
        self.assertEqual(de.plan(True, True), "tpm2")              # the passphrase option is for boxes without a TPM

    def test_no_tpm_means_plain_unless_the_owner_asks(self):
        self.assertEqual(de.plan(False, False), "plain")
        self.assertEqual(de.plan(False, True), "passphrase")

    def test_a_tpm_the_firmware_announces_but_that_is_not_ready_is_never_plain(self):
        # Fail closed: plain btrfs is left alone on every later boot, so a late TPM driver must not mean "unencrypted".
        self.assertEqual(de.plan(False, False, firmware_tpm=True), "recovery-key")
        self.assertEqual(de.plan(False, True, firmware_tpm=True), "passphrase")
        self.assertEqual(de.plan(True, False, firmware_tpm=True), "tpm2")

    def firmware(self, present, major):
        """firmware_has_tpm() with only the paths in `present` there and tpm_version_major reading `major`."""
        with mock.patch.object(de.os.path, "exists", side_effect=lambda p: p in present), \
             mock.patch.object(de, "read_sysfs", side_effect=lambda p: major if p == de.TPM_VERSION_MAJOR else None):
            return de.firmware_has_tpm()

    def test_the_firmware_tpm_check_reads_the_acpi_table_or_a_tpm2_event_log(self):
        self.assertEqual(de.ACPI_TPM2, "/sys/firmware/acpi/tables/TPM2")
        self.assertEqual(de.EVENT_LOG, "/sys/kernel/security/tpm0/binary_bios_measurements")
        self.assertEqual(de.TPM_VERSION_MAJOR, "/sys/class/tpm/tpm0/tpm_version_major")
        self.assertTrue(self.firmware({de.ACPI_TPM2}, None))       # the ACPI TPM2 table alone is a TPM 2.0
        self.assertTrue(self.firmware({de.EVENT_LOG}, "2"))
        self.assertFalse(self.firmware(set(), "2"))
        self.assertFalse(self.firmware(set(), None))

    def test_an_event_log_from_a_tpm_1_2_or_of_unknown_version_is_not_a_tpm2(self):
        # The kernel makes the event log for a TPM 1.2 too, and a TPM 1.2 never gets /dev/tpmrm0 (systemd's
        # efi_has_tpm2() checks tpm_version_major for the same reason).
        self.assertFalse(self.firmware({de.EVENT_LOG}, "1"))
        self.assertFalse(self.firmware({de.EVENT_LOG}, None))      # the version cannot be read: not a TPM2
        self.assertFalse(self.firmware({de.EVENT_LOG}, ""))

    def test_read_sysfs_strips_and_gives_none_when_the_file_is_missing(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "tpm_version_major")
            with open(p, "w") as f:
                f.write("2\n")
            self.assertEqual(de.read_sysfs(p), "2")
            self.assertIsNone(de.read_sysfs(os.path.join(d, "missing")))

    def test_the_opt_in_is_one_kernel_command_line_word(self):
        self.assertTrue(de.wants_passphrase("quiet onemind.data_encrypt=passphrase console=ttyS0"))
        self.assertTrue(de.wants_passphrase("onemind.data_encrypt=passphrase\n"))
        for line in ("", "quiet", "onemind.data_encrypt=", "onemind.data_encrypt=yes", "xonemind.data_encrypt=passphrase",
                     "onemind.data_encrypt=passphrasex"):
            self.assertFalse(de.wants_passphrase(line), line)


class Passphrase(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(de, "say")
        self.say = p.start()
        self.addCleanup(p.stop)

    def test_asked_twice_and_returned_when_both_match(self):
        r = FakeRunner(answers=[PASSPHRASE, PASSPHRASE])
        self.assertEqual(de.ask_passphrase(r), PASSPHRASE)
        self.assertEqual([c[0] for c, _ in r.calls], ["systemd-ask-password"] * 2)
        self.assertIn("--timeout=0", r.lines()[0])

    def test_a_mismatch_or_a_short_one_asks_again_and_three_failures_give_up(self):
        r = FakeRunner(answers=[PASSPHRASE, PASSPHRASE + "x", "short", PASSPHRASE, PASSPHRASE])   # too short: no 2nd ask
        self.assertEqual(de.ask_passphrase(r), PASSPHRASE)
        r = FakeRunner(answers=["a" * 12, "b" * 12] * 3)
        self.assertIsNone(de.ask_passphrase(r))
        self.assertIsNone(de.ask_passphrase(FakeRunner(answers=[])))  # nobody at the console

    def test_the_passphrase_is_never_on_a_command_line_or_in_a_message(self):
        r = FakeRunner(answers=[PASSPHRASE, PASSPHRASE + "x", PASSPHRASE, PASSPHRASE])
        de.ask_passphrase(r)
        for line in r.lines():
            self.assertNotIn(PASSPHRASE, line)
        for call in self.say.call_args_list:
            self.assertNotIn(PASSPHRASE, " ".join(map(str, call.args)))


class FirstBoot(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.patches = [mock.patch.object(de, "KEYFILE", os.path.join(self.tmp, "vol.key")),
                        mock.patch.object(de, "MKFS_MNT", os.path.join(self.tmp, "mnt"))]
        for p in self.patches:
            p.start()
            self.addCleanup(p.stop)

    def go(self, tpm, passphrase=None, **kw):
        r = FakeRunner(**kw)
        return r, de.first_boot_encrypt("/dev/vda7", tpm, r, rand=lambda n: b"\x07" * n, passphrase=passphrase)

    STEPS = ("luksFormat", "cryptsetup open", "mkfs.btrfs", "subvolume create", "chmod", "set-default", "umount",
             "--recovery-key", "luksAddKey", "--tpm2-device=auto", "luksKillSlot", "mount", "blkid", "token import")

    def step(self, line):
        return next(w for w in self.STEPS if w in line)

    def test_order_and_flags(self):
        r, res = self.go(True)
        L = r.lines()
        self.assertEqual([self.step(l) for l in L],
                         ["luksFormat", "blkid", "token import", "cryptsetup open", "mkfs.btrfs", "mount", "subvolume create", "subvolume create",
                          "subvolume create", "chmod", "set-default", "umount", "--recovery-key", "--tpm2-device=auto",
                          "luksKillSlot"])
        self.assertEqual(len([l for l in L if "subvolume create" in l]), 3)      # @, @storage, @storage/.snapshots
        fmt = L[0]
        self.assertIn("--type luks2", fmt)
        self.assertIn("aes-xts-plain64", fmt)
        self.assertTrue(fmt.endswith("/dev/vda7"))
        self.assertIn("--tpm2-pcrs=7", next(l for l in L if "--tpm2-device=auto" in l))
        mk = next(l for l in L if l.startswith("mkfs.btrfs"))
        self.assertIn("-L onemind-data", mk)
        self.assertTrue(mk.endswith(" /dev/mapper/onemind-data"))
        self.assertFalse(any("mkfs.ext4" in l for l in L))
        self.assertEqual(res, {"recovery_key": RECOVERY, "tpm2": True, "passphrase": False})
        # rv7 OS-12: discards are allowed and stored in the LUKS2 header with the other persistent flags.
        op = next(c for c, _ in r.calls if c[:2] == ["cryptsetup", "open"])
        self.assertIn("--allow-discards", op)
        self.assertIn("--persistent", op)

    def test_the_luks2_header_gets_the_onemind_token_the_factory_reset_looks_for(self):
        """internal/host/reset.go lists a LUKS2 data partition only with token id 30 of type onemind-storage whose
        partuuid is the partition's own (ops.Candidates, ops.Choose); without it the reset refused every default box."""
        r, _ = self.go(True)
        L = r.lines()
        i = next(i for i, l in enumerate(L) if "token import" in l)
        cmd, stdin = r.calls[i]
        self.assertEqual(cmd, ["cryptsetup", "token", "import", "--token-id", "30", "/dev/vda7"])
        tok = json.loads(stdin)
        self.assertEqual(tok["type"], "onemind-storage")
        self.assertEqual(tok["partuuid"], PARTUUID)
        self.assertEqual(tok["member_uuid"], LUKS_UUID)
        self.assertEqual(tok["generation"], 1)
        self.assertEqual(tok["keyslots"], [])
        # the set id is also the btrfs UUID, and the token is written right after the format (before any unlock)
        mk = next(l for l in L if l.startswith("mkfs.btrfs"))
        self.assertIn(f"-U {tok['set_uuid']} ", mk)
        self.assertRegex(tok["set_uuid"], r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")
        self.assertLess(i, next(i for i, l in enumerate(L) if l.startswith("cryptsetup open")))
        self.assertNotIn(RECOVERY, json.dumps(r.calls[i]))

    def test_the_token_is_the_one_the_go_side_reads(self):
        src = rd("internal/storage/luks.go")
        self.assertIn(f"TokenID = {de.TOKEN_ID}", src)
        self.assertIn(f'TokenType = "{de.TOKEN_TYPE}"', src)
        for key in json.loads(de.onemind_token("s", "m", "p")):
            self.assertIn(f'json:"{key}"', src)

    def test_a_partition_without_a_gpt_id_still_encrypts_but_says_the_reset_will_refuse(self):
        r = FakeRunner(partuuid="")
        with mock.patch.object(de, "say") as say:
            de.first_boot_encrypt("/dev/vda7", False, r, rand=lambda n: b"\x07" * n, passphrase=None)
        self.assertFalse(any("token import" in l for l in r.lines()))
        self.assertTrue(any("refuse" in str(c.args[0]) for c in say.call_args_list))

    def test_btrfs_gets_at_and_storage_with_snapshots_inside_storage_and_at_is_what_data_mounts(self):
        r, _ = self.go(True)
        mnt = de.MKFS_MNT
        L = r.lines()
        self.assertIn(f"mount -t btrfs -o subvolid=5 /dev/mapper/onemind-data {mnt}", L)
        self.assertEqual([l.split()[-1] for l in L if "subvolume create" in l],
                         [f"{mnt}/@", f"{mnt}/@storage", f"{mnt}/@storage/.snapshots"])
        # never a top-level snapshots subvolume (it would be a sibling snapper does not look in), and @ is never a
        # place snapper could snapshot: the k3s data and the databases live in @
        self.assertFalse(any("@snapshots" in l for l in L))
        self.assertTrue(os.path.isdir(os.path.join(mnt, "@", "storage")))        # the mount point of data-storage.mount
        self.assertIn(f"chmod 0750 {mnt}/@storage/.snapshots", L)    # snapper wants its snapshot directory root-only
        self.assertIn(f"btrfs subvolume set-default {mnt}/@", L)     # fstab mounts /data with no subvol= option
        self.assertIn(f"umount {mnt}", L)

    def test_the_random_volume_key_slot_is_killed_with_the_recovery_key_on_stdin(self):
        """cryptsetup luksKillSlot checks the key against the OTHER slots: the slot's own key is refused (checked with
        cryptsetup 2.7 on a file image), so the recovery key goes in on stdin."""
        r, _ = self.go(True)
        cmd, given = r.calls[-1]
        self.assertEqual(cmd, ["cryptsetup", "luksKillSlot", "--batch-mode", "--key-file", "-", "/dev/vda7", "0"])
        self.assertEqual(given, RECOVERY)

    def test_the_passphrase_goes_into_its_own_slot_on_stdin_only(self):
        r, res = self.go(False, passphrase=PASSPHRASE)
        add = [(c, i) for c, i in r.calls if "luksAddKey" in c]
        self.assertEqual(len(add), 1)
        cmd, given = add[0]
        self.assertEqual(given, PASSPHRASE)                           # no newline: what the boot prompt hands over
        self.assertEqual(cmd[-1], "-")
        self.assertIn("argon2id", cmd)                                # a person's passphrase gets the slow hash
        self.assertIn(de.KEYFILE, cmd)
        self.assertFalse(any("--tpm2" in l for l in r.lines()))
        self.assertTrue(any("--recovery-key" in l for l in r.lines()))  # the kit still gets a recovery key
        for line in r.lines():
            self.assertNotIn(PASSPHRASE, line)
        self.assertEqual(res, {"recovery_key": RECOVERY, "tpm2": False, "passphrase": True})

    def test_no_tpm_means_no_tpm_enrolment(self):
        r, res = self.go(False)
        self.assertFalse(any("--tpm2" in l for l in r.lines()))
        self.assertEqual(res["tpm2"], False)
        self.assertEqual(res["recovery_key"], RECOVERY)

    def test_a_tpm_that_refuses_is_not_fatal(self):
        r, res = self.go(True, fail="--tpm2-device")
        self.assertEqual(res["tpm2"], False)
        self.assertEqual(res["recovery_key"], RECOVERY)

    def test_the_volume_key_is_in_a_0600_file_removed_afterwards_and_never_on_a_command_line(self):
        seen = {}
        class Spy(FakeRunner):
            def __call__(s, cmd, input=None, check=True):
                if "luksFormat" in cmd:
                    seen["mode"] = oct(os.stat(de.KEYFILE).st_mode & 0o777)
                    seen["bytes"] = open(de.KEYFILE, "rb").read()
                return super().__call__(cmd, input, check)
        r = Spy()
        de.first_boot_encrypt("/dev/vda7", True, r, rand=lambda n: b"\x07" * n)
        self.assertEqual(seen["mode"], "0o600")
        self.assertEqual(seen["bytes"], b"\x07" * 64)
        self.assertFalse(os.path.exists(de.KEYFILE))
        for line in r.lines():
            self.assertNotIn(RECOVERY, line)
            self.assertNotIn("0707", line)
        self.assertTrue(all(i in (None, RECOVERY) for c, i in r.calls if c[:3] != ["cryptsetup", "token", "import"]))   # the token JSON holds ids, no secret

    def test_a_failure_wipes_the_partition_back_to_blank_and_removes_the_key(self):
        for step in ("luksFormat", "mkfs.btrfs", "subvolume create", "--recovery-key"):
            with self.subTest(step=step):
                r = FakeRunner(fail=step)
                with self.assertRaises(subprocess.CalledProcessError if step != "--recovery-key" else subprocess.CalledProcessError):
                    de.first_boot_encrypt("/dev/vda7", True, r)
                self.assertTrue(r.lines()[-1].startswith("wipefs --all --force /dev/vda7"), r.lines())
                self.assertFalse(os.path.exists(de.KEYFILE))
                if step != "luksFormat":
                    self.assertTrue(any(l.startswith("cryptsetup close onemind-data") for l in r.lines()))
                if step == "subvolume create":
                    self.assertIn(f"umount {de.MKFS_MNT}", r.lines())     # never left mounted

    def test_the_cleanup_leaves_a_head_that_classifies_as_blank(self):
        """Real file, not a call log: luksFormat leaves a header and keyslots far past the two magics that wipefs
        erases. After a failed first boot the next boot must see 'blank' again and retry."""
        node = os.path.join(self.tmp, "part.img")
        with open(node, "wb") as f:
            f.truncate(20 << 20)

        class Runner(FakeRunner):
            def __call__(self, cmd, input=None, check=True):
                if cmd[:2] == ["cryptsetup", "luksFormat"]:       # header + keyslot area, like real LUKS2
                    with open(node, "r+b") as f:
                        f.write(b"LUKS\xba\xbe" + b"\xa5" * ((2 << 20) - 6))
                        f.seek(0x4000)
                        f.write(b"SKUL\xba\xbe")
                if cmd[0] == "wipefs":                             # erases only the two magics
                    with open(node, "r+b") as f:
                        f.write(b"\0" * 6)
                        f.seek(0x4000)
                        f.write(b"\0" * 6)
                return super().__call__(cmd, input, check)

        r = Runner(fail="mkfs.btrfs")
        with self.assertRaises(subprocess.CalledProcessError):
            de.first_boot_encrypt(node, False, r)
        self.assertTrue(de.head_is_zero(node))
        self.assertEqual(de.classify("", de.head_is_zero(node)), "blank")
        with open(node, "rb") as f:
            self.assertFalse(any(f.read(de.SCRUB_BYTES)))

    def test_wipefs_alone_would_not_have_been_enough(self):
        node = os.path.join(self.tmp, "p2.img")
        with open(node, "wb") as f:
            f.write(b"\0" * 6 + b"\xa5" * 4096)
        self.assertFalse(de.head_is_zero(node))
        de.zero_head(node)
        self.assertTrue(de.head_is_zero(node))

    def test_no_recovery_key_in_the_output_is_a_failure_not_a_silent_success(self):
        r = FakeRunner(enroll_out="nothing useful")
        with self.assertRaises(RuntimeError):
            de.first_boot_encrypt("/dev/vda7", True, r)
        self.assertTrue(r.lines()[-1].startswith("wipefs"))


class Plain(unittest.TestCase):
    """No TPM and no opt-in: btrfs straight on the partition, no LUKS, no key of any kind."""
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        p = mock.patch.object(de, "MKFS_MNT", os.path.join(self.tmp, "mnt"))
        p.start()
        self.addCleanup(p.stop)

    def test_btrfs_with_subvolumes_and_nothing_else(self):
        r = FakeRunner()
        de.make_plain("/dev/vda7", r)
        L = r.lines()
        self.assertFalse(any(l.startswith("cryptsetup") or "cryptenroll" in l for l in L))
        mk = next(l for l in L if l.startswith("mkfs.btrfs"))
        self.assertTrue(mk.endswith(" /dev/vda7"))
        self.assertNotIn(" -f", mk)          # the raw partition: mkfs must refuse if anything appeared on it
        self.assertEqual(len([l for l in L if "subvolume create" in l]), 3)      # @, @storage, @storage/.snapshots
        self.assertTrue(any("set-default" in l for l in L))

    def test_a_failure_puts_the_partition_back_to_blank(self):
        r = FakeRunner(fail="subvolume create")
        with mock.patch.object(de, "zero_head") as z, self.assertRaises(subprocess.CalledProcessError):
            de.make_plain("/dev/vda7", r)
        self.assertIn("wipefs --all --force /dev/vda7", r.lines())
        z.assert_called_once_with("/dev/vda7")


class Consoles(unittest.TestCase):
    """The recovery key and the prompts must reach a person during early boot, while the boot splash (plymouth) runs and
    swallows /dev/console (found booting E1: the key was in the journal's absence AND on no console)."""
    def test_the_active_consoles_come_from_sysfs(self):
        with tempfile.TemporaryDirectory() as t:
            f = os.path.join(t, "active")
            open(f, "w").write("tty0 ttyS0\n")
            with mock.patch.object(de, "ACTIVE_CONSOLES", f):
                self.assertEqual(de.console_devices(), ["/dev/tty0", "/dev/ttyS0"])
                self.assertEqual(de.serial_consoles(), ["/dev/ttyS0"])        # the screen is not a serial port
            with mock.patch.object(de, "ACTIVE_CONSOLES", os.path.join(t, "missing")):
                self.assertEqual(de.console_devices(), [])

    def test_the_recovery_key_goes_to_the_screen_only_unless_serial_is_opted_in(self):
        """#1118: a serial console is often logged on another machine, so by default the key is drawn on the screen's
        own terminals and nowhere else; the owner of a headless box can opt in with onemind.recovery_key=serial."""
        names = ["tty0", "ttyS0", "ttyAMA0", "ttyUSB0", "tty1", "hvc0", "console"]
        self.assertEqual(de.key_terminals(names, "quiet console=tty0 console=ttyS0,115200"), ["/dev/tty0", "/dev/tty1"])
        self.assertEqual(de.key_terminals(names, "quiet onemind.recovery_key=serial"),
                         ["/dev/tty0", "/dev/ttyS0", "/dev/ttyAMA0", "/dev/ttyUSB0", "/dev/tty1"])   # never hvc0
        self.assertEqual(de.key_terminals(["ttyS0"], "onemind.recovery_key=serialx"), [])           # exact word only

    def test_a_box_with_no_screen_shows_the_key_nowhere_not_even_dev_console(self):
        opened = []
        with mock.patch.object(de.os, "open", lambda path, *a, **k: opened.append(path) or (_ for _ in ()).throw(OSError())):
            self.assertEqual(de.show_recovery_key(RECOVERY, []), 0)
            self.assertEqual(de.show_recovery_key(RECOVERY, ["/nonexistent/tty0"]), 0)
        self.assertNotIn("/dev/console", opened)
        with mock.patch.object(de, "console_devices", return_value=["/dev/ttyS0"]), \
                mock.patch.object(de, "cmdline", return_value="console=ttyS0,115200"), \
                mock.patch.object(de, "to_consoles") as tc:
            self.assertEqual(de.show_recovery_key(RECOVERY), 0)
        tc.assert_not_called()

    def test_serial_ports_are_recognised_by_name(self):
        self.assertEqual(de.serial_consoles(["tty0", "ttyS0", "ttyS1", "ttyAMA0", "ttyUSB0", "tty1", "hvc0"]),
                         ["/dev/ttyS0", "/dev/ttyS1", "/dev/ttyAMA0", "/dev/ttyUSB0"])

    def test_a_line_goes_to_every_console_terminal_and_not_twice_to_dev_console(self):
        with tempfile.TemporaryDirectory() as t:
            a, b = os.path.join(t, "tty0"), os.path.join(t, "ttyS0")
            for p in (a, b):
                open(p, "w").close()
            self.assertEqual(de.to_consoles("hello", [a, b]), 2)
            self.assertEqual(open(a, "rb").read(), b"hello\r\n")
            self.assertEqual(open(b, "rb").read(), b"hello\r\n")

    def test_dev_console_is_only_the_fallback(self):
        with tempfile.TemporaryDirectory() as t:
            fallback = os.path.join(t, "console")
            open(fallback, "w").close()
            real_open = os.open
            with mock.patch.object(de.os, "open", lambda path, *a, **k: real_open(fallback if path == "/dev/console" else path, *a, **k)):
                self.assertEqual(de.to_consoles("x", [os.path.join(t, "nope")]), 1)      # none took it: /dev/console did
                self.assertEqual(open(fallback, "rb").read(), b"x\r\n")
                open(fallback, "w").close()
                ok = os.path.join(t, "ttyS0")
                open(ok, "w").close()
                self.assertEqual(de.to_consoles("y", [ok]), 1)
                self.assertEqual(open(fallback, "rb").read(), b"")                           # a terminal took it: no second copy

    def test_writing_never_raises_and_never_takes_a_terminal(self):
        self.assertEqual(de.to_consoles("x", ["/nonexistent/tty"]) in (0, 1), True)      # missing devices are skipped
        flags = []
        real_open = os.open
        with tempfile.TemporaryDirectory() as t:
            f = os.path.join(t, "tty")
            open(f, "w").close()
            with mock.patch.object(de.os, "open", lambda path, fl, *a: (flags.append(fl), real_open(path, fl, *a))[1]):
                de.to_consoles("x", [f])
        self.assertTrue(flags[0] & os.O_NOCTTY and flags[0] & os.O_NONBLOCK)

    def test_the_recovery_key_goes_to_the_consoles_and_never_to_stdout_or_the_journal(self):
        sent = []
        out = []
        with mock.patch.object(de, "to_consoles", lambda line, devices=None: sent.append(line) or 1), \
                mock.patch("builtins.print", lambda *a, **k: out.append(a)):
            de.say("RECOVERY KEY: " + RECOVERY, journal=False)
            de.say("something harmless")
        self.assertEqual(len(sent), 2)
        self.assertIn(RECOVERY, sent[0])
        self.assertEqual(out, [("ONEMIND-DATA-CRYPT: something harmless",)])

    def test_the_serial_agent_is_started_per_serial_port_and_always_stopped(self):
        started, killed = [], []

        class P:
            def __init__(self, cmd, **kw):
                started.append((cmd, kw))
                self.pid = 4242 + len(started)

            def wait(self, t=None):
                return 0
        with mock.patch.object(de.os, "killpg", lambda pid, sig: killed.append((pid, sig))):
            with de.serial_prompt_agent(["/dev/ttyS0", "/dev/ttyS1"], popen=P) as n:
                self.assertEqual(n, 2)
                self.assertEqual([c for c, _ in started],
                                 [[de.AGENT, "--watch", "--console=/dev/ttyS0"], [de.AGENT, "--watch", "--console=/dev/ttyS1"]])
                self.assertTrue(all(kw["start_new_session"] for _, kw in started))
            self.assertEqual(len(killed), 2)
            killed.clear()
            with self.assertRaises(RuntimeError), de.serial_prompt_agent(["/dev/ttyS0"], popen=P):
                raise RuntimeError("boom")
            self.assertEqual(len(killed), 1)                                              # stopped on failure too

    def test_no_serial_console_means_no_agent(self):
        with mock.patch.object(de, "serial_consoles", lambda names=None: []):
            with de.serial_prompt_agent(popen=lambda *a, **k: self.fail("started an agent")) as n:
                self.assertEqual(n, 0)

    def test_the_prompts_run_inside_the_agent(self):
        order = []

        class Ctx:
            def __enter__(self):
                order.append("agent on")

            def __exit__(self, *a):
                order.append("agent off")

        def runner(cmd, input=None, check=True):
            order.append(cmd[0].split("/")[-1] if "attach" not in cmd else "attach")
            return subprocess.CompletedProcess(cmd, 1 if "attach" in cmd else 0, stdout="longenoughpass\n", stderr="")
        with mock.patch.object(de, "serial_prompt_agent", lambda *a, **k: Ctx()), mock.patch.object(de, "say", lambda *a, **k: None):
            de.unlock("/dev/vda7", False, runner)
            self.assertEqual(order, ["agent on", "attach", "agent off"])
            order.clear()
            de.ask_passphrase(runner, tries=1)
            self.assertEqual(order[0], "agent on")
            self.assertEqual(order[-1], "agent off")
            self.assertIn("systemd-ask-password", order)

    def test_the_service_waits_for_the_serial_agent_tools(self):
        """The agent binary is in the systemd package (always installed); its path is the one the stock unit uses."""
        self.assertEqual(de.AGENT, "/usr/bin/systemd-tty-ask-password-agent")


class Unlock(unittest.TestCase):
    def test_tpm_first_and_headless(self):
        r = FakeRunner()
        self.assertEqual(de.unlock("/dev/vda7", True, r), "tpm2")
        self.assertEqual(len(r.calls), 1)
        self.assertIn("tpm2-device=auto,headless=true", r.lines()[0])

    def test_a_tpm_that_does_not_match_falls_back_to_asking(self):
        """Since Lane S item G the TPM box asks itself (once) so it can re-seal with the same key; see Reseal."""
        r = FakeRunner(fail="tpm2-device=auto,headless", answers=[RECOVERY])
        with tempfile.TemporaryDirectory() as d, mock.patch.multiple(de, RUN=d, RESEAL_FILE=d + "/r.json"), \
             mock.patch.object(de, "secure_boot", return_value="off"), mock.patch.object(de, "say"):
            self.assertEqual(de.unlock("/dev/vda7", True, r), "recovery-key")
        self.assertIn("systemd-ask-password", r.lines()[1])
        self.assertNotIn("headless", r.lines()[1])           # headless would forbid the prompt
        self.assertEqual(r.calls[2], (["cryptsetup", "open", "--allow-discards", "--key-file", "-", "/dev/vda7", "onemind-data"],
                                      RECOVERY))

    def test_no_tpm_goes_straight_to_the_prompt(self):
        r = FakeRunner()
        with mock.patch.object(de, "say") as say:
            self.assertEqual(de.unlock("/dev/vda7", False, r), "recovery-key")
        self.assertEqual(len(r.calls), 1)
        self.assertIn("passphrase or the recovery key", say.call_args.args[0])   # an opted-in box has both

    def test_every_attach_passes_trim_to_the_ssd(self):
        """rv7 OS-12: without "discard" the weekly fstrim and btrfs's async discard stop at dm-crypt. On the attach
        line (not only in the header) so boxes encrypted before the fix get TRIM at their next boot too."""
        # Since Lane S item G a refused TPM asks for the recovery key and opens the disk with `cryptsetup open` (then
        # re-seals): that attach must pass TRIM too. Every attach and open line is checked; there is at least one.
        for tpm, fail, answers in ((True, None, ()), (True, "tpm2-device", ()), (True, "tpm2-device=auto,headless", [RECOVERY]),
                                   (False, None, ())):
            r = FakeRunner(fail=fail, answers=answers)
            with tempfile.TemporaryDirectory() as d, mock.patch.multiple(de, RUN=d, RESEAL_FILE=d + "/r.json"), \
                 mock.patch.object(de, "secure_boot", return_value="off"), mock.patch.object(de, "say"):
                de.unlock("/dev/vda7", tpm, r)
            attaches = [c for c, _ in r.calls if c[:2] in (["systemd-cryptsetup", "attach"], ["cryptsetup", "open"])
                        or (len(c) > 1 and c[1] == "attach")]
            self.assertTrue(attaches, r.lines())
            if answers:
                self.assertTrue(any(c[1] == "open" for c in attaches), r.lines())
            for c in attaches:
                line = " ".join(c)
                if c[1] == "open":
                    self.assertIn("--allow-discards", c, line)
                else:
                    opts = c[-1].split(",")
                    self.assertEqual(opts[0], "luks", line)
                    self.assertIn("discard", opts, line)

    def test_three_wrong_keys_leave_it_locked(self):
        self.assertIsNone(de.unlock("/dev/vda7", False, FakeRunner(fail="tries=3")))


class Reseal(unittest.TestCase):
    """Lane S item G: the TPM refused (PCR 7 changed: BIOS or dbx update, Secure Boot on or off; or the disk moved).
    States: TPM unlock -> refused -> ask (at most 3) -> key opens the disk -> re-seal with that key -> record."""
    def setUp(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        self.dir, self.secure_boot = d, de.secure_boot
        for p in (mock.patch.multiple(de, RUN=d, RESEAL_FILE=d + "/tpm-reseal.json", STATE=d + "/data-crypt.json"),
                  mock.patch.object(de, "secure_boot", return_value="on"), mock.patch.object(de, "say")):
            p.start()
            self.addCleanup(p.stop)

    class Disk(FakeRunner):
        """Opens only with RECOVERY; `tpm_takes` says whether the TPM accepts the new seal."""
        def __init__(self, answers, tpm_takes=True):
            super().__init__(fail="headless=true", answers=answers)
            self.tpm_takes = tpm_takes

        def __call__(self, cmd, input=None, check=True):
            r = super().__call__(cmd, input, check)
            if cmd[:2] == ["cryptsetup", "open"]:
                r.returncode = 0 if input == RECOVERY else 2
            if "--wipe-slot=tpm2" in cmd:
                r.returncode = 0 if self.tpm_takes and input == RECOVERY else 1
            return r

    def record(self):
        p = Path(self.dir, "tpm-reseal.json")
        return json.loads(p.read_text()) if p.exists() else None

    def test_the_key_is_asked_once_opens_the_disk_and_re_seals_with_the_same_key(self):
        r = self.Disk([RECOVERY])
        out = {}
        self.assertEqual(de.unlock("/dev/vda7", True, r, out=out), "recovery-key")
        reseal = [c for c in r.calls if c[0][0] == "systemd-cryptenroll"]
        self.assertEqual(reseal, [(["systemd-cryptenroll", "--unlock-key-file=/dev/stdin", "--tpm2-device=auto",
                                    "--tpm2-pcrs=7", "--wipe-slot=tpm2", "/dev/vda7"], RECOVERY)])
        self.assertEqual(sum("systemd-ask-password" in l for l in r.lines()), 1)
        rec = self.record()
        self.assertEqual(out["reseal"], rec)
        self.assertEqual((rec["trigger"], rec["ok"], rec["pcrs"], rec["secure_boot"]), ("boot", True, "7", "on"))
        self.assertNotIn(RECOVERY, json.dumps(rec) + repr(r.lines()))       # stdin only, never a file or command line

    class Header(Disk):
        """Disk, plus a LUKS2 header whose systemd-tpm2 tokens the fake systemd-cryptenroll changes like v257 does: a
        token with the same PCR policy digest already there means no operation (exit 0, nothing changes)."""
        def __init__(self, answers, same_policy, fresh_enrol_ok=True):
            super().__init__(answers)
            self.slots, self.same_policy, self.fresh_enrol_ok = ["1"], same_policy, fresh_enrol_ok

        def __call__(self, cmd, input=None, check=True):
            r = super().__call__(cmd, input, check)
            if cmd[:3] == ["cryptsetup", "luksDump", "--dump-json-metadata"]:
                tokens = {"0": {"type": "systemd-recovery", "keyslots": ["0"]}, "30": {"type": "onemind-storage"}}
                tokens.update({str(i + 1): {"type": "systemd-tpm2", "keyslots": [s]} for i, s in enumerate(self.slots)})
                r.stdout = json.dumps({"keyslots": {}, "tokens": tokens})
            elif cmd[0] == "systemd-cryptenroll":
                enrol, wipe = "--tpm2-device=auto" in cmd, "--wipe-slot=tpm2" in cmd
                if enrol and not wipe:
                    r.returncode = 0 if self.fresh_enrol_ok and input == RECOVERY else 1
                elif wipe and not enrol:
                    r.returncode = 0                            # wiping alone needs no key
                if r.returncode == 0:
                    if enrol and not (self.same_policy and self.slots):
                        self.slots = ["2"]                      # a new slot; --wipe-slot=tpm2 removed the old one
                    elif wipe and not enrol:
                        self.slots = []
            return r

    def enrol_calls(self, r):
        return [(c, i) for c, i in r.calls if c[0] == "systemd-cryptenroll"]

    def test_pcr7_changed_re_seals_in_one_step(self):
        r = self.Header([RECOVERY], same_policy=False)
        self.assertEqual(de.unlock("/dev/vda7", True, r), "recovery-key")
        self.assertEqual(len(self.enrol_calls(r)), 1)
        self.assertEqual(r.slots, ["2"])
        self.assertTrue(self.record()["ok"])

    def test_another_tpm_with_the_same_pcr7_gets_a_fresh_seal_not_a_no_op(self):
        """#1659 (QEMU E9): a moved disk or a cleared TPM with PCR 7 unchanged. systemd-cryptenroll keeps the old token
        (same policy digest), which this TPM can never open; the boot then wipes it and seals a new one."""
        r = self.Header([RECOVERY], same_policy=True)
        self.assertEqual(de.unlock("/dev/vda7", True, r), "recovery-key")
        calls = self.enrol_calls(r)
        self.assertEqual(calls[1:], [
            (["systemd-cryptenroll", "--wipe-slot=tpm2", "/dev/vda7"], None),
            (["systemd-cryptenroll", "--unlock-key-file=/dev/stdin", "--tpm2-device=auto", "--tpm2-pcrs=7", "/dev/vda7"],
             RECOVERY)])
        self.assertEqual(r.slots, ["2"])
        self.assertTrue(self.record()["ok"])
        self.assertNotIn(RECOVERY, repr(r.lines()))

    def test_a_fresh_seal_that_fails_after_the_wipe_says_not_re_sealed(self):
        r = self.Header([RECOVERY], same_policy=True, fresh_enrol_ok=False)
        self.assertEqual(de.unlock("/dev/vda7", True, r), "recovery-key")    # the recovery key still opened it
        self.assertFalse(self.record()["ok"])
        self.assertEqual(r.slots, [])

    def test_the_console_command_keeps_a_seal_the_tpm_still_opens(self):
        r = self.Header([], same_policy=True)
        self.assertTrue(de.reseal("/dev/vda7", RECOVERY, r))
        self.assertEqual(len(self.enrol_calls(r)), 1)               # refused=False: a no-op is the right answer
        self.assertEqual(r.slots, ["1"])

    def test_tpm2_keyslots_reads_only_systemd_tpm2_tokens(self):
        r = self.Header([], same_policy=False)
        self.assertEqual(de.tpm2_keyslots("/dev/vda7", r), ["1"])
        self.assertIsNone(de.tpm2_keyslots("/dev/vda7", FakeRunner()))            # unreadable header: unknown
        self.assertIsNone(de.tpm2_keyslots("/dev/vda7", FakeRunner(fail="luksDump")))

    def test_the_prompt_is_the_one_the_battery_and_a_person_know(self):
        self.assertRegex(de.RECOVERY_PROMPT, r"(?i)please enter recovery key for disk onemind-data")

    def test_a_wrong_key_asks_again_and_the_right_one_re_seals(self):
        r = self.Disk(["wrong-wrong-wrong", RECOVERY.replace("-", "").upper()])   # typed without dashes is fine
        self.assertEqual(de.unlock("/dev/vda7", True, r), "recovery-key")
        self.assertEqual(sum(l.startswith("cryptsetup open") for l in r.lines()), 2)
        self.assertTrue(self.record()["ok"])

    def test_three_wrong_keys_or_giving_up_stay_locked_and_change_nothing(self):
        for answers in (["a", "b", "c"], [None, None, None]):
            r = self.Disk(answers)
            out = {}
            self.assertIsNone(de.unlock("/dev/vda7", True, r, out=out))
            self.assertFalse(any(c[0][0] == "systemd-cryptenroll" for c in r.calls))
            self.assertEqual(sum("systemd-ask-password" in l for l in r.lines()), 3)
            self.assertIsNone(out["reseal"])
            self.assertIsNone(self.record())

    def test_a_tpm_that_refuses_the_new_seal_still_opens_the_disk_and_says_so(self):
        out = {}
        self.assertEqual(de.unlock("/dev/vda7", True, self.Disk([RECOVERY], tpm_takes=False), out=out), "recovery-key")
        self.assertFalse(out["reseal"]["ok"])
        self.assertFalse(self.record()["ok"])

    def test_a_working_tpm_never_asks_and_never_re_seals(self):
        r = FakeRunner()
        self.assertEqual(de.unlock("/dev/vda7", True, r), "tpm2")
        self.assertEqual(len(r.calls), 1)
        self.assertIsNone(self.record())

    def test_secure_boot_state_comes_from_the_firmware_variable(self):
        sb = self.secure_boot
        with tempfile.TemporaryDirectory() as d:
            var = os.path.join(d, "SecureBoot")
            self.assertEqual(sb(var, os.path.join(d, "missing")), "no-efi")
            self.assertEqual(sb(var, d), "off")                # firmware without the variable
            for raw, want in ((b"\x06\x00\x00\x00\x01", "on"), (b"\x06\x00\x00\x00\x00", "off"), (b"\x06", "unknown")):
                Path(var).write_bytes(raw)
                self.assertEqual(sb(var, d), want)

    def console(self, runner, key=RECOVERY, tpm=True, root=True):
        actual_exists = os.path.exists
        with mock.patch.object(de.os, "geteuid", return_value=0 if root else 1000), \
             mock.patch.object(de.sys.stdin, "isatty", return_value=True), \
             mock.patch.object(de.os.path, "exists", side_effect=lambda p: tpm if p == de.TPM_DEV else actual_exists(p)), \
             mock.patch.object(de.os.path, "realpath", return_value="/dev/dm-0"), \
             mock.patch.object(de, "read_sysfs", side_effect=lambda p: {"uuid": "CRYPT-LUKS2-x", "name": "onemind-data"}.get(p.split("/")[-1])), \
             mock.patch.object(de.os, "listdir", return_value=["vda7"]), mock.patch("builtins.print") as printed:
            rc = de.reseal_command(runner=runner, prompt=lambda _: key)
        self.assertNotIn(RECOVERY, repr(printed.call_args_list))
        return rc

    def test_the_console_command_re_seals_after_a_planned_firmware_change(self):
        de.write_state(state="encrypted", unlock="recovery-key", tpm2=True, sealed=False, secure_boot="off")
        r = self.Disk([])
        self.assertEqual(self.console(r), 0)
        self.assertEqual([c for c, _ in r.calls if c[0] == "systemd-cryptenroll"][0][-1], "/dev/vda7")
        self.assertEqual(self.record()["trigger"], "owner")
        st = json.loads(Path(self.dir, "data-crypt.json").read_text())
        self.assertEqual((st["state"], st["unlock"], st["sealed"], st["secure_boot"]), ("encrypted", "recovery-key", True, "on"))

    def test_the_console_command_refuses_without_root_a_tpm_or_the_right_key(self):
        self.assertEqual(self.console(self.Disk([]), root=False), 1)
        self.assertEqual(self.console(self.Disk([]), tpm=False), 1)
        self.assertIsNone(self.record())
        self.assertEqual(self.console(self.Disk([]), key="wrong"), 1)
        self.assertFalse(self.record()["ok"])
        self.assertFalse(Path(self.dir, "data-crypt.json").exists())   # a failed re-seal claims nothing

    def test_reseal_is_a_documented_subcommand(self):
        src = rd("os/rootfs/layers/base/usr/lib/onemind/data_encrypt.py")
        self.assertIn('sys.argv[1:] == ["reseal"]', src)
        self.assertIn("usage: data-encrypt [recover-kit | reseal | kit-handoff]", src)


class Main(unittest.TestCase):
    """main() with the disk faked: what it finds decides what it does."""
    def run_main(self, sig, zero, tpm=False, cmdline="quiet", pw=PASSPHRASE, firmware_tpm=False, event_log=None,
                 unlocked=None, reseal=None):
        """`event_log` is None (no firmware event log) or what tpm_version_major reads ("1", "2"). `unlocked` is what
        unlock() answers (default: 'tpm2' on a TPM box, else locked) and `reseal` the record it hands back."""
        r = FakeRunner()

        def unlock(node, has_tpm, runner, out=None):
            if out is not None and reseal is not None:
                out["reseal"] = reseal
            return unlocked or ("tpm2" if tpm else None)
        exists = lambda p: {"/dev/tpmrm0": tpm, "/sys/firmware/acpi/tables/TPM2": firmware_tpm,
                            "/sys/kernel/security/tpm0/binary_bios_measurements": event_log is not None}.get(p, False)
        mock.patch.object(de, "read_sysfs", side_effect=lambda p: event_log
                          if p == "/sys/class/tpm/tpm0/tpm_version_major" else None).start()
        self.plain = mock.patch.object(de, "make_plain").start()
        self.ask = mock.patch.object(de, "ask_passphrase", return_value=pw).start()
        mock.patch.object(de, "cmdline", return_value=cmdline).start()
        self.addCleanup(mock.patch.stopall)
        with mock.patch.object(de, "wait_for", return_value=True), \
             mock.patch.object(de.os.path, "realpath", return_value="/dev/vda7"), \
             mock.patch.object(de.os.path, "exists", side_effect=exists), \
             mock.patch.object(de, "signature", return_value=sig), \
             mock.patch.object(de, "head_is_zero", return_value=zero), \
             mock.patch.object(de, "say") as self.said, mock.patch.object(de, "write_state") as ws, \
             mock.patch.object(de, "keep_recovery_key") as keep, \
             mock.patch.object(de, "first_boot_encrypt", side_effect=lambda node, has_tpm, runner, passphrase=None:
                               {"recovery_key": RECOVERY, "tpm2": has_tpm, "passphrase": bool(passphrase)}) as fb, \
             mock.patch.object(de, "unlock", side_effect=unlock) as ul, \
             mock.patch.object(de, "secure_boot", return_value="off"):
            rc = de.main(r)
        return rc, r, ws, keep, fb, ul

    def test_ext4_boxes_are_left_alone(self):
        rc, r, ws, keep, fb, ul = self.run_main("ext4", False)
        self.assertEqual(rc, 0)
        fb.assert_not_called(); ul.assert_not_called(); keep.assert_not_called()
        self.assertEqual(ws.call_args.kwargs["state"], "plain")

    def test_unknown_data_is_never_formatted(self):
        for sig, zero in (("", False), ("xfs", True), ("ntfs", False)):
            rc, r, ws, keep, fb, ul = self.run_main(sig, zero)
            fb.assert_not_called(); ul.assert_not_called(); self.plain.assert_not_called()
            self.assertEqual(ws.call_args.kwargs["state"], "unknown")

    def test_a_plain_btrfs_box_is_left_alone(self):
        rc, r, ws, keep, fb, ul = self.run_main("btrfs", False)
        fb.assert_not_called(); ul.assert_not_called(); self.plain.assert_not_called()
        self.assertEqual(ws.call_args.kwargs["state"], "plain")

    def test_blank_with_a_tpm_is_encrypted_and_the_key_is_kept_in_ram(self):
        rc, r, ws, keep, fb, ul = self.run_main("", True, tpm=True)
        fb.assert_called_once()
        self.assertTrue(fb.call_args.args[1])
        self.assertIsNone(fb.call_args.kwargs.get("passphrase"))
        keep.assert_called_once_with(RECOVERY)
        self.plain.assert_not_called(); self.ask.assert_not_called()
        self.assertEqual(ws.call_args.kwargs["state"], "encrypted")
        self.assertEqual(ws.call_args.kwargs["fs"], "btrfs")

    def test_first_boot_shows_the_key_on_the_screen_and_never_on_serial_the_journal_or_say(self):
        """#1118: on a box with a screen and a serial console (console=tty0 console=ttyS0), the key reaches /dev/tty0 only.
        Before the fix it went through say() to every console, the serial port included."""
        sent = []
        with mock.patch.object(de, "console_devices", return_value=["/dev/tty0", "/dev/ttyS0"]), \
                mock.patch.object(de, "to_consoles", side_effect=lambda line, devices=None, fallback=True:
                                  sent.append((line, devices, fallback)) or len(devices or [])), \
                mock.patch("builtins.print") as pr:
            rc, r, ws, keep, fb, ul = self.run_main("", True, tpm=True, cmdline="quiet console=tty0 console=ttyS0,115200")
        keyed = [(d, f) for line, d, f in sent if RECOVERY in line]
        self.assertEqual(keyed, [(["/dev/tty0"], False)])                       # once, the screen, no /dev/console
        self.assertFalse([c for c in self.said.call_args_list if RECOVERY in repr(c)])   # say() feeds serial + journal
        self.assertFalse([c for c in pr.call_args_list if RECOVERY in repr(c)])
        self.assertTrue([c for c in self.said.call_args_list if "recovery key made" in repr(c)])
        keep.assert_called_once_with(RECOVERY)                                  # the recovery kit can still read it
        self.assertEqual(rc, 0)
        sent.clear()
        with mock.patch.object(de, "console_devices", return_value=["/dev/tty0", "/dev/ttyS0"]), \
                mock.patch.object(de, "to_consoles", side_effect=lambda line, devices=None, fallback=True:
                                  sent.append((line, devices, fallback)) or len(devices or [])):
            self.run_main("", True, tpm=True, cmdline="console=ttyS0 onemind.recovery_key=serial")
        self.assertEqual([d for line, d, f in sent if RECOVERY in line], [["/dev/tty0", "/dev/ttyS0"]])   # opted in

    def test_blank_without_a_tpm_stays_unencrypted(self):
        rc, r, ws, keep, fb, ul = self.run_main("", True, tpm=False)
        self.plain.assert_called_once()
        fb.assert_not_called(); keep.assert_not_called(); self.ask.assert_not_called()
        self.assertEqual(ws.call_args.kwargs["state"], "plain")
        self.assertEqual(ws.call_args.kwargs["fs"], "btrfs")

    def test_blank_on_a_tpm_box_whose_tpm_device_is_missing_is_encrypted_with_the_recovery_key_never_plain(self):
        # The firmware announces a TPM (ACPI TPM2 table) but the driver has not made /dev/tpmrm0: before #152 this
        # was LUKS + recovery key, and it must stay encrypted (a plain btrfs would be left alone for good).
        rc, r, ws, keep, fb, ul = self.run_main("", True, tpm=False, firmware_tpm=True)
        self.plain.assert_not_called(); self.ask.assert_not_called()
        fb.assert_called_once()
        self.assertFalse(fb.call_args.args[1])                    # no TPM enrolment: the device is not there
        self.assertIsNone(fb.call_args.kwargs.get("passphrase"))
        keep.assert_called_once_with(RECOVERY)
        self.assertEqual(ws.call_args.kwargs["state"], "encrypted")
        self.assertEqual(ws.call_args.kwargs["unlock"], "recovery-key")
        self.assertEqual(rc, 0)

    def test_blank_with_a_tpm2_event_log_but_no_tpm_device_is_encrypted_with_the_recovery_key(self):
        rc, r, ws, keep, fb, ul = self.run_main("", True, tpm=False, event_log="2")
        self.plain.assert_not_called(); self.ask.assert_not_called()
        fb.assert_called_once()
        self.assertFalse(fb.call_args.args[1])
        keep.assert_called_once_with(RECOVERY)
        self.assertEqual(ws.call_args.kwargs["state"], "encrypted")
        self.assertEqual(ws.call_args.kwargs["unlock"], "recovery-key")

    def test_blank_on_a_tpm_1_2_box_stays_unencrypted_with_no_key_to_type(self):
        # An older office PC with a TPM 1.2: the kernel makes the event log, but there is no /dev/tpmrm0 and never
        # will be. The founder's rule: no usable TPM means plain unless the owner asks, so it comes back by itself.
        rc, r, ws, keep, fb, ul = self.run_main("", True, tpm=False, event_log="1")
        self.plain.assert_called_once()
        fb.assert_not_called(); keep.assert_not_called(); self.ask.assert_not_called()
        self.assertEqual(ws.call_args.kwargs["state"], "plain")
        self.assertEqual(ws.call_args.kwargs["fs"], "btrfs")
        self.assertEqual(rc, 0)

    def test_a_tpm_1_2_box_can_still_opt_in_to_a_passphrase(self):
        rc, r, ws, keep, fb, ul = self.run_main("", True, tpm=False, event_log="1",
                                                cmdline="onemind.data_encrypt=passphrase")
        self.ask.assert_called_once(); self.plain.assert_not_called()
        self.assertEqual(fb.call_args.kwargs["passphrase"], PASSPHRASE)
        self.assertEqual(ws.call_args.kwargs["unlock"], "passphrase")

    def test_blank_without_a_tpm_but_opted_in_asks_for_a_passphrase(self):
        rc, r, ws, keep, fb, ul = self.run_main("", True, tpm=False, cmdline="onemind.data_encrypt=passphrase")
        self.ask.assert_called_once()
        fb.assert_called_once()
        self.assertFalse(fb.call_args.args[1])
        self.assertEqual(fb.call_args.kwargs["passphrase"], PASSPHRASE)
        self.plain.assert_not_called()
        keep.assert_called_once_with(RECOVERY)
        self.assertEqual(ws.call_args.kwargs["unlock"], "passphrase")
        self.assertNotIn(PASSPHRASE, repr(ws.call_args))

    def test_opted_in_but_no_passphrase_chosen_formats_nothing(self):
        rc, r, ws, keep, fb, ul = self.run_main("", True, tpm=False, cmdline="onemind.data_encrypt=passphrase", pw=None)
        fb.assert_not_called(); self.plain.assert_not_called(); keep.assert_not_called()
        self.assertEqual(rc, 0)
        self.assertEqual(ws.call_args.kwargs["state"], "blank")

    def test_luks_is_unlocked_and_a_failure_is_reported_not_raised(self):
        rc, r, ws, keep, fb, ul = self.run_main("crypto_LUKS", False, tpm=True)
        ul.assert_called_once(); fb.assert_not_called()
        rc, r, ws, keep, fb, ul = self.run_main("crypto_LUKS", False, tpm=False)
        self.assertEqual(rc, 0)
        self.assertEqual(ws.call_args.kwargs["state"], "locked")

    def test_every_unlock_records_the_secure_boot_state_and_whether_the_tpm_is_sealed(self):
        """The gateway turns these facts into the plain sentence on the security screen (rv7 OS-05)."""
        cases = ((dict(tpm=True), True, None),
                 (dict(tpm=True, unlocked="recovery-key", reseal={"ok": True, "at": "T"}), True, "T"),
                 (dict(tpm=True, unlocked="recovery-key", reseal={"ok": False, "at": "T"}), False, None),
                 (dict(tpm=True, unlocked="recovery-key", reseal=None), False, None))
        for kw, sealed, at in cases:
            with self.subTest(**{k: str(v) for k, v in kw.items()}):
                ws = self.run_main("crypto_LUKS", False, **kw)[2]
                got = ws.call_args.kwargs
                self.assertEqual((got["state"], got["sealed"], got["secure_boot"], got.get("resealed_at")),
                                 ("encrypted", sealed, "off", at))
        ws = self.run_main("", True, tpm=True)[2]
        self.assertEqual((ws.call_args.kwargs["sealed"], ws.call_args.kwargs["secure_boot"]), (True, "off"))

    def test_safe_main_never_fails_the_boot(self):
        with mock.patch.object(de, "main", side_effect=OSError("disk gone")), mock.patch.object(de, "say"):
            self.assertEqual(de.safe_main(), 0)

    def test_the_recovery_key_is_never_printed_to_the_journal(self):
        said = []
        with mock.patch.object(de, "print", create=True) as pr, mock.patch("builtins.open", mock.mock_open()):
            de.say("RECOVERY KEY: " + RECOVERY, journal=False)
            pr.assert_not_called()

    def test_an_armed_factory_reset_leaves_the_data_disk_alone(self):
        """The wipe unit runs after this one and erases the disk: a LUKS disk must not be unlocked (a passphrase box
        would be asked for the passphrase of data being erased), and a blank one is formatted only on the restart."""
        for sig, zero in (("crypto_LUKS", False), ("", True), ("btrfs", False)):
            with mock.patch.object(de, "reset_armed", return_value=True):
                rc, r, ws, keep, fb, ul = self.run_main(sig, zero, tpm=True)
            self.assertEqual(rc, 0)
            fb.assert_not_called(); ul.assert_not_called(); self.plain.assert_not_called(); keep.assert_not_called()
            self.assertEqual(ws.call_args.kwargs["state"], "reset-pending")



class RecoveryKit(unittest.TestCase):
    def test_handoff_stays_root_only_and_does_not_follow_links(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "unrelated"
            target.write_text("untouched")
            key = Path(directory) / "data-recovery-key"
            key.symlink_to(target)
            with mock.patch.multiple(de, RUN=directory, RECOVERY_FILE=str(key)):
                de.keep_recovery_key(RECOVERY)
            self.assertEqual(target.read_text(), "untouched")
            self.assertFalse(key.is_symlink())
            self.assertEqual(key.stat().st_uid, os.geteuid())
            self.assertEqual(key.stat().st_mode & 0o777, 0o600)
            self.assertEqual(key.read_text(), RECOVERY + "\n")
            self.assertCountEqual(Path(directory).iterdir(), [target, key])

    def test_lost_ram_handoff_is_recovered_using_existing_disk_unlock(self):
        actual_exists = os.path.exists
        for tpm, secret in ((True, None), (False, PASSPHRASE), (False, RECOVERY)):
            with self.subTest(tpm=tpm, passphrase=secret == PASSPHRASE), tempfile.TemporaryDirectory() as directory:
                key = Path(directory) / "data-recovery-key"
                runner = FakeRunner()
                answers = {"uuid": "CRYPT-LUKS2-test", "name": "onemind-data"}
                prompt = mock.Mock(return_value=secret)
                with mock.patch.multiple(de, RUN=directory, RECOVERY_FILE=str(key)), \
                     mock.patch.object(de.os, "geteuid", return_value=0), \
                     mock.patch.object(de.sys.stdin, "isatty", return_value=True), \
                     mock.patch.object(de.os.path, "exists", side_effect=lambda p: tpm if p == de.TPM_DEV
                                       else actual_exists(p)), \
                     mock.patch.object(de.os.path, "realpath", return_value="/dev/dm-0"), \
                     mock.patch.object(de, "read_sysfs", side_effect=lambda p: answers.get(p.split("/")[-1])), \
                     mock.patch.object(de.os, "listdir", return_value=["test-partition"]), \
                     mock.patch("builtins.print") as printed:
                    self.assertEqual(de.recover_kit(runner=runner, prompt=prompt), 0)
                self.assertEqual(key.read_text().strip(), RECOVERY)
                self.assertEqual(key.stat().st_mode & 0o777, 0o600)
                self.assertEqual(runner.lines()[-1], "systemctl restart onemind-gateway.service")
                if tpm:
                    self.assertIn("--unlock-tpm2-device=auto --recovery-key /dev/test-partition", runner.lines()[0])
                    prompt.assert_not_called()
                else:
                    method = "--unlock-key-file=/dev/stdin" if secret == PASSPHRASE else "--test-passphrase --key-file -"
                    self.assertIn(method + (" --recovery-key" if secret == PASSPHRASE else "") + " /dev/test-partition",
                                  runner.lines()[0])
                    self.assertEqual(runner.calls[0][1], secret)
                    prompt.assert_called_once()
                for secret in (RECOVERY, PASSPHRASE):
                    self.assertNotIn(secret, repr(printed.call_args_list))
                    self.assertNotIn(secret, repr(runner.lines()))


class HeaderDisk(FakeRunner):
    """A LUKS2 header as luksDump --dump-json-metadata shows it: enrolling a recovery key takes the lowest free slot,
    --wipe-slot removes slots, token import records the handoff token."""
    def __init__(self, slots=("0", "1"), handoff=None, **kw):
        super().__init__(**kw)
        self.slots, self.tokens = set(slots), {"0": {"type": "systemd-tpm2", "keyslots": ["1"]}}
        if handoff is not None:
            self.tokens["31"] = {"type": "onemind-kit-handoff", "keyslots": [], "onemind_slots": list(handoff)}

    def __call__(self, cmd, input=None, check=True):
        r = super().__call__(cmd, input=input, check=check)
        line = " ".join(cmd)
        if "--dump-json-metadata" in cmd:
            return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(
                {"keyslots": {k: {"type": "luks2"} for k in self.slots}, "tokens": self.tokens}), stderr="")
        if r.returncode == 0 and "--recovery-key" in line:
            self.slots.add(next(str(i) for i in range(32) if str(i) not in self.slots))
        if r.returncode == 0 and "--wipe-slot=" in line:
            self.slots -= set(line.split("--wipe-slot=")[1].split()[0].split(","))
        if r.returncode == 0 and cmd[:3] == ["cryptsetup", "token", "import"]:
            self.tokens[cmd[cmd.index("--token-id") + 1]] = json.loads(input)
        return r


class KitHandoff(unittest.TestCase):
    """#2341: a hub restarted before its first owner finished setup gets the disk recovery key for the kit back."""
    ENROLL = "systemd-cryptenroll --unlock-tpm2-device=auto --recovery-key /dev/nvme0n1p7"
    RESTART = "systemctl --no-block restart onemind-gateway.service"

    def handoff(self, setup="pending", disk=None, key_text=None, tpm=True, runner=None, serves=True):
        disk = {"state": "encrypted", "unlock": "tpm2", "tpm2": True} if disk is None else disk
        runner = runner or HeaderDisk()
        answers = list(setup) if isinstance(setup, (list, tuple)) else [setup, setup]
        asked = []

        def state_of(**kw):
            asked.append(kw)
            return answers.pop(0) if answers else None
        actual_exists = os.path.exists
        with tempfile.TemporaryDirectory() as d:
            key, state = Path(d) / "data-recovery-key", Path(d) / "data-crypt.json"
            if disk is not False:
                state.write_text(json.dumps(disk))
            if key_text is not None:
                key.write_text(key_text)
            with mock.patch.multiple(de, RUN=d, RECOVERY_FILE=str(key), STATE=str(state)), \
                 mock.patch.object(de.os.path, "exists", side_effect=lambda p: tpm if p == de.TPM_DEV
                                   else actual_exists(p)), \
                 mock.patch.object(de, "luks_member", return_value="/dev/nvme0n1p7"), \
                 mock.patch("builtins.print") as printed:
                self.assertEqual(de.kit_handoff(runner=runner, state_of=state_of, serves=lambda: serves), 0)
            made = key.read_text() if key.exists() else None
            mode = key.stat().st_mode & 0o777 if key.exists() else None
        return runner, made, mode, asked, repr(printed.call_args_list)

    def changes(self, runner):
        return [l for l in runner.lines() if "--dump-json-metadata" not in l]

    def test_unfinished_setup_gets_a_new_key_from_the_tpm_and_the_gateway_restarts(self):
        for setup in ("unclaimed", "pending"):
            with self.subTest(setup=setup):
                runner, made, mode, asked, logged = self.handoff(setup=setup)
                self.assertEqual(self.changes(runner), [
                    self.ENROLL, "cryptsetup token import --token-id 31 --token-replace /dev/nvme0n1p7", self.RESTART])
                self.assertEqual(made, RECOVERY + "\n")
                self.assertEqual(mode, 0o600)
                self.assertEqual(runner.tokens["31"], {"type": "onemind-kit-handoff", "keyslots": [], "onemind_slots": ["2"]})
                self.assertEqual(asked, [{}, {"wait": 0}])      # asked again, without waiting, after the key was made
                # the key goes to the RAM file only: never a command line, stdin or the journal
                self.assertNotIn(RECOVERY, repr(runner.calls))
                self.assertNotIn(RECOVERY, logged)

    def test_restarts_before_setup_keep_one_handoff_slot_and_the_first_boot_slot(self):
        runner = HeaderDisk(slots=("0", "1"))
        for _ in range(40):                     # more restarts than LUKS2 has slots
            self.handoff(runner=runner)
        # first-boot recovery 0 and TPM 1 stay; of the handoff slots only the latest is left (it alternates 2, 3)
        latest = runner.tokens["31"]["onemind_slots"]
        self.assertEqual(latest, ["3"])
        self.assertEqual(runner.slots, {"0", "1", "3"})
        wipes = [l for l in runner.lines() if "--wipe-slot=" in l]
        self.assertEqual(len(wipes), 39)
        self.assertTrue(all(l == "systemd-cryptenroll --unlock-tpm2-device=auto --wipe-slot=2 /dev/nvme0n1p7"
                            or l == "systemd-cryptenroll --unlock-tpm2-device=auto --wipe-slot=3 /dev/nvme0n1p7"
                            for l in wipes), wipes)
        self.assertFalse(any("--wipe-slot=0" in l or "--wipe-slot=1" in l for l in wipes))

    def test_a_handoff_slot_the_header_no_longer_has_is_not_wiped(self):
        runner, made, _, _, _ = self.handoff(runner=HeaderDisk(slots=("0", "1"), handoff=["7"]))
        self.assertFalse(any("--wipe-slot=" in l for l in runner.lines()))
        self.assertEqual(made, RECOVERY + "\n")

    def test_setup_finishing_meanwhile_wipes_the_new_slot_and_hands_off_nothing(self):
        for second in ("ready", None):
            with self.subTest(second=second):
                runner, made, _, _, logged = self.handoff(setup=["pending", second])
                self.assertEqual(self.changes(runner), [
                    self.ENROLL, "systemd-cryptenroll --unlock-tpm2-device=auto --wipe-slot=2 /dev/nvme0n1p7"])
                self.assertIsNone(made)
                self.assertEqual(runner.slots, {"0", "1"})
                self.assertNotIn("31", runner.tokens)

    def test_an_answer_not_from_the_gateway_makes_nothing(self):
        runner, made, _, _, _ = self.handoff(serves=False)
        self.assertEqual((self.changes(runner), made), ([], None))

    def test_after_setup_or_without_an_answer_nothing_changes(self):
        for setup in ("ready", None):
            with self.subTest(setup=setup):
                runner, made, _, asked, _ = self.handoff(setup=setup)
                self.assertEqual(runner.calls, [])
                self.assertIsNone(made)
                self.assertEqual(asked, [{}])

    def test_the_first_boot_handoff_is_left_alone(self):
        runner, made, _, asked, _ = self.handoff(key_text=RECOVERY + "\n")
        self.assertEqual((runner.calls, asked, made), ([], [], RECOVERY + "\n"))

    def test_an_emptied_handoff_still_counts_as_lost(self):
        # the gateway empties the file when setup finishes; only the gateway's answer decides
        runner, made, _, _, _ = self.handoff(setup="ready", key_text="")
        self.assertEqual((runner.calls, made), ([], ""))
        runner, made, _, _, _ = self.handoff(setup="pending", key_text="")
        self.assertEqual(made, RECOVERY + "\n")

    def test_only_a_disk_the_tpm_opened(self):
        for disk, tpm in (({"state": "plain", "fs": "btrfs"}, True), ({"state": "locked"}, True),
                          ({"state": "encrypted", "unlock": "recovery-key"}, True),
                          ({"state": "encrypted", "unlock": "passphrase"}, False),
                          ({"state": "encrypted", "unlock": "tpm2"}, False), (False, True), ([], True)):
            with self.subTest(disk=disk, tpm=tpm):
                runner, made, _, asked, _ = self.handoff(disk=disk, tpm=tpm)
                self.assertEqual((runner.calls, made, asked), ([], None, []))

    def test_a_refused_enrollment_hands_off_nothing(self):
        runner, made, _, _, _ = self.handoff(runner=HeaderDisk(fail="systemd-cryptenroll"))
        self.assertEqual(self.changes(runner), [self.ENROLL])
        self.assertIsNone(made)
        runner, made, _, _, _ = self.handoff(runner=HeaderDisk(enroll_out="no key here"))
        self.assertNotIn(self.RESTART, runner.lines())
        self.assertIsNone(made)

    def test_an_unreadable_header_makes_nothing(self):
        runner, made, _, _, _ = self.handoff(runner=FakeRunner())   # luksDump prints nothing
        self.assertEqual((self.changes(runner), made), ([], None))

    def test_the_unit_entry_point_logs_a_crash_and_succeeds(self):
        def boom():
            raise RuntimeError("header went away " + RECOVERY[:3])
        with mock.patch("builtins.print") as printed:
            self.assertEqual(de.kit_handoff_main(boom), 0)
        self.assertIn("kit handoff failed (RuntimeError)", repr(printed.call_args_list))
        with mock.patch("builtins.print"):
            self.assertEqual(de.kit_handoff_main(lambda: 0), 0)

    def test_gateway_serves_checks_the_listener_belongs_to_the_gateway(self):
        tcp = ("  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode\n"
               "   0: 0100007F:1F90 00000000:0000 0A 00000000:00000000 00:00000000 00000000   998        0 4242\n"
               "   1: 0100007F:0050 00000000:0000 0A 00000000:00000000 00:00000000 00000000   998        0 5151\n")

        def show(pid):
            return lambda cmd, input=None, check=True: subprocess.CompletedProcess(cmd, 0, stdout=f"{pid}\n", stderr="")
        with tempfile.TemporaryDirectory() as proc:
            os.makedirs(f"{proc}/net")
            Path(proc, "net", "tcp").write_text(tcp)
            os.makedirs(f"{proc}/77/fd")
            os.symlink("socket:[4242]", f"{proc}/77/fd/5")
            os.makedirs(f"{proc}/88/fd")
            os.symlink("socket:[5151]", f"{proc}/88/fd/5")
            self.assertTrue(de.gateway_serves(runner=show(77), proc=proc))
            self.assertFalse(de.gateway_serves(runner=show(88), proc=proc))   # another process holds :8080's twin
            self.assertFalse(de.gateway_serves(runner=show(0), proc=proc))    # the gateway is not running
            self.assertFalse(de.gateway_serves(runner=show("x"), proc=proc))
            self.assertFalse(de.gateway_serves(runner=show(99), proc=proc))   # no such process

    def test_setup_state_reads_the_gateway_and_waits_for_it(self):
        class Reply:
            def __init__(self, body):
                self.body = body

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self, n):
                return self.body

        urls, replies = [], [OSError("refused"), OSError("refused"), Reply(b'{"state": "pending", "screen": true}')]

        def opener(url, timeout):
            urls.append(url)
            r = replies.pop(0)
            if isinstance(r, Exception):
                raise r
            return r
        slept = []
        self.assertEqual(de.setup_state(opener=opener, sleep=slept.append, wait=60), "pending")
        self.assertEqual(urls, ["http://127.0.0.1:8080/v1/auth/setup/status"] * 3)
        self.assertEqual(slept, [3, 3])
        for body in (b'{"state": "owned"}', b"not json", b"[1]"):
            with self.subTest(body=body):
                self.assertIsNone(de.setup_state(opener=lambda u, timeout, b=body: Reply(b), sleep=slept.append, wait=0))

        def down(url, timeout):
            raise OSError("refused")
        self.assertIsNone(de.setup_state(opener=down, sleep=lambda s: None, wait=0))

    def test_unit_is_pulled_in_by_the_gateway_on_a_hub_only_and_never_fails_the_boot(self):
        units = Path(ROOT, "os/rootfs/layers/onemind/usr/lib/systemd/system")
        u = (units / "onemind-data-kit-handoff.service").read_text()
        self.assertRegex(u, r"(?m)^ExecStart=-/usr/lib/onemind/data-encrypt kit-handoff$")
        # libcryptsetup encrypts the new keyslot through the kernel crypto API (AF_ALG): without it enrolment fails
        self.assertRegex(u, r"(?m)^RestrictAddressFamilies=.*\bAF_ALG\b")
        self.assertRegex(u, r"(?m)^After=onemind-gateway\.service onemind-data-encrypt\.service$")
        self.assertRegex(u, r"(?m)^RemainAfterExit=yes$")          # the restart it causes does not run it again
        self.assertIn("ConditionPathExists=/data/onemind/etc/gateway.env", u)
        self.assertNotRegex(u, r"(?m)^(Requires|BindsTo|WantedBy)=")
        self.assertRegex((units / "onemind-gateway.service").read_text(),
                         r"(?m)^Wants=onemind-data-kit-handoff\.service$")
        self.assertIn('sys.argv[1:] == ["kit-handoff"]', rd("os/rootfs/layers/base/usr/lib/onemind/data_encrypt.py"))


class Wiring(unittest.TestCase):
    def test_gateway_alone_gets_the_open_disk_key_descriptor(self):
        units = Path(ROOT, "os/rootfs/layers/onemind/usr/lib/systemd/system")
        gateway = units / "onemind-gateway.service"
        handoff = "OpenFile=/run/onemind/data-recovery-key:data-recovery-key:graceful"
        self.assertIn(handoff, gateway.read_text())
        self.assertIn("ONEMIND_IDENTITY_RECOVERY_DISK_STATE_FILE=/run/onemind/data-crypt.json", gateway.read_text())
        self.assertNotIn("gateway-recovery-key", gateway.read_text())
        for unit in units.glob("*.service"):
            if unit != gateway:
                self.assertNotIn("/run/onemind/data-recovery-key", unit.read_text())

    def test_unit_runs_before_any_mount_and_a_locked_disk_is_not_a_failed_unit(self):
        u = rd("os/rootfs/layers/base/usr/lib/systemd/system/onemind-data-encrypt.service")
        self.assertIn("Before=local-fs-pre.target", u)
        self.assertIn("DefaultDependencies=no", u)
        self.assertRegex(u, r"(?m)^ExecStart=-/usr/lib/onemind/data-encrypt$")
        self.assertIn("TimeoutStartSec=infinity", u)         # a person may take a while to find the key
        # A TPM whose driver probes late must not look like "no TPM": wait for systemd-tpm2-generator's target.
        self.assertRegex(u, r"(?m)^After=tpm2\.target$")
        self.assertRegex(u, r"(?m)^Wants=tpm2\.target$")
        self.assertNotIn("Requires=", u)

    def test_enabled_by_symlink_and_the_script_is_executable_and_uses_the_gateway_python(self):
        link = os.path.join(BASE, "systemd", "system", "sysinit.target.wants", "onemind-data-encrypt.service")
        self.assertEqual(os.readlink(link), "../onemind-data-encrypt.service")
        self.assertTrue(os.access(os.path.join(BASE, "onemind", "data-encrypt"), os.X_OK))
        self.assertIn("/usr/lib/onemind/gateway/venv/bin/python3 -I /usr/lib/onemind/data_encrypt.py",
                      rd("os/rootfs/layers/base/usr/lib/onemind/data-encrypt"))

    def test_the_unlocked_volume_takes_over_the_name_fstab_uses(self):
        rule = rd("os/rootfs/layers/base/usr/lib/udev/rules.d/70-onemind-data-crypt.rules")
        self.assertIn('SYMLINK+="disk/by-partlabel/onemind-data"', rule)
        self.assertIn("link_priority=100", rule)
        self.assertIn("PARTLABEL=onemind-data", rd("os/rootfs/layers/base/etc/fstab"))   # unchanged: legacy boxes still mount

    def test_data_mounts_whatever_filesystem_the_partition_holds(self):
        """ext4 on boxes installed before #152, btrfs (its default subvolume @) on new ones: one fstab line for both."""
        line = next(l for l in rd("os/rootfs/layers/base/etc/fstab").splitlines() if l.startswith("PARTLABEL=onemind-data"))
        self.assertEqual(line.split()[1:3], ["/data", "auto"])
        self.assertNotIn("subvol", line)                              # ext4 would refuse the option

    def test_storage_is_its_own_mount_unit_that_only_a_btrfs_box_runs(self):
        """@storage is mounted by a unit, not an fstab line: ext4 would refuse subvol=, and a failed mount must not fail
        local-fs.target. The unit is skipped unless data_encrypt.py made its mount point inside @."""
        unit = rd("os/rootfs/layers/base/usr/lib/systemd/system/data-storage.mount")
        self.assertIn("Where=/data/storage", unit)
        self.assertIn("subvol=@storage", unit)
        self.assertIn("ConditionPathExists=/data/storage", unit)
        self.assertIn("After=data.mount", unit)
        self.assertIn("ConditionPathIsMountPoint=/data", unit)
        self.assertNotRegex(unit, r"(?m)^(RequiresMountsFor|Requires|BindsTo)=")   # a missing disk skips it, never fails it
        self.assertIn("WantedBy=local-fs.target", unit)
        self.assertNotIn("RequiredBy", unit)
        link = os.path.join(ROOT, "os/rootfs/layers/base/usr/lib/systemd/system/local-fs.target.wants/data-storage.mount")
        self.assertEqual(os.readlink(link), "../data-storage.mount")
        fstab_lines = [l for l in rd("os/rootfs/layers/base/etc/fstab").splitlines() if not l.lstrip().startswith("#")]
        self.assertFalse(any("/data/storage" in l for l in fstab_lines))
        # nothing but data_encrypt.py makes /data/storage, so an ext4 box never gets the mount
        self.assertNotIn("/data/storage", rd("os/rootfs/layers/base/usr/lib/systemd/system/onemind-data-layout.service"))

    def test_packages_for_every_tool_it_runs_are_in_the_debian_list(self):
        words = {w for line in rd("os/rootfs/packages/debian-common.txt").splitlines() for w in line.split("#")[0].split()}
        for pkg in ("cryptsetup-bin", "systemd-cryptsetup", "btrfs-progs", "util-linux",
                    "libtss2-esys-3.0.2-0t64", "libtss2-rc0t64", "libtss2-mu-4.0.1-0t64", "libtss2-tcti-device0t64"):
            self.assertIn(pkg, words)
        src = rd("os/rootfs/layers/base/usr/lib/onemind/data_encrypt.py")
        for tool in ("cryptsetup", "mkfs.btrfs", "btrfs", "mount", "umount", "wipefs", "blkid", "udevadm",
                     "systemd-cryptenroll", "systemd-ask-password"):
            self.assertIn(f'"{tool}"', src)
        self.assertNotIn('"mkfs.ext4"', src)

    def test_the_grow_service_knows_the_encrypted_volume(self):
        """It used to skip an encrypted volume ("not grown yet"); now it grows partition, LUKS2 and btrfs (E7)."""
        src = rd("os/rootfs/layers/base/usr/lib/onemind/data_extend.py")
        self.assertIn('startswith("dm-")', src)
        self.assertIn('"cryptsetup", "resize"', src)
        self.assertNotIn("not grown yet", src)

    def test_tools_image_has_swtpm_for_the_battery(self):
        self.assertRegex(rd("os/rootfs/Containerfile"), r"qemu-system-x86[^\n]*swtpm")


class Assembler(unittest.TestCase):
    def test_layout_accepts_ext4_and_luks2_only(self):
        import assemble
        lay = assemble.load_yaml(os.path.join(ROOT, "os", "boards", "x86_64-efi", "layout.yaml"))
        for fs, ok in (("ext4", True), ("luks2", True), ("btrfs", False)):
            l = copy.deepcopy(lay)
            l["partitions"][-1]["fs"] = fs
            if ok:
                assemble.validate_layout(l)
            else:
                with self.assertRaises(AssertionError):
                    assemble.validate_layout(l)

    def test_x86_64_efi_and_cloud_proxmox_ship_the_data_partition_blank_and_the_rest_stay_ext4(self):
        """D-020: the boards of plan PR 5 ship it blank (the box makes LUKS2 + btrfs, or plain btrfs without a TPM);
        every other board keeps ext4 until its own change, and only those two carry OneMind's own type GUID."""
        import yaml
        boards = os.path.join(ROOT, "os", "boards")
        blank = {"x86_64-efi", "x86_64-efi-nvidia", "cloud-proxmox"}   # nvidia is x86_64-efi with a GPU: the same layout
        seen = set()
        for b in sorted(os.listdir(boards)):
            f = os.path.join(boards, b, "layout.yaml")
            if os.path.exists(f):
                for p in yaml.safe_load(open(f))["partitions"]:
                    if p.get("label") != "onemind-data":
                        continue
                    seen.add(b)
                    self.assertEqual(p.get("fs", "ext4"), "luks2" if b in blank else "ext4", b)
                    self.assertEqual(p["type"], "data" if b in blank else p["type"], b)
                    if b not in blank:
                        self.assertNotEqual(p["type"], "data", b)
        self.assertTrue(blank <= seen)

    def test_the_data_partition_has_its_own_type_guid_not_the_generic_linux_one(self):
        import assemble, uuid
        self.assertNotEqual(assemble.GPT_TYPES["data"].upper(), "0FC63DAF-8483-4772-8E79-3D69D8477DE4")
        self.assertNotEqual(assemble.GPT_TYPES["data"], assemble.GPT_TYPES["linux"])
        self.assertEqual(assemble.GPT_TYPES["data"], str(uuid.uuid5(assemble.PU_NS, "onemind-data-partition-type")))
        # not a Discoverable Partitions Spec type: systemd-gpt-auto-generator must not mount it by itself
        dps = {"3b8f8425-20e0-4f3b-907f-1a25a76f98e8",   # /srv
               "773f91ef-66d4-49b5-bd83-d683bf40ad16",   # /var/tmp
               "4d21b016-b534-45c2-a9fb-5c16e091fd2d",   # /var
               "933ac7e1-2eb4-4f13-b844-0e14e2aef915",   # /home
               "0fc63daf-8483-4772-8e79-3d69d8477de4"}   # generic Linux data
        self.assertNotIn(assemble.GPT_TYPES["data"].lower(), dps)

    def test_sgdisk_accepts_the_guid_and_the_layout_validates(self):
        import assemble
        lay = assemble.load_board("x86_64-efi")["layout_data"]
        self.assertEqual(assemble.part(lay, "onemind-data")["type"], "data")
        self.assertEqual(assemble.part(lay, "onemind-data")["fs"], "luks2")

    def test_the_criteria_file_matches_its_preregistered_hash(self):
        want = [l.split()[0] for l in rd("test/qemu/PREREGISTRATION.sha256").splitlines() if "CRITERIA-DATAENC.md" in l]
        self.assertTrue(want)
        have = hashlib.sha256(open(os.path.join(ROOT, "test", "qemu", "CRITERIA-DATAENC.md"), "rb").read()).hexdigest()
        self.assertEqual(have, want[-1])          # append-only log: the newest line is the file as it is now

    def test_the_reset_criteria_are_preregistered_and_the_harness_runs_them(self):
        h = hashlib.sha256(open(os.path.join(ROOT, "test", "qemu", "CRITERIA-DATARESET.md"), "rb").read()).hexdigest()
        self.assertIn(f"{h}  CRITERIA-DATARESET.md", rd("test/qemu/PREREGISTRATION.sha256"))
        harness = rd("test/qemu/dataenc.py")
        self.assertIn("reset_tests(a, logf)", harness)
        for tid in ("R1", "R2"):
            self.assertIn(f'record("{tid}"', harness)


class SecretsSerialOptIn(unittest.TestCase):
    """The recovery key follows the owner token's serial rule (PR #1612): the onemind.secrets-serial credential or
    `secrets_serial = yes` in onemind.conf also opt in, beside the kernel word onemind.recovery_key=serial."""
    NAMES = ["tty0", "ttyS0", "hvc0"]

    def cred(self, value):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        path = os.path.join(tmp, "onemind.secrets-serial")
        if value is not None:
            with open(path, "w") as f:
                f.write(value)
        return mock.patch.object(de, "SECRETS_SERIAL_CREDENTIAL", path)

    def test_no_credential_or_a_no_keeps_the_key_off_the_serial_port(self):
        for value in (None, "no\n", "", "yess"):
            with self.cred(value):
                self.assertFalse(de.credential_opted_in())
                self.assertEqual(de.key_terminals(self.NAMES, "console=ttyS0"), ["/dev/tty0"])

    def test_the_credential_opts_the_serial_port_in(self):
        for value in ("yes\n", "YES", "true", "1", "on"):
            with self.cred(value):
                self.assertTrue(de.credential_opted_in())
                self.assertEqual(de.key_terminals(self.NAMES, "console=ttyS0"), ["/dev/tty0", "/dev/ttyS0"])  # never hvc0

    def test_an_explicit_answer_wins_over_the_credential_but_never_over_the_kernel_word(self):
        with self.cred("yes"):
            self.assertEqual(de.key_terminals(self.NAMES, "quiet", opted_in=False), ["/dev/tty0"])
        with self.cred(None):
            self.assertEqual(de.key_terminals(self.NAMES, "quiet", opted_in=True), ["/dev/tty0", "/dev/ttyS0"])
            self.assertEqual(de.key_terminals(self.NAMES, "onemind.recovery_key=serial", opted_in=False),
                             ["/dev/tty0", "/dev/ttyS0"])

    def test_onemind_conf_uses_first_boots_syntax(self):
        self.assertTrue(de.conf_opted_in("role = hub\nsecrets_serial = yes\n"))
        self.assertTrue(de.conf_opted_in("Secrets-Serial='on'  # my own cable"))
        for text in ("", "role = hub", "secrets_serial = no", "# secrets_serial = yes", "secrets_serial yes",
                     "secrets_serial = yesplease"):
            self.assertFalse(de.conf_opted_in(text), text)

    def esp(self, conf, mount_rc=0):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        node, probe = os.path.join(tmp, "esp-node"), os.path.join(tmp, "probe")
        open(node, "w").close()
        calls = []

        def runner(cmd, input=None, check=True):
            calls.append(cmd)
            if cmd[0] == "mount" and mount_rc == 0 and conf is not None:
                os.makedirs(probe, exist_ok=True)
                with open(os.path.join(probe, "onemind.conf"), "w") as f:
                    f.write(conf)
            return subprocess.CompletedProcess(cmd, mount_rc if cmd[0] == "mount" else 0, stdout="", stderr="")
        return de.esp_conf_opted_in(runner, node, probe), calls

    def test_the_esp_is_read_only_and_unmounted_again(self):
        yes, calls = self.esp("secrets_serial = yes\n")
        self.assertTrue(yes)
        self.assertIn("ro", calls[0][2].split(","))
        self.assertEqual(calls[-1][0], "umount")
        self.assertFalse(self.esp("role = hub\n")[0])
        self.assertFalse(self.esp(None)[0])                      # no onemind.conf
        self.assertFalse(self.esp("secrets_serial = yes", mount_rc=32)[0])
        self.assertFalse(de.esp_conf_opted_in(lambda *a, **k: self.fail("no ESP: nothing to mount"),
                                              "/nonexistent/esp", "/nonexistent/p"))

    def test_first_boot_shows_the_key_on_serial_when_onemind_conf_opts_in(self):
        sent = []
        main = Main("run_main")  # Main.run_main drives de.main with the disk, TPM and prompts faked
        with self.cred(None), mock.patch.object(de, "esp_conf_opted_in", return_value=True), \
                mock.patch.object(de, "console_devices", return_value=["/dev/tty0", "/dev/ttyS0"]), \
                mock.patch.object(de, "to_consoles", side_effect=lambda line, devices=None, fallback=True:
                                  sent.append((line, devices, fallback)) or len(devices or [])):
            main.run_main("", True, tpm=True, cmdline="console=ttyS0,115200")
        main.doCleanups()
        self.assertEqual([d for line, d, f in sent if RECOVERY in line], [["/dev/tty0", "/dev/ttyS0"]])

    def test_the_dataenc_battery_strips_the_credential_so_e1_still_boots_without_an_opt_in(self):
        """run-tests.py gives every battery VM the onemind.secrets-serial credential (PR #1612). E1 and R2 check that
        the key never reaches the serial console by default (CRITERIA-DATAENC.md section 4), so dataenc.py's VMs
        must boot without it, now that the recovery key honours it."""
        with open(os.path.join(ROOT, "test", "qemu", "dataenc.py")) as f:
            self.assertIn("battery.SECRETS_SERIAL = []", f.read())


class ResetArmed(unittest.TestCase):
    """reset_armed: look at the ESP read-only for the marker, any doubt means a normal boot."""
    def probe(self, marker, mount_rc=0):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        node, probe = os.path.join(tmp, "esp-node"), os.path.join(tmp, "probe")
        open(node, "w").close()
        calls = []

        def runner(cmd, input=None, check=True):
            calls.append(cmd)
            if cmd[0] == "mount" and mount_rc == 0 and marker:
                os.makedirs(os.path.join(probe, "onemind"), exist_ok=True)
                open(os.path.join(probe, "onemind", "factory-reset"), "w").close()
            return subprocess.CompletedProcess(cmd, mount_rc if cmd[0] == "mount" else 0, stdout="", stderr="")
        return de.reset_armed(runner, node, probe), calls

    def test_armed_marker_is_seen_and_the_esp_is_unmounted_again(self):
        armed, calls = self.probe(True)
        self.assertTrue(armed)
        self.assertIn("ro", calls[0][2].split(","))
        self.assertEqual(calls[-1][0], "umount")

    def test_no_marker_or_no_esp_or_a_failed_mount_is_a_normal_boot(self):
        self.assertFalse(self.probe(False)[0])
        self.assertFalse(self.probe(True, mount_rc=32)[0])
        self.assertFalse(de.reset_armed(lambda *a, **k: self.fail("no ESP: nothing to mount"), "/nonexistent/esp", "/nonexistent/p"))


if __name__ == "__main__":
    unittest.main()
