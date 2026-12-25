# SPDX-License-Identifier: Apache-2.0
"""OneMind USB installer (os/boards/installer-x86_64): disk choice, role file, write + verify, LAN checks."""
import hashlib, io, json, os, stat, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "os", "boards", "installer-x86_64", "rootfs", "usr", "lib", "onemind-installer"))
sys.path.insert(0, os.path.join(ROOT, "os", "rootfs", "layers", "onemind", "usr", "lib", "onemind"))
import onemind_installer as ins  # noqa: E402
import onemind_firstboot as fb  # noqa: E402

JOIN = "onemind-join:v1?code=7KQ4-M2XP-9D3F&ca=" + "ab" * 32 + "&role=worker&hub=https%3A%2F%2Fhome.local"

GB = 10 ** 9
LSBLK = {"blockdevices": [
    {"name": "sda", "path": "/dev/sda", "size": 8 * GB, "type": "disk", "ro": False, "model": "USB Stick", "tran": "usb",
     "children": [{"name": "sda1", "partlabel": "onemind-installer-esp", "mountpoints": [None]},
                  {"name": "sda2", "partlabel": "onemind-installer-root", "mountpoints": ["/"]}]},
    {"name": "nvme0n1", "path": "/dev/nvme0n1", "size": 500 * GB, "type": "disk", "ro": False,
     "model": "Fast <SSD>", "serial": "S1", "tran": "nvme"},
    {"name": "sdb", "path": "/dev/sdb", "size": 16 * GB, "type": "disk", "ro": False, "model": "Small"},
    {"name": "sdc", "path": "/dev/sdc", "size": 64 * GB, "type": "disk", "ro": True},
    {"name": "sdd", "path": "/dev/sdd", "size": 64 * GB, "type": "disk", "ro": False,
     "children": [{"name": "sdd1", "mountpoint": "/mnt"}]},
    {"name": "loop0", "path": "/dev/loop0", "size": 64 * GB, "type": "loop"},
    {"name": "sr0", "path": "/dev/sr0", "size": 64 * GB, "type": "disk"},
]}


class Disks(unittest.TestCase):
    def test_only_safe_disks_offered(self):
        t, s = ins.classify_disks(LSBLK, 32 * 2 ** 30)
        self.assertEqual([d["path"] for d in t], ["/dev/nvme0n1"])
        why = {d["path"]: d["reason"] for d in s}
        self.assertEqual(why["/dev/sda"], "this installer stick")
        self.assertTrue(why["/dev/sdb"].startswith("too small"))
        self.assertEqual(why["/dev/sdc"], "read-only")
        self.assertEqual(why["/dev/sdd"], "in use (mounted)")
        self.assertNotIn("/dev/loop0", why)
        self.assertNotIn("/dev/sr0", why)

    def test_page_escapes_and_warns(self):
        t, s = ins.classify_disks(LSBLK, 32 * 2 ** 30)
        page = ins.render_page({"version": "1", "board": "x86_64-efi"}, t, s, "idle")
        self.assertIn("Fast &lt;SSD&gt;", page)
        self.assertNotIn("<SSD>", page)
        self.assertIn("erased", page)
        self.assertIn('value="/dev/nvme0n1"', page)
        self.assertNotIn('value="/dev/sda"', page)


class Settings(unittest.TestCase):
    def roundtrip(self, s):
        """What the installer writes must be accepted by onemind-firstboot unchanged."""
        return fb.validate(fb.parse_conf(ins.render_conf(s)))

    def test_hub(self):
        s = ins.make_settings("hub", name="Home Lab")
        self.assertEqual(self.roundtrip(s), {"role": "hub", "name": "Home Lab"})

    def test_worker_and_leaf(self):
        for role in ("worker", "leaf"):
            code = JOIN.replace("role=worker", f"role={role}")
            s = ins.make_settings(role, join_code=code, hub_addr="192.0.2.10")
            self.assertEqual(self.roundtrip(s), {"role": role, "name": "OneMind", "join_code": code, "hub_addr": "192.0.2.10"})
            s = ins.make_settings(role, join_code=code)
            self.assertEqual(self.roundtrip(s), {"role": role, "name": "OneMind", "join_code": code})

    def test_setup_means_no_file(self):
        self.assertIsNone(ins.make_settings("setup"))
        self.assertIsNone(ins.make_settings(""))

    def test_rejects(self):
        for args in (("admin",), ("worker",), ("leaf", "", "A" * 40), ("worker", "", JOIN, "hub.local"),
                     ("hub", "a#b"), ("hub", 'q"')):
            with self.assertRaises(ins.InstallError, msg=args):
                ins.make_settings(*args)


class Write(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = mock.patch.object(ins, "CHUNK", 4096)
        p.start(); self.addCleanup(p.stop)
        self.img = os.urandom(4096) + bytes(8192) + os.urandom(1000) + bytes(24)  # zero chunk in the middle
        self.sha = hashlib.sha256(self.img).hexdigest()
        self.dst = os.path.join(self.tmp.name, "disk")
        with open(self.dst, "wb") as f:
            f.write(b"\xff" * 32768)   # old data everywhere, larger than the image

    def fd(self):
        fd = os.open(self.dst, os.O_RDWR)
        self.addCleanup(os.close, fd)
        return fd

    def test_write_and_read_back(self):
        fd = self.fd()
        seen = []
        self.assertEqual(ins.write_image(io.BytesIO(self.img), fd, len(self.img), self.sha, lambda *a: seen.append(a)), self.sha)
        self.assertEqual(ins.read_back(fd, len(self.img)), self.sha)
        data = open(self.dst, "rb").read()
        self.assertEqual(data[:len(self.img)], self.img)          # zero chunk really zeroed, not skipped
        self.assertEqual(data[len(self.img):], b"\xff" * (32768 - len(self.img)))
        self.assertEqual(seen[-1], ("writing", len(self.img), len(self.img)))

    def test_mismatch_short_long(self):
        with self.assertRaisesRegex(ins.InstallError, "sha256"):
            ins.write_image(io.BytesIO(self.img), self.fd(), len(self.img), "0" * 64)
        with self.assertRaisesRegex(ins.InstallError, "early"):
            ins.write_image(io.BytesIO(self.img[:-1]), self.fd(), len(self.img), self.sha)
        with self.assertRaisesRegex(ins.InstallError, "longer"):
            ins.write_image(io.BytesIO(self.img + b"x"), self.fd(), len(self.img), self.sha)

    def test_read_back_detects_change(self):
        fd = self.fd()
        ins.write_image(io.BytesIO(self.img), fd, len(self.img), self.sha)
        os.pwrite(fd, bytes([self.img[5] ^ 0xFF]), 5)   # always a different byte (random data can already be 0)
        self.assertNotEqual(ins.read_back(fd, len(self.img)), self.sha)


class Payload(unittest.TestCase):
    def test_load_and_validate(self):
        with tempfile.TemporaryDirectory() as d:
            good = {"board": "x86_64-efi", "version": "1", "image": "a.img", "image_size": 1024,
                    "image_sha256": "a" * 64, "file": "a.img.zst", "file_sha256": "b" * 64}
            for bad in ({"image_size": 1000}, {"file": "../x"}, {"image_sha256": "A" * 64}):
                json.dump(dict(good, **bad), open(os.path.join(d, "payload.json"), "w"))
                with self.assertRaises(ins.InstallError, msg=bad):
                    ins.load_payload(d)
            json.dump(good, open(os.path.join(d, "payload.json"), "w"))
            self.assertEqual(ins.load_payload(d)["path"], os.path.join(d, "a.img.zst"))


class Sgdisk(unittest.TestCase):
    def test_parse(self):
        text = ("Partition GUID code: 0FC63DAF-8483-4772-8E79-3D69D8477DE4 (Linux filesystem)\n"
                "Partition unique GUID: 1B4E28BA-2FA1-11D2-883F-B9A761BDE3FB\n"
                "First sector: 50335744 (at 24.0 GiB)\nLast sector: 67106815 (at 32.0 GiB)\n"
                "Partition name: 'onemind-data'\n")
        self.assertEqual(ins.parse_sgdisk_info(text), {"type": "0FC63DAF-8483-4772-8E79-3D69D8477DE4",
                         "guid": "1B4E28BA-2FA1-11D2-883F-B9A761BDE3FB", "first": 50335744, "last": 67106815,
                         "name": "onemind-data"})


class GrowData(unittest.TestCase):
    """x86 lab, 2026-12-07: the data partition ships blank (D-020); growing it must not run e2fsck on it."""

    SGDISK_I = "Partition GUID code: 0FC63DAF-8483-4772-8E79-3D69D8477DE4 (Linux filesystem)\n" \
               "Partition unique GUID: 11111111-2222-3333-4444-555555555555\nFirst sector: 4096 (at 2.0 MiB)\n"

    def grow(self, fstype):
        calls = []

        def run(*cmd, check=True):
            calls.append(cmd)
            out = {"sgdisk": self.SGDISK_I if "-i" in cmd else "", "blkid": fstype + ("\n" if fstype else "")}
            return mock.Mock(returncode=0 if (cmd[0] != "blkid" or fstype) else 2, stdout=out.get(cmd[0], ""), stderr="")

        with mock.patch.object(ins, "_run", side_effect=run), \
                mock.patch.object(ins, "partitions", return_value={"onemind-data": (3, "/dev/vda3")}):
            dev = ins.grow_data("/dev/vda")
        return dev, [c[0] for c in calls]

    def test_a_blank_data_partition_is_grown_without_a_filesystem_check(self):
        dev, tools = self.grow("")
        self.assertEqual(dev, "/dev/vda3")
        self.assertIn("sgdisk", tools)                       # the partition still grows to the end of the disk
        self.assertNotIn("e2fsck", tools)
        self.assertNotIn("resize2fs", tools)

    def test_luks_is_left_to_first_boot(self):
        _, tools = self.grow("crypto_LUKS")
        self.assertNotIn("e2fsck", tools)

    def test_an_older_ext4_data_partition_is_still_checked_and_resized(self):
        _, tools = self.grow("ext4")
        self.assertEqual(tools[-2:], ["e2fsck", "resize2fs"])


class ImageModes(unittest.TestCase):
    def test_private_checkout_overlay_gets_runtime_modes(self):
        recipe = Path(ROOT, "os", "boards", "installer-x86_64", "Containerfile").read_text()
        self.assertTrue("COPY --from=installer-context /installer-context/ /" in recipe,
                        "installer must copy the normalized overlay")
        stage = recipe.split("AS installer-context\n", 1)[1].split("\nFROM ", 1)[0]
        command = next(line.split()[1:] for line in stage.splitlines() if line.startswith("RUN chmod "))
        self.assertEqual(command[-1], "/installer-context")
        with tempfile.TemporaryDirectory() as temp:
            overlay = Path(temp, "installer-context")
            overlay.mkdir(mode=0o700)
            unit = overlay / "installer.service"
            program = overlay / "installer.py"
            for path, mode in ((unit, 0o600), (program, 0o700)):
                path.touch(mode=mode)
            subprocess.run([*command[:-1], overlay], check=True)
            self.assertEqual(stat.S_IMODE(overlay.stat().st_mode), 0o755)
            self.assertEqual(stat.S_IMODE(unit.stat().st_mode), 0o644)
            self.assertEqual(stat.S_IMODE(program.stat().st_mode), 0o755)


class Web(unittest.TestCase):
    def setUp(self):
        self.t, _ = ins.classify_disks(LSBLK, 32 * 2 ** 30)
        self.st = ins.WebState("12345678")
        self.form = {"code": "12345678", "confirm": "ERASE", "disk": "/dev/nvme0n1", "role": "hub"}

    def test_accepts_complete_request(self):
        code, _, req = self.st.check(self.form, self.t)
        self.assertEqual(code, 202)
        self.assertEqual(req["disk"]["path"], "/dev/nvme0n1")
        self.assertEqual(req["settings"]["role"], "hub")

    def test_refusals(self):
        for change, want in (({"confirm": "yes"}, 400), ({"disk": "/dev/sda"}, 400), ({"role": "admin"}, 400)):
            code, _, req = self.st.check(dict(self.form, **change), self.t)
            self.assertEqual((code, req), (want, None), change)

    def test_wrong_code_and_lockout(self):
        for _ in range(ins.MAX_WEB_ATTEMPTS):
            self.assertEqual(self.st.check(dict(self.form, code="00000000"), self.t)[0], 403)
        code, msg, req = self.st.check(self.form, self.t)   # right code, but locked out now
        self.assertEqual((code, req), (403, None))
        self.assertIn("too many", msg)


class Menu(unittest.TestCase):
    PAYLOAD = {"version": "1", "board": "x86_64-efi", "image_size": 32 * 2 ** 30}

    def run_menu(self, answers, lock_ok=True):
        it = iter(answers)
        lines, calls = [], []
        ui = ins.PlainUI(inp=lambda prompt: next(it), out=lines.append)
        lock = mock.Mock(); lock.acquire.return_value = lock_ok
        with mock.patch.object(ins, "lan_hint", lambda: "LAN"), mock.patch.object(ins, "say", lines.append):
            res = ins.tui_once(ui, self.PAYLOAD, scan=lambda n: ins.classify_disks(LSBLK, n),
                               do_install=lambda *a: calls.append(a) or {"ok": 1}, lock=lock)
        return res, calls, "\n".join(lines)

    def test_confirmed_install(self):
        res, calls, text = self.run_menu(["1", "hub", "Home", "ERASE"])
        self.assertEqual(calls, [("/dev/nvme0n1", {"role": "hub", "name": "Home"}, self.PAYLOAD)])
        self.assertIn("WILL BE ERASED", text)
        self.assertIn("[1] /dev/nvme0n1", text)
        self.assertNotIn("] /dev/sda", text)

    def test_anything_but_the_word_writes_nothing(self):
        for word in ("yes", "erase", "", "ERASE!"):
            res, calls, text = self.run_menu(["1", "hub", "", word])
            self.assertEqual((res, calls), (None, []), word)
            self.assertIn("nothing was written", text)

    def test_bad_choice_and_lock_busy(self):
        self.assertEqual(self.run_menu(["9"])[1], [])
        res, calls, text = self.run_menu(["1", "setup", "ERASE"], lock_ok=False)
        self.assertEqual(calls, [])
        self.assertIn("already running", text)



class AfterMarkerWaitsForTheWholeLine(unittest.TestCase):
    """test/qemu/installer.py AFTER: I5 read 'source=es' when the serial line was cut mid-read (run 50307334148)."""

    @classmethod
    def setUpClass(cls):
        import importlib.util, threading
        spec = importlib.util.spec_from_file_location("qemu_installer", os.path.join(ROOT, "test", "qemu", "installer.py"))
        cls.qi = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.qi)
        cls.threading = threading

    def vm(self, buf):
        class Proc:
            returncode = None
            def poll(self):
                return None
        vm = self.qi.battery.VM.__new__(self.qi.battery.VM)
        vm.buf, vm.pos, vm.lock, vm.proc = buf, 0, self.threading.Lock(), Proc()
        vm.failfast, vm._watch = False, None
        return vm

    def test_partial_firstboot_line_does_not_match(self):
        vm = self.vm("boot noise\r\nONEMIND-FIRSTBOOT: configured role=hub source=es")
        with self.assertRaises(TimeoutError):
            vm.expect(self.qi.AFTER, 0.3)

    def test_whole_firstboot_line_matches_without_its_line_end(self):
        for end in ("\n", "\r\n"):
            vm = self.vm("boot noise\r\nONEMIND-FIRSTBOOT: configured role=hub source=esp extra=1" + end)
            first = vm.expect(self.qi.AFTER, 1).group(0)
            self.assertEqual(first, "ONEMIND-FIRSTBOOT: configured role=hub source=esp extra=1")
            self.assertTrue(first.startswith("ONEMIND-FIRSTBOOT: configured role=hub source=esp"))   # the I5 check

    def test_line_completed_later_matches_in_full(self):
        vm = self.vm("ONEMIND-FIRSTBOOT: configured role=hub source=es")
        def finish():
            import time
            time.sleep(0.3)
            with vm.lock:
                vm.buf += "p\r\n"
        t = self.threading.Thread(target=finish, daemon=True); t.start()
        self.assertEqual(vm.expect(self.qi.AFTER, 5).group(0), "ONEMIND-FIRSTBOOT: configured role=hub source=esp")
        t.join()

    def test_installer_ready_still_takes_the_restart_path(self):
        for buf in ("ONEMIND-INSTALLER: ready", "ONEMIND-INSTALLER: ready disks=2\r\n"):
            first = self.vm(buf).expect(self.qi.AFTER, 1).group(0)
            self.assertEqual(first, "ONEMIND-INSTALLER: ready")
            self.assertTrue(first.startswith("ONEMIND-INSTALLER"))


    def test_partial_done_line_does_not_match(self):
        # image schedule run 50321279744 (job 155224793118): I3 read "role=hu" and failed with a matching sha
        vm = self.vm("ONEMIND-INSTALLER: verified sha256=" + "a" * 64 + " bytes=34359738368\r\n"
                     "ONEMIND-INSTALLER: done target=/dev/nvme0n1 role=hu")
        self.assertEqual(vm.expect(self.qi.VERIFIED, 1).group(2), "34359738368")
        with self.assertRaises(TimeoutError):
            vm.expect(self.qi.DONE, 0.3)

    def test_whole_done_line_matches_without_its_line_end(self):
        for end in ("\n", "\r\n"):
            done = self.vm("ONEMIND-INSTALLER: done target=/dev/nvme0n1 role=hub name=box" + end).expect(self.qi.DONE, 1)
            self.assertEqual(done.group(0), "ONEMIND-INSTALLER: done target=/dev/nvme0n1 role=hub name=box")
            self.assertEqual(done.group(2), "hub")
            self.assertIn("role=hub", done.group(0))   # the I3 check

    def test_partial_numbers_do_not_match(self):
        with self.assertRaises(TimeoutError):
            self.vm("ONEMIND-INSTALLER: verified sha256=" + "b" * 64 + " bytes=3435").expect(self.qi.VERIFIED, 0.3)
        with self.assertRaises(TimeoutError):
            self.vm("ONEMIND-INSTALLER: ready disks=1").expect(self.qi.READY, 0.3)
        self.assertEqual(self.vm("ONEMIND-INSTALLER: ready disks=12\r\n").expect(self.qi.READY, 1).group(1), "12")


if __name__ == "__main__":
    unittest.main()
