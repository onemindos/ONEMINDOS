# SPDX-License-Identifier: Apache-2.0
"""USB installer Secure Boot enrolment (Lane S part S-F; CRITERIA-INSTALLER.md section 4): signature lists, the
setup-mode writes in order, read-back checks, putting variables back when a write fails, and the menu question.
A refused write cannot happen under OVMF, so this file is where that rule is held (criteria section 4)."""
import base64, datetime, hashlib, os, shutil, struct, subprocess, sys, tempfile, unittest, uuid
from pathlib import Path
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
INST = os.path.join(ROOT, "os", "boards", "installer-x86_64")
sys.path.insert(0, os.path.join(INST, "rootfs", "usr", "lib", "onemind-installer"))
import sb_enrol as sb  # noqa: E402
import onemind_installer as ins  # noqa: E402

PEM = lambda der: "-----BEGIN CERTIFICATE-----\n" + base64.encodebytes(der).decode() + "-----END CERTIFICATE-----\n"
PK, KEK, DB1, DB2 = b"pk-cert-der", b"kek-cert-der", b"db-installer-der", b"db-image-der"
VENDOR = uuid.UUID("77fa9abd-0359-4d32-bd60-28f4e78f784b")   # Microsoft's owner GUID, as a real dbDefault has
VDB = sb.esl([b"vendor-db-a", b"vendor-db-bb"], VENDOR)
VKEK = sb.esl([b"vendor-kek"], VENDOR)
SHA256 = uuid.UUID("c1c41626-504c-4092-aca9-41f936934328")
VDBX = SHA256.bytes_le + struct.pack("<III", 28 + 2 * 48, 0, 48) + (VENDOR.bytes_le + b"\x11" * 32) * 2
CERTS = {"PK": PK, "KEK": KEK, "db": [DB1, DB2], "db_paths": ["/s/db-image.crt", "/s/db-installer.crt"], "throwaway": False}


class Fw(sb.Efivars):
    """An edk2-like firmware in memory: in setup mode it takes unsigned writes of PK, KEK, db and dbx; writing PK
    ends setup mode; an empty payload deletes. refuse={name: n}: the n-th write of that name fails (n=1 first)."""

    def __init__(self, setup=True, secure=0, defaults=True, refuse=None, drop=None, self_signed_pk=False):
        # self_signed_pk: edk2 built with PcdRequireSelfSignedPk=TRUE (Debian 13's OVMF) refuses an unsigned PK in
        # setup mode with EFI_SECURITY_VIOLATION, which efivarfs turns into EACCES (CI I6, 2026-12-18).
        self.self_signed_pk, self.signatures = self_signed_pk, {}
        self.vars = {"SetupMode": bytes([1 if setup else 0]), "SecureBoot": bytes([secure])}
        if not setup:
            self.vars["PK"] = sb.esl([b"someone-elses-pk"])
        if defaults:
            self.vars.update(dbDefault=VDB, KEKDefault=VKEK, dbxDefault=VDBX)
        self.refuse, self.drop, self.log, self.count = refuse or {}, drop or set(), [], {}

    def present(self):
        return True

    def read(self, name):
        return self.vars.get(name)

    def write(self, name, attrs, data):
        self.count[name] = self.count.get(name, 0) + 1
        self.log.append(name)
        if self.refuse.get(name) == self.count[name]:
            raise OSError(22, "Invalid argument")
        assert attrs == sb.ATTRS, "time-based authenticated write"
        _, sig, payload = sb.split_auth2(data)
        self.signatures[name] = sig
        if self.vars["SetupMode"] != b"\x01":
            raise OSError(1, "Operation not permitted: user mode needs a signed update")
        if name == "PK" and payload and self.self_signed_pk and not sig:
            raise OSError(13, "Permission denied")
        if not payload:
            self.vars.pop(name, None)
            if name == "PK":
                self.vars["SetupMode"] = b"\x01"
            return
        if name not in self.drop:            # drop: the firmware says yes but keeps nothing (read-back check)
            self.vars[name] = payload
        if name == "PK":
            self.vars["SetupMode"] = b"\x00"


class Lists(unittest.TestCase):
    def test_esl_round_trip_and_pem(self):
        data = sb.esl([DB1, DB2])
        self.assertEqual(sb.parse_esl(data), [(sb.CERT_X509, sb.OWNER, DB1), (sb.CERT_X509, sb.OWNER, DB2)])
        self.assertEqual(sb.pem_to_der(PEM(DB1)), DB1)
        self.assertEqual(len(sb.parse_esl(VDBX)), 2)
        with self.assertRaises(sb.EnrolError):
            sb.pem_to_der("-----BEGIN PRIVATE KEY-----\nAAAA\n-----END PRIVATE KEY-----\n")

    def test_malformed_lists_are_refused(self):
        good = sb.esl([DB1])
        for bad in (good[:20], good[:-1], good[:16] + struct.pack("<III", 28 + 10, 0, 10) + b"x" * 10):
            with self.assertRaises(sb.EnrolError):
                sb.parse_esl(bad)

    def test_auth2_header(self):
        t = datetime.datetime(2026, 12, 2, 13, 4, 5, tzinfo=datetime.timezone.utc)
        a = sb.auth2(b"payload", t)
        self.assertEqual(struct.unpack_from("<HBBBBB", a), (2026, 12, 2, 13, 4, 5))
        self.assertEqual(a[7:16], bytes(9))                        # pad, nanoseconds, time zone, daylight: zero
        self.assertEqual(struct.unpack_from("<IHH", a, 16), (24, 0x0200, 0x0EF1))
        self.assertEqual(uuid.UUID(bytes_le=a[24:40]), sb.CERT_PKCS7)
        self.assertEqual(a[40:], b"payload")


class Efivarfs(unittest.TestCase):
    def test_files_on_disk(self):
        with tempfile.TemporaryDirectory() as d:
            ev = sb.Efivars(d)
            self.assertEqual(sb.state(ev), "unsupported")
            ev.write("SetupMode", 6, b"\x01")
            self.assertEqual(sb.state(ev), "setup")
            ev.write("db", sb.ATTRS, b"abc")
            raw = open(os.path.join(d, "db-" + sb.IMAGE_SECURITY), "rb").read()
            self.assertEqual(raw, struct.pack("<I", sb.ATTRS) + b"abc")
            self.assertEqual(ev.read("db"), b"abc")
            self.assertIsNone(ev.read("PK"))
            ev.write("SetupMode", 6, b"\x00"); ev.write("SecureBoot", 6, b"\x01")
            self.assertEqual(sb.state(ev), "on")
            ev.write("SecureBoot", 6, b"\x00")
            self.assertEqual(sb.state(ev), "off")
        self.assertEqual(sb.state(sb.Efivars(os.path.join(ROOT, "no-such-dir"))), "no-efi")

    def test_load_certs(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(sb.load_certs(d))
            for n, der in (("PK.crt", PK), ("KEK.crt", KEK), ("db-image.crt", DB2), ("db-installer.crt", DB1)):
                open(os.path.join(d, n), "w").write(PEM(der))
            c = sb.load_certs(d)
            self.assertEqual((c["PK"], c["KEK"], c["db"], c["throwaway"]), (PK, KEK, [DB2, DB1], False))
            open(os.path.join(d, "THROWAWAY"), "w").write("x")
            self.assertTrue(sb.load_certs(d)["throwaway"])
            os.unlink(os.path.join(d, "KEK.crt"))
            self.assertIsNone(sb.load_certs(d))


class Plan(unittest.TestCase):
    def test_vendor_keys_kept_and_pk_last(self):
        p = sb.build_plan(Fw(), CERTS, vm=lambda: False)
        self.assertEqual([n for n, _ in p["order"]], ["db", "KEK", "dbx", "PK"])
        d = dict(p["order"])
        self.assertEqual(sb.entries(d["db"]), sb.entries(sb.esl([DB1, DB2]) + VDB))
        self.assertEqual(sb.entries(d["KEK"]), sb.entries(sb.esl([KEK]) + VKEK))
        self.assertEqual(d["PK"], sb.esl([PK]))
        self.assertIn("vendor keys kept: 2 db and 1 KEK", p["note"])

    def test_no_factory_keys_bare_metal_refuses_vm_goes_on(self):
        with self.assertRaisesRegex(sb.EnrolError, "graphics card"):
            sb.build_plan(Fw(defaults=False), CERTS, vm=lambda: False)
        p = sb.build_plan(Fw(defaults=False), CERTS, vm=lambda: True)
        self.assertEqual([n for n, _ in p["order"]], ["db", "KEK", "PK"])
        self.assertIn("virtual machine", p["note"])
        p = sb.build_plan(Fw(), CERTS, keep_vendor=False, vm=lambda: False)
        self.assertEqual(sb.entries(dict(p["order"])["db"]), sb.entries(sb.esl([DB1, DB2])))

    def test_malformed_default_stops_before_any_write(self):
        fw = Fw()
        fw.vars["dbDefault"] = b"garbage"
        with self.assertRaises(sb.EnrolError):
            sb.build_plan(fw, CERTS, vm=lambda: False)
        self.assertEqual(fw.log, [])


class Enrol(unittest.TestCase):
    def plan(self, fw):
        return sb.build_plan(fw, CERTS, vm=lambda: False)

    def test_writes_in_order_and_leaves_setup_mode(self):
        fw = Fw()
        self.assertEqual(sb.enrol(fw, self.plan(fw)), ["db", "KEK", "dbx", "PK"])
        self.assertEqual(fw.log, ["db", "KEK", "dbx", "PK"])
        self.assertEqual(fw.vars["SetupMode"], b"\x00")
        self.assertEqual(sb.entries(fw.vars["PK"]), {(sb.CERT_X509, PK)})
        self.assertTrue({(sb.CERT_X509, DB1), (sb.CERT_X509, DB2), (sb.CERT_X509, b"vendor-db-a")} <= sb.entries(fw.vars["db"]))

    def test_refused_pk_puts_everything_back(self):
        fw = Fw(refuse={"PK": 1})
        fw.vars["db"] = sb.esl([b"old-db"])                          # something was there before: it comes back
        with self.assertRaisesRegex(sb.EnrolError, r"Invalid argument; put back: dbx, KEK, db$"):
            sb.enrol(fw, self.plan(fw))
        self.assertEqual(fw.vars["db"], sb.esl([b"old-db"]))
        self.assertNotIn("KEK", fw.vars)
        self.assertNotIn("dbx", fw.vars)
        self.assertNotIn("PK", fw.vars)
        self.assertEqual(fw.vars["SetupMode"], b"\x01")

    def test_read_back_mismatch_puts_back(self):
        fw = Fw(drop={"KEK"})
        with self.assertRaisesRegex(sb.EnrolError, "KEK reads back different.*put back: KEK, db"):
            sb.enrol(fw, self.plan(fw))
        self.assertNotIn("db", fw.vars)
        self.assertNotIn("PK", fw.vars)

    def test_put_back_failure_is_named(self):
        fw = Fw(refuse={"KEK": 1, "db": 2})
        with self.assertRaisesRegex(sb.EnrolError, "COULD NOT put back db"):
            sb.enrol(fw, self.plan(fw))

    def test_not_in_setup_mode_writes_nothing(self):
        fw = Fw(setup=False)
        with self.assertRaisesRegex(sb.EnrolError, "not in setup mode"):
            sb.enrol(fw, self.plan(fw))
        self.assertEqual(fw.log, [])


class InstallerStep(unittest.TestCase):
    """The completion line reports existing Secure Boot or explains the result of enrolment."""

    def step(self, fw, wanted=True, certs=CERTS, signed=True):
        runs = []

        def run(*cmd, check=True):
            runs.append(cmd)
            return subprocess.CompletedProcess(cmd, 0 if (cmd[0] != "sbverify" or signed) else 1, "", "")
        with mock.patch.object(ins, "partitions", lambda disk: {"onemind-esp": (1, "/dev/x1")}), \
                mock.patch.object(ins, "_run", run), mock.patch.object(sb, "is_vm", lambda: False), \
                mock.patch.object(sb.build_plan, "__defaults__", (sb.KEEP_VENDOR_KEYS, lambda: False)):
            return ins.secureboot_step("/dev/x", wanted, ev=fw, certs=certs), runs

    def test_each_state_says_why_and_stays_off(self):
        for fw, why in ((Fw(setup=False), "not in setup mode"),
                        (sb.Efivars(os.path.join(ROOT, "no-such-dir")), "UEFI mode")):
            line, runs = self.step(fw)
            self.assertTrue(line.startswith("secure boot: not enrolled ("), line)
            self.assertIn(why, line)
            self.assertIn("Secure Boot off", line)
            self.assertEqual(runs, [])
        self.assertIn("no Secure Boot keys", self.step(Fw(), certs={})[0])
        line, runs = self.step(Fw(), wanted=False)
        self.assertIn("you chose not to", line)
        self.assertEqual(runs, [])

    def test_already_on_reports_secure_boot_and_preserves_the_firmware(self):
        fw = Fw(setup=False, secure=1)
        before = fw.vars.copy()
        line, runs = self.step(fw, wanted=None)
        self.assertEqual(line, "secure boot: already on (existing firmware keys kept)")
        self.assertEqual(fw.vars, before)
        self.assertEqual(fw.log, [])
        self.assertEqual(runs, [])

    def test_enrols_only_a_boot_file_its_keys_signed(self):
        fw = Fw()
        line, runs = self.step(fw, signed=False)
        self.assertIn("not signed by a key on this stick", line)
        self.assertEqual(fw.log, [])
        line, runs = self.step(fw)
        self.assertTrue(line.startswith("secure boot: enrolled db, KEK, PK (vendor keys kept"), line)
        self.assertEqual([r[0] for r in runs], ["mcopy", "sbverify"])
        self.assertEqual(fw.log, ["db", "KEK", "dbx", "PK"])

    def test_refused_write_still_installs_with_secure_boot_off(self):
        fw = Fw(refuse={"PK": 1})
        line, _ = self.step(fw)
        self.assertRegex(line, r"^secure boot: not enrolled \(.*put back: dbx, KEK, db\); OneMind installs with Secure Boot off$")
        self.assertEqual(fw.vars["SetupMode"], b"\x01")


class Menu(unittest.TestCase):
    PAYLOAD = {"version": "1", "board": "x86_64-efi", "image_size": 1, "image": "x.img"}
    LSBLK = {"blockdevices": [{"name": "nvme0n1", "path": "/dev/nvme0n1", "size": 500 * 10 ** 9, "type": "disk"}]}

    def run_menu(self, answers, offer):
        lines, calls, said = [], [], []
        it = iter(answers)
        ui = ins.PlainUI(inp=lambda p: (lines.append(p), next(it))[1], out=lines.append)
        lock = mock.Mock(); lock.acquire.return_value = True
        with mock.patch.object(ins, "lan_hint", lambda: ""), mock.patch.object(ins, "say", said.append):
            ins.tui_once(ui, self.PAYLOAD, scan=lambda n: ins.classify_disks(self.LSBLK, n),
                         do_install=lambda *a, **kw: calls.append((a, kw)) or {"ok": 1}, lock=lock, offer=lambda: offer)
        return calls, "\n".join(lines), said

    def test_setup_mode_asks_and_passes_the_answer(self):
        calls, text, said = self.run_menu(["1", "hub", "", "yes", "ERASE"], {"state": "setup", "offer": True, "throwaway": False})
        self.assertIn("secure boot state=setup", said)
        self.assertIn("Enrol OneMind's Secure Boot keys in this computer's firmware (yes/no) [yes]: ", text)
        self.assertEqual(calls[0][1], {"secureboot": True})
        calls, text, _ = self.run_menu(["1", "hub", "", "", "ERASE"], {"state": "setup", "offer": True, "throwaway": True})
        self.assertIn("THROWAWAY TEST keys", text)
        self.assertEqual(calls[0][1], {"secureboot": False})        # throwaway keys: the default is no

    def test_other_states_never_ask(self):
        calls, text, said = self.run_menu(["1", "hub", "", "ERASE"], {"state": "off", "offer": False, "throwaway": False})
        self.assertIn("secure boot state=off", said)
        self.assertNotIn("Secure Boot keys", text)
        self.assertEqual(calls[0][1], {})

    def test_page_checkbox_only_when_offered(self):
        args = (self.PAYLOAD, [{"path": "/dev/nvme0n1", "size": 1, "name": "n"}], [], "idle")
        self.assertNotIn('name="secureboot"', ins.render_page(*args))
        self.assertIn('name="secureboot" value="yes" checked', ins.render_page(*args, {"offer": True, "throwaway": False}))
        page = ins.render_page(*args, {"offer": True, "throwaway": True})
        self.assertIn('name="secureboot" value="yes">', page)
        st = ins.WebState("12345678")
        form = {"code": "12345678", "confirm": "ERASE", "disk": "/dev/nvme0n1", "role": "setup", "secureboot": "yes"}
        self.assertTrue(st.check(form, args[1])[2]["secureboot"])


class Stick(unittest.TestCase):
    def test_explicit_enrollment_checks_every_staged_certificate(self):
        builder = Path(INST, "build.sh").read_text()
        start = builder.index("SBD=$T/usr/share/onemind-installer/secureboot")
        end = builder.index('mkdir -p "$W/esp/EFI/BOOT"', start)
        stage_certificates = builder[start:end]
        trust = Path(ROOT, "os", "secureboot", "trust")
        with tempfile.TemporaryDirectory() as temp:
            rehearsal = Path(temp, "rehearsal")
            subprocess.run(
                [sys.executable, "-I", Path(ROOT, "os", "assemble", "sbrelease.py"),
                 "throwaway", "--dir", rehearsal],
                check=True, capture_output=True,
            )
            for throwaway in (None, "PK.crt", "KEK.crt", "db.crt", "db-image.crt"):
                with self.subTest(throwaway=throwaway):
                    case = Path(temp, throwaway or "ceremony")
                    enroll = case / "enroll"
                    image = case / "image"
                    enroll.mkdir(parents=True)
                    image.mkdir()
                    for name in ("PK.crt", "KEK.crt", "db.crt"):
                        source = rehearsal / "db.crt" if throwaway == name else trust / name
                        shutil.copyfile(source, enroll / name)
                    if throwaway == "db-image.crt":
                        shutil.copyfile(rehearsal / "db.crt", image / "db.crt")
                    subprocess.run(
                        ["sh", "-eu", "-c", stage_certificates],
                        env=dict(os.environ, SRC=ROOT, T=str(case), IMGDIR=str(image), SB_ENROL=str(enroll),
                                 SB_CERT=str(enroll / "db.crt"), SB_KEY=str(rehearsal / "db.key")),
                        check=True, capture_output=True,
                    )
                    destination = case / "usr/share/onemind-installer/secureboot"
                    self.assertEqual(sb.load_certs(str(destination))["throwaway"], throwaway is not None)

    def test_build_signs_the_stick_and_never_keeps_a_private_key(self):
        b = open(os.path.join(INST, "build.sh")).read()
        self.assertIn("uki.build_uki", b)
        self.assertIn('sbverify --cert "$SIGN_CERT" "$W/esp/EFI/BOOT/$EFI"', b)
        self.assertIn("uki.make_test_keys", b)
        self.assertIn('"$W/sbkeys"', b)                             # throwaway keys live in the work dir (trap rm)
        self.assertIn("THROWAWAY", b)
        self.assertIn("PRIVATE KEY", b)                              # release certificates must be public
        self.assertIn("sbsigntool", open(os.path.join(INST, "Containerfile")).read())

    def test_a_release_stick_never_gets_throwaway_keys(self):
        # security-nightly removes the db key before `make installer`, and a release image has a db.crt: the release
        # branch (<image-dir>/secureboot/, from installer-payload.py) must be taken before the throwaway one, and it
        # puts the ceremony's public PK/KEK and the release db certificate where sb_enrol.load_certs reads them.
        b = open(os.path.join(INST, "build.sh")).read()
        rel = b.index('elif [ -d "$IMGDIR/secureboot" ]; then')
        self.assertLess(b.index('if [ -n "$SIGN_KEY" ]; then'), rel)
        self.assertLess(rel, b.index('elif [ -f "$IMGDIR/db.crt" ] && [ "${SB_TEST_KEYS:-1}" = 1 ]; then'))
        branch = b[rel:b.index("elif [ -f \"$IMGDIR/db.crt\"")]
        self.assertIn('cp "$IMGDIR/secureboot/PK.crt" "$IMGDIR/secureboot/KEK.crt" "$IMGDIR/secureboot/db.crt" "$SBD/"', branch)
        self.assertNotIn("make_test_keys", branch)
        self.assertNotIn("THROWAWAY", branch)
        self.assertNotIn("SIGN_KEY=", branch)                       # no key, so the stick stays the GRUB one
        self.assertIn('SBD=$T/usr/share/onemind-installer/secureboot', b)
        self.assertEqual(sb.CERT_DIR, "/usr/share/onemind-installer/secureboot")
        with tempfile.TemporaryDirectory() as d:                    # the three names it copies are what load_certs takes
            for n, der in (("PK.crt", PK), ("KEK.crt", KEK), ("db.crt", DB1)):
                open(os.path.join(d, n), "w").write(PEM(der))
            got = sb.load_certs(d)
        self.assertEqual((got["PK"], got["KEK"], got["db"], got["throwaway"]), (PK, KEK, [DB1], False))

    def test_starts_the_way_systemd_starts_it(self):
        # The units run the file itself (shebang `python3 -I`): isolated mode leaves the script's folder off sys.path,
        # so `import sb_enrol` must still work from a foreign working directory (the first CI boot died there).
        lib = os.path.join(INST, "rootfs", "usr", "lib", "onemind-installer")
        self.assertTrue(open(os.path.join(lib, "onemind_installer.py")).readline().startswith("#!/usr/bin/python3 -I"))
        with tempfile.TemporaryDirectory() as cwd:
            r = subprocess.run([sys.executable, "-I", os.path.join(lib, "onemind_installer.py"), "--help"],
                               cwd=cwd, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("onemind_installer.py tui", r.stdout)

    def test_criteria_section_4_is_preregistered(self):
        crit = open(os.path.join(ROOT, "test", "qemu", "CRITERIA-INSTALLER.md"), "rb").read()
        reg = open(os.path.join(ROOT, "test", "qemu", "PREREGISTRATION.sha256")).read()
        self.assertIn(f"{hashlib.sha256(crit).hexdigest()}  CRITERIA-INSTALLER.md", reg)
        for want in ("## 4. Amendment 2026-12-02", "| I6 |", "| I7 |", "| I8 |", "test_installer_secureboot.py"):
            self.assertIn(want, crit.decode())


def _openssl():
    return shutil.which("openssl")


@unittest.skipUnless(_openssl(), "needs openssl")
class SelfSignedPk(unittest.TestCase):
    """PK.auth: the PK write signed by the PK key itself, for firmware that wants it (Debian's OVMF does)."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        d = cls.tmp.name
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1", "-sha256",
                        "-keyout", os.path.join(d, "PK.key"), "-out", os.path.join(d, "PK.crt"),
                        "-subj", "/O=OneMind TEST (throwaway)/CN=test-PK"], check=True, capture_output=True)
        cls.crt = os.path.join(d, "PK.crt")
        cls.der = sb.pem_to_der(open(cls.crt).read())
        cls.t = datetime.datetime(2026, 12, 19, 6, 0, 0, tzinfo=datetime.timezone.utc)
        cls.blob = sb.make_pk_auth(os.path.join(d, "PK.key"), cls.crt, os.path.join(d, "PK.auth"), cls.t)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_pk_auth_holds_the_pk_and_a_bare_sha256_signed_data(self):
        stamp, sig, payload = sb.split_auth2(self.blob)
        self.assertEqual(open(os.path.join(self.tmp.name, "PK.auth"), "rb").read(), self.blob)
        self.assertEqual(stamp, sb.efi_time(self.t))
        self.assertEqual(payload, sb.esl([self.der]))
        # edk2 (AuthService.c) wants SignedData without the ContentInfo wrapper, SHA-256 OID at offset 13.
        self.assertEqual(sig[0], 0x30)
        self.assertEqual(sig[13:22], bytes.fromhex("608648016503040201"))

    def test_the_signature_verifies_over_the_uefi_signed_bytes(self):
        _, sig, payload = sb.split_auth2(self.blob)
        def tlv(tag, body):
            n = len(body)
            ln = bytes([n]) if n < 0x80 else bytes([0x80 | ((n.bit_length() + 7) // 8)]) + n.to_bytes((n.bit_length() + 7) // 8, "big")
            return bytes([tag]) + ln + body
        wrapped = tlv(0x30, bytes.fromhex("06092a864886f70d010702") + tlv(0xA0, sig))
        d = self.tmp.name
        open(os.path.join(d, "sig.der"), "wb").write(wrapped)
        open(os.path.join(d, "data"), "wb").write(sb.signed_data("PK", sb.efi_time(self.t), payload))
        r = subprocess.run(["openssl", "smime", "-verify", "-binary", "-inform", "DER", "-in", os.path.join(d, "sig.der"),
                            "-content", os.path.join(d, "data"), "-certfile", self.crt, "-CAfile", self.crt,
                            "-purpose", "any", "-out", os.devnull], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(sb.bare_signed_data(wrapped), sig)          # unwrap is what make_pk_auth did

    def test_firmware_that_wants_a_self_signed_pk(self):
        certs = dict(CERTS, PK=self.der)
        fw = Fw(self_signed_pk=True)                                  # without PK.auth: refused, put back (CI I6)
        with self.assertRaises(sb.EnrolError) as cm:
            sb.enrol(fw, sb.build_plan(fw, certs, vm=lambda: False))
        self.assertIn("Permission denied", str(cm.exception))
        self.assertIn("put back: dbx, KEK, db", str(cm.exception))
        fw = Fw(self_signed_pk=True)                                  # with PK.auth: enrolled, PK written as signed
        plan = sb.build_plan(fw, dict(certs, PK_auth=self.blob), vm=lambda: False)
        self.assertIn("PK self-signed", plan["note"])
        self.assertEqual(sb.enrol(fw, plan), ["db", "KEK", "dbx", "PK"])
        self.assertEqual(fw.vars["SetupMode"], b"\x00")
        self.assertEqual(sb.entries(fw.vars["PK"]), {(sb.CERT_X509, self.der)})
        self.assertEqual(fw.signatures["PK"], sb.split_auth2(self.blob)[1])
        self.assertEqual(fw.signatures["db"], b"")                   # db, KEK, dbx stay unsigned

    def test_a_pk_auth_for_another_pk_is_refused_before_any_write(self):
        fw = Fw(self_signed_pk=True)
        with self.assertRaises(sb.EnrolError):
            sb.build_plan(fw, dict(CERTS, PK_auth=self.blob), vm=lambda: False)   # CERTS' PK is not this one
        unsigned = sb.auth2(sb.esl([self.der]), self.t)
        with self.assertRaises(sb.EnrolError):
            sb.build_plan(fw, dict(CERTS, PK=self.der, PK_auth=unsigned), vm=lambda: False)
        self.assertEqual(fw.log, [])

    def test_load_certs_reads_pk_auth(self):
        with tempfile.TemporaryDirectory() as d:
            for n, der in (("PK.crt", self.der), ("KEK.crt", KEK), ("db.crt", DB1)):
                open(os.path.join(d, n), "w").write(PEM(der))
            self.assertIsNone(sb.load_certs(d)["PK_auth"])
            open(os.path.join(d, "PK.auth"), "wb").write(self.blob)
            self.assertEqual(sb.load_certs(d)["PK_auth"], self.blob)

    def test_build_sh_makes_and_carries_pk_auth(self):
        b = open(os.path.join(INST, "build.sh")).read()
        throwaway = b[b.index('elif [ -f "$IMGDIR/db.crt" ]'):b.index("# The image's own db certificate")]
        self.assertIn('sb_enrol.make_pk_auth', throwaway)
        self.assertLess(throwaway.index("make_pk_auth"), throwaway.index("THROWAWAY"))
        self.assertIn('"$W/sbkeys/PK.key" "$W/sbkeys/PK.crt" "$SBD/PK.auth"', throwaway)
        self.assertIn('cp "$IMGDIR/secureboot/PK.auth" "$SBD/"', b)
        self.assertIn('cp "$SB_ENROL/PK.auth" "$SBD/"', b)
        self.assertIn(" PK.auth ", b[b.index("SBNAMES="):b.index("\n", b.index("SBNAMES="))])


class Workflow(unittest.TestCase):
    def test_the_installer_secure_boot_step_is_blocking(self):
        # I6 and I8 passed on CI with PR #2450: from then on a failed enrolment or a refused signed stick fails CI.
        import yaml
        wf = yaml.safe_load(open(os.path.join(ROOT, ".github", "workflows", "image.yml")))
        steps = [s for j in wf["jobs"].values() for s in j.get("steps", [])
                 if "make installer-sb-test" in s.get("run", "")]
        self.assertEqual(len(steps), 1)
        self.assertNotIn("continue-on-error", steps[0])
        self.assertNotIn("if", steps[0])


class Harness(unittest.TestCase):
    """test/qemu/installersb.py's pure parts: the vendor-key JSON for virt-fw-vars and the I6 store verdict."""

    @classmethod
    def setUpClass(cls):
        spec = __import__("importlib.util").util.spec_from_file_location(
            "installersb", os.path.join(ROOT, "test", "qemu", "installersb.py"))
        cls.h = __import__("importlib.util").util.module_from_spec(spec)
        spec.loader.exec_module(cls.h)

    def test_defaults_json_is_virt_fw_vars_v2(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "j.json")
            self.h.defaults_json(p, b"vdb", b"vkek")
            with open(p) as f:
                j = __import__("json").load(f)
        self.assertEqual(j["version"], 2)
        by = {v["name"]: v for v in j["variables"]}
        self.assertEqual(set(by), {"dbDefault", "KEKDefault"})
        self.assertEqual(by["dbDefault"]["guid"], sb.GLOBAL)
        self.assertEqual(sb.parse_esl(bytes.fromhex(by["KEKDefault"]["data"]))[0][2], b"vkek")

    def test_read_store_and_i6_verdict(self):
        certs = {"PK": PK, "KEK": KEK, "db-installer": DB1, "db-image": DB2}
        vendor = {"db": b"vendor-db-a", "KEK": b"vendor-kek"}
        store = {"PK": sb.esl([PK]), "KEK": sb.esl([KEK]) + VKEK, "db": sb.esl([DB1, DB2]) + VDB, "dbx": VDBX}

        def fake_run(cmd, **kw):
            out = cmd[cmd.index("--output-json") + 1]
            with open(out, "w") as f:
                __import__("json").dump({"version": 2, "variables": [
                    {"name": n, "guid": sb.GUIDS.get(n, sb.GLOBAL), "attr": 39, "data": d.hex()} for n, d in store.items()]}, f)
            return subprocess.CompletedProcess(cmd, 0)
        with tempfile.TemporaryDirectory() as d, mock.patch.object(self.h.subprocess, "run", fake_run):
            got = self.h.read_store("VARS.fd", d)
        self.assertEqual(got["PK"], [PK])
        self.assertTrue(self.h.i6_verdict(got, certs, vendor)[0])
        self.assertFalse(self.h.i6_verdict(dict(got, PK=[PK, b"x"]), certs, vendor)[0])       # PK must be exact
        self.assertFalse(self.h.i6_verdict(dict(got, db=[DB1, b"vendor-db-a"]), certs, vendor)[0])  # image db missing
        self.assertFalse(self.h.i6_verdict(dict(got, KEK=[KEK]), certs, vendor)[0])            # vendor KEK missing


if __name__ == "__main__":
    unittest.main()
