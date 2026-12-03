# SPDX-License-Identifier: Apache-2.0
"""Release and nightly pipelines sign real UKIs (Lane S part S-CD, D-019): os/secureboot/CRITERIA-RELEASE-SIGNING.md.

Every key here is a THROWAWAY made in a temp folder by openssl and deleted with it; the "real-looking" ones only have a
long life and a plain subject, so the release-mode checks can be exercised. sbsign, ukify, sbverify, mcopy and
unsquashfs are not needed: small stand-ins on PATH play them (the real tools run in CI's tools image; UNVERIFIED here).
Run: python3 -I -m unittest discover -s test/unit -p test_sb_release_signing.py
"""
import json, os, re, shutil, stat, struct, subprocess, sys, tempfile, unittest, unittest.mock
import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SBR = os.path.join(ROOT, "os", "assemble", "sbrelease.py")
POLICY = os.path.join(ROOT, "scripts", "release", "check-env-policy.py")
WORKFLOWS = os.path.join(ROOT, ".github", "workflows")
V = "0.1.20261112025704"
UKIS = ("EFI/Linux/onemind-A.efi", "EFI/Linux/onemind-B.efi")

# Stand-ins: mcopy reads <FAKE_FS>/<partition offset>/<path>; sbverify passes a file that holds "SIGNED";
# unsquashfs makes an empty efi.vfat when FAKE_EFI_VFAT is set.
STUBS = {
    "mcopy": '#!/bin/sh\nsrc=$3; p=${4#::/}; dest=$5\ncase "$src" in *@@*) off=${src##*@@} ;; *) off=0 ;; esac\n'
             '[ -f "$FAKE_FS/$off/$p" ] || exit 1\ncp "$FAKE_FS/$off/$p" "$dest"\n',
    "sbverify": '#!/bin/sh\ngrep -q SIGNED "$3"\n',
    "unsquashfs": '#!/bin/sh\n[ -n "$FAKE_EFI_VFAT" ] || exit 1\nmkdir -p "$3"; : > "$3/efi.vfat"\n',
    "rauc": "#!/bin/sh\nexit 0\n",
}


def cert(d, subj="/O=Example Org/CN=unit db", days=3650, name="db"):
    """A throwaway key pair in d (db.key mode 600, db.crt)."""
    os.makedirs(d, exist_ok=True)
    old = os.umask(0o077)
    try:
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", str(days), "-sha256",
                        "-keyout", os.path.join(d, f"{name}.key"), "-out", os.path.join(d, f"{name}.crt"),
                        "-subj", subj], check=True, capture_output=True)
    finally:
        os.umask(old)
    return os.path.join(d, f"{name}.crt"), os.path.join(d, f"{name}.key")


def gpt(path, parts):
    """A disk image with just a GPT header and entries: parts = [(name, first LBA)]."""
    hdr = bytearray(512)
    hdr[:8] = b"EFI PART"
    struct.pack_into("<QII", hdr, 72, 2, 128, 128)
    table = bytearray(128 * 128)
    for i, (name, lba) in enumerate(parts):
        e = i * 128
        table[e:e + 16] = b"\x01" * 16
        struct.pack_into("<Q", table, e + 32, lba)
        n = name.encode("utf-16-le")
        table[e + 56:e + 56 + len(n)] = n
    with open(path, "wb") as f:
        f.write(bytes(512) + hdr + table)


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.t = os.path.realpath(t.name)
        self.bin = os.path.join(self.t, "bin")
        os.makedirs(self.bin)
        for n, body in STUBS.items():
            p = os.path.join(self.bin, n)
            with open(p, "w") as f:
                f.write(body)
            os.chmod(p, 0o755)
        self.fs = os.path.join(self.t, "fs")
        self.env = {"PATH": self.bin + os.pathsep + os.environ["PATH"], "FAKE_FS": self.fs, "HOME": self.t}

    def sbr(self, *args, **env):
        e = dict(self.env, **env)
        return subprocess.run([sys.executable, "-I", SBR, *args], env=e, capture_output=True, text=True)

    def refused(self, r, why, secret=None):
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn(why, r.stdout + r.stderr)
        if secret:
            self.assertNotIn(secret, r.stdout + r.stderr)       # RS3

    def put(self, offset, path, body):
        p = os.path.join(self.fs, str(offset), path)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(body)


def key_body(key):
    with open(key) as f:
        return "".join(f.read().splitlines()[1:3])


class Keys(Base):
    """RS1-RS4: sbrelease.py keys and throwaway."""

    def setUp(self):
        super().setUp()
        self.sb = os.path.join(self.t, "sb")
        self.crt, self.key = cert(self.sb)
        self.pin = os.path.join(self.t, "pin.crt")
        shutil.copy(self.crt, self.pin)

    def keys(self, mode="release", pin=True):
        return self.sbr("keys", "--dir", self.sb, "--mode", mode, *(["--pin", self.pin] if pin else []))

    def test_rs1_the_pinned_long_lived_key_is_accepted(self):
        r = self.keys()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), self.key)

    def test_rs1_refusals(self):
        secret = key_body(self.key)
        self.refused(self.keys(pin=False), "pinned db certificate", secret)
        os.remove(self.pin)
        self.refused(self.keys(), "not committed", secret)
        cert(os.path.join(self.t, "other"))
        shutil.copy(os.path.join(self.t, "other", "db.crt"), self.pin)
        self.refused(self.keys(), "not the pinned", secret)
        shutil.copy(self.crt, self.pin)
        os.chmod(self.key, 0o644)
        self.refused(self.keys(), "read by other users", secret)
        os.chmod(self.key, 0o600)
        shutil.copy(os.path.join(self.t, "other", "db.key"), self.key)
        os.chmod(self.key, 0o600)
        self.refused(self.keys(), "does not belong", secret)

    def test_rs1_throwaway_and_short_lived_certificates_are_refused(self):
        for subj, days in (("/O=OneMind DEV (throwaway)/CN=dev-db", 3650), ("/O=OneMind TEST/CN=t", 3650),
                           ("/O=Example/CN=throwaway db", 3650), ("/O=Example Org/CN=unit db", 200)):
            with self.subTest(subj=subj, days=days):
                shutil.rmtree(self.sb)
                self.crt, self.key = cert(self.sb, subj, days)
                shutil.copy(self.crt, self.pin)
                self.refused(self.keys(), "throwaway or short-lived", key_body(self.key))

    def test_rs1_the_folder_holds_only_the_named_files(self):
        with open(os.path.join(self.sb, "notes.txt"), "w") as f:
            f.write("x")
        self.refused(self.keys(), "only db.crt, db.key, db.uri")
        os.remove(os.path.join(self.sb, "notes.txt"))
        with open(os.path.join(self.sb, "db.uri"), "w") as f:
            f.write("pkcs11:token=x\n")
        self.refused(self.keys(), "exactly one of db.key")
        os.remove(os.path.join(self.sb, "db.uri"))
        os.remove(self.key)
        self.refused(self.keys(), "exactly one of db.key")
        with open(self.crt, "a") as f:
            f.write("-----BEGIN PRIVATE KEY-----\nAAAA\n-----END PRIVATE KEY-----\n")
        with open(os.path.join(self.sb, "db.uri"), "w") as f:
            f.write("pkcs11:token=x\n")
        self.refused(self.keys(), "holds a private key")

    def test_rs2_a_token_uri_is_one_line_without_a_pin(self):
        os.remove(self.key)
        for body, why in (("pkcs11:token=db;pin-value=1234\n", "carries a PIN"),
                          ("pkcs11:token=db\npkcs11:token=two\n", "one line"),
                          ("file:///tmp/db.key\n", "one line"), ("pkcs11:token=d b\n", "one line")):
            with self.subTest(body=body):
                with open(os.path.join(self.sb, "db.uri"), "w") as f:
                    f.write(body)
                r = self.keys()
                self.refused(r, why)
                self.assertNotIn("1234", r.stdout + r.stderr)

    def test_rs4_a_rehearsal_takes_only_a_throwaway(self):
        self.refused(self.keys("rehearsal"), "throwaway db key only", key_body(self.key))
        d = os.path.join(self.t, "tw")
        r = self.sbr("throwaway", "--dir", d)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(sorted(os.listdir(d)), ["db.crt", "db.key"])
        self.assertEqual(stat.S_IMODE(os.stat(os.path.join(d, "db.key")).st_mode), 0o600)
        subj = subprocess.run(["openssl", "x509", "-in", os.path.join(d, "db.crt"), "-noout", "-subject"],
                              capture_output=True, text=True).stdout
        self.assertIn("throwaway", subj)
        r = self.sbr("keys", "--dir", d, "--mode", "rehearsal")
        self.assertEqual(r.stdout.strip(), os.path.join(d, "db.key"), r.stderr)
        shutil.copy(os.path.join(d, "db.crt"), self.pin)
        self.refused(self.sbr("keys", "--dir", d, "--mode", "release", "--pin", self.pin), "throwaway or short-lived")
        self.refused(self.sbr("throwaway", "--dir", d), "not empty")
        self.refused(self.keys("other"), "release or rehearsal")


class ReadBack(Base):
    """RS5: verify-disk and verify-bundle."""

    def setUp(self):
        super().setUp()
        self.crt, _ = cert(os.path.join(self.t, "sb"))
        self.img = os.path.join(self.t, "disk.img")
        gpt(self.img, [("onemind-esp", 2048), ("onemind-boot-a", 4096), ("onemind-root-a", 8192)])
        self.put(2048 * 512, "EFI/BOOT/BOOTX64.EFI", "uki A SIGNED")
        self.put(4096 * 512, UKIS[0], "uki A SIGNED")
        self.put(4096 * 512, UKIS[1], "uki B SIGNED")

    def disk(self):
        return self.sbr("verify-disk", "--image", self.img, "--cert", self.crt)

    def test_rs5_a_signed_disk_passes(self):
        r = self.disk()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_rs5_disk_refusals(self):
        self.put(4096 * 512, UKIS[1], "uki B unsigned")
        self.refused(self.disk(), "does not verify")
        self.put(4096 * 512, UKIS[1], "uki B SIGNED")
        self.put(2048 * 512, "EFI/BOOT/BOOTX64.EFI", "uki B SIGNED")
        self.refused(self.disk(), "not slot A's signed UKI")
        os.remove(os.path.join(self.fs, str(2048 * 512), "EFI/BOOT/BOOTX64.EFI"))
        self.refused(self.disk(), "missing")
        gpt(self.img, [("onemind-esp", 2048)])
        self.refused(self.disk(), "no onemind-boot-a partition")
        with open(self.img, "wb") as f:
            f.write(bytes(4096))
        self.refused(self.disk(), "no GPT header")

    def test_rs5_bundle(self):
        b = os.path.join(self.t, "b.raucb")
        open(b, "w").close()
        self.put(0, UKIS[0], "SIGNED")
        self.put(0, UKIS[1], "SIGNED")
        r = self.sbr("verify-bundle", "--bundle", b, "--cert", self.crt, FAKE_EFI_VFAT="1")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.refused(self.sbr("verify-bundle", "--bundle", b, "--cert", self.crt), "carries no efi.vfat")
        self.put(0, UKIS[1], "unsigned")
        self.refused(self.sbr("verify-bundle", "--bundle", b, "--cert", self.crt, FAKE_EFI_VFAT="1"), "does not verify")


class Fixture(Base):
    """A copy of the repo's scripts in a temp root, with a stand-in assembler."""
    ASM = r'''import json, os, shutil, sys
a = sys.argv[1:]
log = os.environ["ASM_LOG"]
open(log, "a").write(json.dumps(a) + "\n")
def arg(n):
    return a[a.index(n) + 1] if n in a else None
cmd = a[0]
if cmd in ("tree", "image"):
    t = os.path.join(arg("--work"), "tree")
    os.makedirs(os.path.join(t, "etc", "rauc")); os.makedirs(os.path.join(t, "usr", "lib", "onemind"))
    shutil.copyfile(arg("--keyring"), os.path.join(t, "etc", "rauc", "keyring.pem"))
    route = os.environ.get("STUB_ROUTE") or ("efi" if (arg("--boot") == "efi" or arg("--sb-key")) else "grub")
    open(os.path.join(t, "etc", "rauc", "system.conf"), "w").write(f"compatible=onemind-x86_64-efi-{route}\nbootloader={route}\n")
    open(os.path.join(t, "usr", "lib", "onemind", "packages.txt"), "w").write("pkgs")
if cmd == "image":
    out, v = arg("--out-dir"), arg("--version")
    os.makedirs(out, exist_ok=True)
    shutil.copyfile(os.environ["STUB_GPT"], os.path.join(out, f"onemind-x86_64-efi-{v}.img"))
    open(os.path.join(out, f"onemind-x86_64-efi-{v}.packages.txt"), "w").write("pkgs")
    open(os.path.join(out, "SHA256SUMS"), "w").write("0" * 64 + f"  onemind-x86_64-efi-{v}.img\n")
if cmd == "ext4":
    open(arg("--out"), "w").write("ext4")
if cmd == "bundle":
    open(arg("--out"), "w").write("bundle")
'''

    def setUp(self):
        super().setUp()
        self.root = os.path.join(self.t, "repo")
        for rel in ("os/assemble/release-image.sh", "os/assemble/sbrelease.py", "os/update/build-release.sh",
                    "os/update/check-rauc-keys.sh", "os/update/channel.json", "os/assemble/signer.ext", "os/boards/x86_64-efi/board.yaml"):
            os.makedirs(os.path.join(self.root, os.path.dirname(rel)), exist_ok=True)
            shutil.copy(os.path.join(ROOT, rel), os.path.join(self.root, rel))
        with open(os.path.join(self.root, "os", "assemble", "assemble.py"), "w") as f:
            f.write(self.ASM)
        self.log = os.path.join(self.t, "asm.log")
        self.sb = os.path.join(self.t, "sb")
        self.crt, self.key = cert(self.sb)
        os.makedirs(os.path.join(self.root, "os", "secureboot", "trust"))
        shutil.copy(self.crt, os.path.join(self.root, "os", "secureboot", "trust", "db.crt"))
        self.gpt = os.path.join(self.t, "gpt.img")
        gpt(self.gpt, [("onemind-esp", 2048), ("onemind-boot-a", 4096)])
        self.put(2048 * 512, "EFI/BOOT/BOOTX64.EFI", "uki A SIGNED")
        self.put(4096 * 512, UKIS[0], "uki A SIGNED")
        self.put(4096 * 512, UKIS[1], "uki B SIGNED")
        self.put(0, UKIS[0], "SIGNED")
        self.put(0, UKIS[1], "SIGNED")
        self.env.update(ASM_LOG=self.log, STUB_GPT=self.gpt, FAKE_EFI_VFAT="1")

    def calls(self):
        if not os.path.exists(self.log):
            return []
        with open(self.log) as f:
            return [json.loads(l) for l in f]

    def run_sh(self, script, *args, **env):
        e = dict(self.env, **env)
        e = {k: v for k, v in e.items() if v is not None}
        return subprocess.run(["sh", os.path.join(self.root, script), *args], env=e, capture_output=True, text=True)


class ReleaseImage(Fixture):
    """RS6: os/assemble/release-image.sh on the signed-UKI route."""

    def setUp(self):
        super().setUp()
        self.trust = os.path.join(self.t, "trust")
        os.makedirs(self.trust)
        shutil.copy(self.crt, os.path.join(self.trust, "keyring.pem"))   # any certificate stands in for the CA
        self.out = os.path.join(self.t, "out")

    def run_image(self, **env):
        base = dict(BOARD="x86_64-efi", ROOTFS="/out/rootfs.tar", VERSION=V, TRUSTDIR=self.trust, SECUREBOOT="1",
                    SBDIR=self.sb)
        base.update(env)
        return self.run_sh("os/assemble/release-image.sh", self.out, **base)

    def test_rs6_signs_with_the_db_key_and_reads_it_back(self):
        r = self.run_image()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        a = self.calls()[0]
        self.assertEqual((a[a.index("--sb-key") + 1], a[a.index("--sb-cert") + 1]), (self.key, os.path.join(self.sb, "db.crt")))
        self.assertNotIn("--cert", a)
        self.assertNotIn("--key", a)
        self.assertTrue(os.path.exists(os.path.join(self.out, f"onemind-x86_64-efi-{V}.img")))
        with open(os.path.join(self.out, "db.crt")) as f, open(self.crt) as g:
            self.assertEqual(f.read(), g.read())

    def test_rs6_refusals_come_before_the_assembler(self):
        secret = key_body(self.key)
        for env, why in ((dict(SBDIR=None), "needs the db key in SBDIR"), (dict(SBDIR=self.trust), "two folders"),
                         (dict(SECUREBOOT="0"), "SBDIR with SECUREBOOT=0"), (dict(SECUREBOOT="yes"), "must be 1 or 0"),
                         (dict(REHEARSAL="1"), "throwaway db key only")):
            with self.subTest(env=env):
                r = self.run_image(**env)
                self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
                self.refused(r, why, secret)
                self.assertEqual(self.calls(), [], "the assembler ran")
        os.remove(os.path.join(self.root, "os", "secureboot", "trust", "db.crt"))
        self.refused(self.run_image(), "not committed", secret)
        self.assertEqual(self.calls(), [])

    def test_rs6_a_failed_read_back_or_a_grub_tree_removes_the_image(self):
        img = os.path.join(self.out, f"onemind-x86_64-efi-{V}.img")
        self.put(4096 * 512, UKIS[1], "uki B unsigned")
        self.refused(self.run_image(), "image removed")
        self.assertFalse(os.path.exists(img))
        self.assertFalse(os.path.exists(os.path.join(self.out, "SHA256SUMS")))
        self.put(4096 * 512, UKIS[1], "uki B SIGNED")
        self.refused(self.run_image(STUB_ROUTE="grub"), "not on the signed-UKI route")
        self.assertFalse(os.path.exists(img))

    def test_rs6_a_rehearsal_signs_with_a_throwaway(self):
        tw = os.path.join(self.t, "tw")
        self.assertEqual(self.sbr("throwaway", "--dir", tw).returncode, 0)
        r = self.run_image(SBDIR=tw, REHEARSAL="1")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("rehearsal db key", r.stdout)


class BuildRelease(Fixture):
    """RS7: os/update/build-release.sh on the signed-UKI route."""

    def setUp(self):
        super().setUp()
        self.keydir = os.path.join(self.t, "keys")
        # build-release.sh's names: signer.pem + signer.key + keyring.pem. Since main's rv8 F4 a release needs keyring.pem =
        # a RAUC CA the signer chains to (os/update/check-rauc-keys.sh), so the fixture is a throwaway CA and a leaf signer.
        k = self.keydir
        os.makedirs(k, exist_ok=True)
        ssl = lambda *a: subprocess.run(["openssl", *a], check=True, capture_output=True)
        ssl("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "365", "-sha256", "-keyout", os.path.join(k, "ca.key"),
            "-out", os.path.join(k, "keyring.pem"), "-subj", "/O=Example Org/CN=unit rauc ca",
            "-addext", "basicConstraints=critical,CA:TRUE", "-addext", "keyUsage=critical,keyCertSign,cRLSign")
        ssl("req", "-newkey", "rsa:2048", "-nodes", "-sha256", "-keyout", os.path.join(k, "signer.key"),
            "-out", os.path.join(k, "signer.csr"), "-subj", "/O=Example Org/CN=unit rauc signer")
        ssl("x509", "-req", "-in", os.path.join(k, "signer.csr"), "-CA", os.path.join(k, "keyring.pem"),
            "-CAkey", os.path.join(k, "ca.key"), "-CAcreateserial", "-days", "365", "-sha256",
            "-out", os.path.join(k, "signer.pem"), "-extfile", os.path.join(ROOT, "os", "assemble", "signer.ext"))
        for f in ("ca.key", "signer.csr", "keyring.srl"):
            if os.path.exists(os.path.join(k, f)):
                os.remove(os.path.join(k, f))
        self.rel = os.path.join(self.t, "rel")

    def run_rel(self, **env):
        base = dict(BOARD="x86_64-efi", ROOTFS="/out/rootfs.tar", VERSION=V, SNAPSHOT="20261112T025704Z")
        base.update(env)
        return self.run_sh("os/update/build-release.sh", self.rel, **base)

    def test_rs7_refusals_come_before_anything_is_built(self):
        secret = key_body(self.key)
        for env, why in ((dict(KEYDIR=self.keydir), "needs the db key (SBDIR)"),
                         (dict(SBDIR=self.sb), "on a dry run"),
                         (dict(SBDIR=self.sb, SECUREBOOT="0", KEYDIR=self.keydir), "GRUB-route build"),
                         (dict(SECUREBOOT="2"), "must be 1 or 0")):
            with self.subTest(env=env):
                r = self.run_rel(**env)
                self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
                self.refused(r, why, secret)
                self.assertEqual(self.calls(), [], "a build step ran")
                self.assertFalse(os.path.exists(self.rel))
        tw = os.path.join(self.t, "tw")
        self.sbr("throwaway", "--dir", tw)
        self.refused(self.run_rel(KEYDIR=self.keydir, SBDIR=tw), "throwaway or short-lived", secret)
        self.assertEqual(self.calls(), [])

    def test_rs7_a_release_builds_the_efi_tree_and_signed_bundle(self):
        r = self.run_rel(KEYDIR=self.keydir, SBDIR=self.sb)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        tree, _, bundle = self.calls()
        self.assertEqual(tree[tree.index("--boot") + 1], "efi")
        self.assertEqual((bundle[bundle.index("--sb-key") + 1], bundle[bundle.index("--sb-cert") + 1]),
                         (self.key, os.path.join(self.sb, "db.crt")))
        self.assertIn("--work", bundle)
        b = f"onemind-x86_64-efi-{V}"
        with open(os.path.join(self.rel, f"{b}.db.crt")) as f, open(self.crt) as g:
            self.assertEqual(f.read(), g.read())
        with open(os.path.join(self.rel, "release-x86_64-efi.json")) as f:
            rec = json.load(f)
        self.assertEqual((rec["boot_route"], rec["dry_run"]), ("efi", False))

    def test_rs7_unverified_uki_removes_the_bundle(self):
        self.put(0, UKIS[1], "unsigned")
        self.refused(self.run_rel(KEYDIR=self.keydir, SBDIR=self.sb), "bundle removed")
        self.assertFalse(os.path.exists(os.path.join(self.rel, f"onemind-x86_64-efi-{V}.raucb")))

    def test_rs7_a_dry_run_signs_with_a_throwaway_and_grub_stays_grub(self):
        r = self.run_rel()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("throwaway db key", r.stdout)
        tree, _, bundle = self.calls()
        self.assertEqual(tree[tree.index("--boot") + 1], "efi")
        self.assertIn("throwaway", subprocess.run(["openssl", "x509", "-noout", "-subject", "-in",
                      os.path.join(self.rel, f"onemind-x86_64-efi-{V}.db.crt")], capture_output=True, text=True).stdout)
        os.remove(self.log)
        shutil.rmtree(self.rel)
        r = self.run_rel(SECUREBOOT="0", KEYDIR=self.keydir)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        tree, _, bundle = self.calls()
        self.assertEqual(tree[tree.index("--boot") + 1], "grub")
        self.assertNotIn("--sb-key", bundle)


def jobs(text):
    body = text.split("\njobs:\n", 1)[1]
    parts = re.split(r"(?m)^  ([a-z][a-z0-9_-]*):\s*$", body)
    return dict(zip(parts[1::2], parts[2::2]))


class Workflows(unittest.TestCase):
    """RS8: only main can read the db key."""
    SECRET = re.compile(r"ONEMIND_SB_DB_(KEY|CERT)")

    def test_rs8_only_the_security_nightly_names_the_db_key(self):
        for name in sorted(os.listdir(WORKFLOWS)):
            if name.endswith((".yml", ".yaml")) and name != "security-nightly.yml":
                with open(os.path.join(WORKFLOWS, name)) as f:
                    self.assertNotRegex(f.read(), self.SECRET, name)

    def test_rs8_each_job_checks_the_branch_policy_before_reading_the_key(self):
        with open(os.path.join(WORKFLOWS, "security-nightly.yml")) as f:
            text = f.read()
        found = {j for j, body in jobs(text).items() if self.SECRET.search(body)}
        self.assertEqual(found, {"build", "installer"})
        wf = yaml.safe_load(text)["jobs"]
        gates = {"build": "env.PUBLISH == 'true'", "installer": "steps.payload.outputs.mode == 'release'"}
        for j in sorted(found):
            with self.subTest(job=j):
                job = wf[j]
                self.assertEqual(job["environment"], "secureboot-signing")
                steps = job["steps"]
                reads = [i for i, s in enumerate(steps) if self.SECRET.search(json.dumps(s.get("env", {})))]
                self.assertEqual(len(reads), 1)
                checks = [i for i, s in enumerate(steps)
                          if "scripts/release/check-env-policy.py --env secureboot-signing --branch main" in s.get("run", "")]
                self.assertTrue(checks and checks[0] < reads[0], "the branch-policy check must come first")
                # The check runs on every run of the job (only the x86_64-efi leg of build reads the key).
                cond = steps[checks[0]].get("if")
                self.assertIn(cond, (None, "matrix.board == 'x86_64-efi'"))
                self.assertIn(gates[j], steps[reads[0]]["if"])
                if cond:
                    self.assertIn(cond, steps[reads[0]]["if"])
                self.assertIn("umask 077", steps[reads[0]]["run"])
                self.assertTrue(any(s.get("if") == "always()" and 'rm -rf' in s.get("run", "") and "sbkeys" in s["run"]
                                    for s in steps[reads[0]:]), "no always() step removes the key folder")

    def test_rs8_release_yml_promotes_bytes_and_holds_no_db_key(self):
        with open(os.path.join(WORKFLOWS, "release.yml")) as f:
            text = f.read()
        self.assertNotRegex(text, self.SECRET)
        self.assertNotIn("secureboot-signing", text)


class EnvPolicy(Base):
    """RS9: scripts/release/check-env-policy.py."""
    GOOD_ENV = {"name": "secureboot-signing",
                "deployment_branch_policy": {"protected_branches": False, "custom_branch_policies": True}}
    GOOD_POL = {"branch_policies": [{"name": "main", "type": "branch"}]}

    def check(self, env=None, pol=None, ref="refs/heads/main"):
        ef, pf = os.path.join(self.t, "env.json"), os.path.join(self.t, "pol.json")
        with open(ef, "w") as f:
            json.dump(self.GOOD_ENV if env is None else env, f)
        with open(pf, "w") as f:
            json.dump(self.GOOD_POL if pol is None else pol, f)
        return subprocess.run([sys.executable, "-I", POLICY, "--env", "secureboot-signing", "--branch", "main",
                               "--ref", ref, "--env-json", ef, "--policies-json", pf], capture_output=True, text=True)

    def test_rs9_main_only_passes(self):
        r = self.check()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("ok:", r.stdout)

    def test_rs9_everything_else_is_refused(self):
        dbp = self.GOOD_ENV["deployment_branch_policy"]
        cases = [
            (dict(ref="refs/heads/train/lane-s"), "this run is on"),
            (dict(ref="refs/pull/1/merge"), "this run is on"),
            (dict(env={"name": "secureboot-signing", "deployment_branch_policy": None}), "no deployment branch policy"),
            (dict(env={"name": "secureboot-signing", "deployment_branch_policy": dict(dbp, protected_branches=True,
                                                                                       custom_branch_policies=False)}),
             "selected branches"),
            (dict(env=dict(self.GOOD_ENV, name="release")), "answered for environment"),
            (dict(pol={"branch_policies": [{"name": "main", "type": "branch"}, {"name": "dev", "type": "branch"}]}),
             "exactly the branch main"),
            (dict(pol={"branch_policies": [{"name": "ma*", "type": "branch"}]}), "exactly the branch main"),
            (dict(pol={"branch_policies": [{"name": "main", "type": "tag"}]}), "exactly the branch main"),
            (dict(pol={}), "no branch policy list"),
        ]
        for kw, why in cases:
            with self.subTest(kw=kw):
                self.refused(self.check(**kw), why)


def load_payload():
    import importlib.util
    spec = importlib.util.spec_from_file_location("ip", os.path.join(ROOT, "scripts", "release", "installer-payload.py"))
    ip = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ip)
    return ip


class StickPayload(Base):
    """RS10: installer-payload.py picks the stick's Secure Boot files for a signed-UKI release."""

    def setUp(self):
        super().setUp()
        self.ip = load_payload()
        self.rel, self.trust = os.path.join(self.t, "rel"), os.path.join(self.t, "trust")
        os.makedirs(self.rel)
        self.crt, self.key = cert(os.path.join(self.t, "sb"))
        os.makedirs(self.trust)
        shutil.copy(self.crt, os.path.join(self.trust, "db.crt"))
        with open(os.path.join(self.trust, "db.auth"), "wb") as f:
            f.write(b"\x00auth")

    def record(self, route="efi", dry=False, crt=True):
        rec = {"schema": "onemind.release/v1", "board": "x86_64-efi", "version": V, "boot_route": route, "dry_run": dry}
        with open(os.path.join(self.rel, "release-x86_64-efi.json"), "w") as f:
            json.dump(rec, f)
        shutil.copy(self.crt, os.path.join(self.rel, f"onemind-x86_64-efi-{V}.keyring.pem"))
        if crt:
            shutil.copy(self.crt, os.path.join(self.rel, f"onemind-x86_64-efi-{V}.db.crt"))

    def main(self, *extra):
        out = []
        with unittest.mock.patch("builtins.print", lambda *a: out.append(" ".join(map(str, a)))):
            self.ip.main(["--release-dir", self.rel, "--version", V, "--publish", "true",
                          "--trust-dir", os.path.join(self.t, "k"), *extra])
        return out

    def test_rs10_the_pinned_certificate_and_enrolment_files_are_picked(self):
        self.record()
        files = self.ip.secureboot_files(self.rel, "x86_64-efi", V, trust=self.trust)
        self.assertEqual(files, {"db.crt": os.path.join(self.trust, "db.crt"), "db.auth": os.path.join(self.trust, "db.auth")})

    def test_rs10_refusals(self):
        self.record()
        cert(os.path.join(self.t, "other"))
        shutil.copy(os.path.join(self.t, "other", "db.crt"), os.path.join(self.rel, f"onemind-x86_64-efi-{V}.db.crt"))
        with self.assertRaisesRegex(SystemExit, "another db certificate"):
            self.ip.secureboot_files(self.rel, "x86_64-efi", V, trust=self.trust)
        os.remove(os.path.join(self.rel, f"onemind-x86_64-efi-{V}.db.crt"))
        with self.assertRaisesRegex(SystemExit, "is missing"):
            self.ip.secureboot_files(self.rel, "x86_64-efi", V, trust=self.trust)
        self.record()
        with self.assertRaisesRegex(SystemExit, "not committed"):
            self.ip.secureboot_files(self.rel, "x86_64-efi", V, trust=os.path.join(self.t, "empty"))
        with self.assertRaisesRegex(SystemExit, "needs --secureboot-dir"):
            self.main()
        sbd = os.path.join(self.t, "sbd")
        os.makedirs(sbd)
        open(os.path.join(sbd, "x"), "w").close()
        with self.assertRaisesRegex(SystemExit, "not empty"):
            self.main("--secureboot-dir", sbd)

    def test_rs10_a_grub_release_or_a_dry_run_copies_nothing(self):
        sbd = os.path.join(self.t, "sbd")
        self.record(route="grub", crt=False)
        self.assertEqual(self.main("--secureboot-dir", sbd), ["mode=release"])
        self.assertFalse(os.path.exists(sbd))
        self.record(dry=True, crt=False)
        out = []
        with unittest.mock.patch("builtins.print", lambda *a: out.append(" ".join(map(str, a)))):
            self.ip.main(["--release-dir", self.rel, "--version", V, "--publish", "false",
                          "--trust-dir", os.path.join(self.t, "k2"), "--secureboot-dir", sbd])
        self.assertEqual(out, ["mode=dev"])
        self.assertFalse(os.path.exists(sbd))


class StickFiles(unittest.TestCase):
    """RS10: the stick carries the public Secure Boot files, never a key."""

    def test_rs10_build_sh_takes_only_public_names(self):
        with open(os.path.join(ROOT, "os", "boards", "installer-x86_64", "build.sh")) as f:
            t = f.read()
        names = re.search(r'SBNAMES=" (.*) "', t).group(1).split()
        self.assertEqual(sorted(names), sorted(["db.crt", "PK.crt", "KEK.crt", "PK.esl", "KEK.esl", "db.esl",
                                                "PK.auth", "KEK.auth", "db.auth"]))
        self.assertFalse([n for n in names if n.endswith((".key", ".uri", ".pem"))])
        self.assertIn("grep -q 'PRIVATE KEY'", t)
        self.assertEqual(sorted(("db.crt",) + load_payload().ENROL), sorted(names))


if __name__ == "__main__":
    unittest.main()
