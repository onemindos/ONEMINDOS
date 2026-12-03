# SPDX-License-Identifier: Apache-2.0
"""The RAUC CA and yearly signer (rv8 F1, F4; os/update/KEYS.md decision 1 = option B).

- scripts/rauc-ca.sh: rehearse (throwaway keys; a network route needs an explicit override and then warns), the real
  ca / signer commands typed at a terminal (a pseudo-terminal here, throwaway passphrase), and its refusals.
- os/update/check-rauc-keys.sh: the release check (keyring = the CA, never the signer; the signer chains, 30+ days).
- os/update/build-release.sh and security-nightly.yml's rauc-keys step refuse release keys without the CA keyring.
Throwaway keys in temp directories only; needs openssl. Run: python3 -I -m unittest discover -s os/update/tests"""
import fcntl, os, re, select, shutil, subprocess, sys, tempfile, termios, textwrap, time, unittest

REPO = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
CA_SH = os.path.join(REPO, "scripts", "rauc-ca.sh")
CHECK = os.path.join(REPO, "os", "update", "check-rauc-keys.sh")
PASS = "throwaway-test-passphrase"


def openssl(*a, cwd):
    subprocess.run(["openssl", *a], cwd=cwd, check=True, capture_output=True)


@unittest.skipUnless(shutil.which("openssl") and sys.platform.startswith("linux"), "needs openssl on Linux")
class RaucCa(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        self.bin = os.path.join(self.d, "bin")          # a stand-in `ip`: the network state is what the test says
        os.makedirs(self.bin)
        with open(os.path.join(self.bin, "ip"), "w") as f:
            f.write('#!/bin/sh\n[ "$1" = -4 ] && [ -n "${FAKE_ROUTE:-}" ] && echo "default dev eth0"\nexit 0\n')
        os.chmod(os.path.join(self.bin, "ip"), 0o755)

    def env(self, online=False, **extra):
        env = {k: v for k, v in os.environ.items()
               if k not in ("CI", "GITHUB_ACTIONS", "ONEMIND_RAUC_REHEARSAL_ONLINE", "ONEMIND_CEREMONY_ALLOW_NETWORK")}
        env.update(PATH=self.bin + os.pathsep + env.get("PATH", "/usr/bin:/bin"), FAKE_ROUTE="1" if online else "", **extra)
        return env

    def run_ca(self, *args, **kw):
        return subprocess.run(["sh", CA_SH, *args], env=self.env(**kw), capture_output=True, text=True, stdin=subprocess.DEVNULL)

    def run_tty(self, *args, passphrase=PASS, **kw):
        """Run with a terminal, as Zeus does: every openssl passphrase prompt gets <passphrase>."""
        master, slave = os.openpty()
        p = subprocess.Popen(["sh", CA_SH, *args], stdin=slave, stdout=slave, stderr=slave, env=self.env(**kw),
                             preexec_fn=lambda: (os.setsid(), fcntl.ioctl(0, termios.TIOCSCTTY, 0)))
        os.close(slave)
        out, answered, end = b"", 0, time.time() + 120
        while time.time() < end:
            if select.select([master], [], [], 0.2)[0]:
                try:
                    chunk = os.read(master, 4096)
                except OSError:
                    break
                if not chunk:
                    break
                out += chunk
                while answered < out.lower().count(b"phrase"):
                    os.write(master, passphrase.encode() + b"\n"); answered += 1
            elif p.poll() is not None:
                break
        os.close(master)
        return p.wait(timeout=30), out.decode(errors="replace")

    def cert(self, path, *opts):
        return subprocess.run(["openssl", "x509", "-in", path, "-noout", *opts], capture_output=True, text=True).stdout

    def test_rehearsal_on_a_network_needs_the_override_and_then_warns(self):
        r = self.run_ca("rehearse", os.path.join(self.d, "r1"), online=True)
        self.assertEqual(r.returncode, 2)
        self.assertIn("ONEMIND_RAUC_REHEARSAL_ONLINE=yes", r.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.d, "r1")))
        r = self.run_ca("rehearse", os.path.join(self.d, "r2"), online=True, ONEMIND_RAUC_REHEARSAL_ONLINE="yes")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("WARNING", r.stderr)
        self.assertIn("REHEARSAL PASSED", r.stderr)
        r = self.run_ca("rehearse", os.path.join(self.d, "r3"))                 # offline: no warning, no override
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("WARNING", r.stderr)
        self.assertEqual(self.run_ca("rehearse", os.path.join(self.d, "r3")).returncode, 2)   # never reuse a folder

    def test_the_real_commands_refuse_ci_a_network_and_no_terminal(self):
        for var in ("CI", "GITHUB_ACTIONS"):
            r = self.run_ca("rehearse", os.path.join(self.d, "ci"), **{var: "true"})
            self.assertEqual(r.returncode, 1)
            self.assertIn("never in CI", r.stderr)
        r = self.run_ca("ca", os.path.join(self.d, "ca"), online=True, ONEMIND_RAUC_REHEARSAL_ONLINE="yes")
        self.assertEqual(r.returncode, 2)                                    # the override is for rehearsals only
        self.assertIn("network route", r.stderr)
        r = self.run_ca("ca", os.path.join(self.d, "ca"))
        self.assertEqual(r.returncode, 2)
        self.assertIn("terminal", r.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.d, "ca")))

    def test_the_real_commands_share_the_tuf_offline_rule_and_its_override(self):
        # Second review V-1611-3: one rule for both ceremony scripts (scripts/ceremony-offline.sh). Without the
        # override a network refuses; with ONEMIND_CEREMONY_ALLOW_NETWORK=yes the network check warns and the next
        # check (a terminal) is reached, so no key is made here either way.
        for cmd in (("ca", os.path.join(self.d, "ca")), ("signer", os.path.join(self.d, "ca"), os.path.join(self.d, "s"), "2027")):
            r = self.run_ca(*cmd, online=True)
            self.assertEqual(r.returncode, 2)
            self.assertIn("refusing: this machine has a network route", r.stderr)
            r = self.run_ca(*cmd, online=True, ONEMIND_CEREMONY_ALLOW_NETWORK="yes")
            self.assertEqual(r.returncode, 2)
            self.assertIn("ONEMIND_CEREMONY_ALLOW_NETWORK=yes", r.stderr)
            self.assertIn("terminal", r.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.d, "ca")))

    def test_the_real_ca_and_signer_typed_at_a_terminal(self):
        ca, sg = os.path.join(self.d, "ca"), os.path.join(self.d, "signer")
        rc, out = self.run_tty("ca", ca)
        self.assertEqual(rc, 0, out)
        self.assertIn("RAUC CA (write on the sheet): sha256 Fingerprint=", out)
        with open(os.path.join(ca, "rauc-ca.key")) as f:
            self.assertIn("BEGIN ENCRYPTED PRIVATE KEY", f.read())
        self.assertNotIn(PASS, out)
        self.assertRegex(self.cert(os.path.join(ca, "rauc-ca.pem"), "-ext", "basicConstraints"), r"critical\s+CA:TRUE")
        rc, out = self.run_tty("signer", ca, sg, "2026", passphrase="not-the-passphrase")
        self.assertEqual(rc, 1, out)
        self.assertIn("nothing was kept", out)
        self.assertEqual(os.listdir(sg), [])
        rc, out = self.run_tty("signer", ca, sg, "2026")
        self.assertEqual(rc, 0, out)
        self.assertEqual(sorted(os.listdir(sg)), ["signer.key", "signer.pem"])       # no CSR or serial left behind
        with open(os.path.join(sg, "signer.key")) as f:
            self.assertNotIn("ENCRYPTED", f.read())                                  # the CI secret is a plain key
        self.assertIn("CN = OneMind release signer 2026", self.cert(os.path.join(sg, "signer.pem"), "-subject"))
        self.assertEqual(self.run_ca("check", os.path.join(ca, "rauc-ca.pem"), os.path.join(sg, "signer.pem")).returncode, 0)
        rc, out = self.run_tty("signer", ca, sg, "2027")
        self.assertEqual(rc, 2, out)                                                 # never overwrites
        self.assertIn("refusing to overwrite", out)


@unittest.skipUnless(shutil.which("openssl"), "needs openssl")
class ReleaseCheck(unittest.TestCase):
    """os/update/check-rauc-keys.sh, the gate before publishing, on throwaway certificates."""

    @classmethod
    def setUpClass(cls):
        cls.d = tempfile.mkdtemp()
        d = cls.d
        for ca in ("ca", "other"):
            openssl("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", f"{ca}.key", "-out", f"{ca}.pem", "-days", "3650",
                    "-config", "/dev/null", "-subj", f"/CN={ca}", "-addext", "basicConstraints=critical,CA:TRUE",
                    "-addext", "keyUsage=critical,keyCertSign,cRLSign", cwd=d)
        ext = os.path.join(REPO, "os", "assemble", "signer.ext")
        for name, ca, days in (("signer", "ca", "365"), ("short", "ca", "10"), ("foreign", "other", "365")):
            openssl("req", "-newkey", "rsa:2048", "-nodes", "-keyout", f"{name}.key", "-out", f"{name}.csr", "-config", "/dev/null",
                    "-subj", f"/CN={name}", cwd=d)
            openssl("x509", "-req", "-in", f"{name}.csr", "-CA", f"{ca}.pem", "-CAkey", f"{ca}.key", "-CAcreateserial",
                    "-days", days, "-extfile", ext, "-out", f"{name}.pem", cwd=d)
        openssl("req", "-x509", "-key", "signer.key", "-out", "selfsigned.pem", "-days", "365", "-config", "/dev/null",
                "-subj", "/CN=signer", cwd=d)                                   # option C: the signer's own key as "CA"
        with open(os.path.join(d, "two.pem"), "w") as f:
            for n in ("ca.pem", "other.pem"):
                with open(os.path.join(d, n)) as g:
                    f.write(g.read())

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.d, True)

    def check(self, keyring, signer, *days):
        p = lambda n: os.path.join(self.d, n)
        return subprocess.run(["sh", CHECK, p(keyring), p(signer), *days], capture_output=True, text=True)

    def test_the_ca_and_its_signer_pass(self):
        r = self.check("ca.pem", "signer.pem")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("ok: keyring is the RAUC CA", r.stdout)

    def test_everything_but_the_ca_as_keyring_is_refused(self):
        for keyring, signer, why in (("signer.pem", "signer.pem", "IS the signer"), ("selfsigned.pem", "signer.pem", "share one key pair"),
                                     ("signer.pem", "signer.pem", "not a CA"), ("other.pem", "signer.pem", "does not verify"),
                                     ("ca.pem", "short.pem", "expires within 30 days"), ("two.pem", "signer.pem", "exactly one"),
                                     ("ca.pem", "ca.pem", "IS the signer")):
            r = self.check(keyring, signer)
            self.assertEqual(r.returncode, 1, (keyring, signer))
            self.assertIn(why, r.stderr, (keyring, signer))
        self.assertEqual(self.check("ca.pem", "signer.pem", "400").returncode, 1)   # the 60-day warning uses the same check
        self.assertEqual(self.check("ca.pem", "signer.key").returncode, 2)          # a private key is never read
        self.assertEqual(self.check("missing.pem", "signer.pem").returncode, 2)

    def keydir(self, keyring):
        k = tempfile.mkdtemp(dir=self.d)
        for n in ("signer.pem", "signer.key"):
            shutil.copy(os.path.join(self.d, n), os.path.join(k, n))
        if keyring:
            shutil.copy(os.path.join(self.d, keyring), os.path.join(k, "keyring.pem"))
        return k

    def build_release(self, **env):
        base = dict(os.environ, ROOTFS="/nonexistent.tar", VERSION="0.1.0", SNAPSHOT="20261201T000000Z")
        return subprocess.run(["sh", os.path.join(REPO, "os", "update", "build-release.sh"), os.path.join(self.d, "out")],
                              env=dict(base, **env), capture_output=True, text=True)

    def test_build_release_refuses_release_keys_without_the_ca(self):
        # On every route that reaches the RAUC key check: a GRUB board (vm), x86_64-efi on the GRUB route (SECUREBOOT=0),
        # and the security nightly's split x86_64-efi stage (STAGE=prepare: no db key there, see security-nightly.yml).
        # The default x86_64-efi release also needs the db key; that refusal is checked separately below.
        routes = (dict(BOARD="vm"), dict(BOARD="x86_64-efi", SECUREBOOT="0"),
                  dict(BOARD="x86_64-efi", STAGE="prepare", UKIOUT=os.path.join(self.d, "uki")))
        for route in routes:
            for keyring, why in ((None, "without keyring.pem"), ("signer.pem", "IS the signer"), ("other.pem", "does not verify")):
                with self.subTest(route=route, keyring=keyring):
                    r = self.build_release(KEYDIR=self.keydir(keyring), **route)
                    self.assertEqual(r.returncode, 1, r.stderr)
                    self.assertIn(why, r.stderr)
                    self.assertFalse(os.path.exists(os.path.join(self.d, "out")))   # refused before anything is built
                    self.assertFalse(os.path.exists(os.path.join(self.d, "uki")))

    def test_build_release_of_the_uki_route_still_needs_the_db_key(self):
        # Lane S (D-019): an x86_64-efi release in one go without SBDIR is refused, whatever the RAUC keys are.
        for keyring in (None, "ca.pem"):
            with self.subTest(keyring=keyring):
                r = self.build_release(BOARD="x86_64-efi", KEYDIR=self.keydir(keyring))
                self.assertEqual(r.returncode, 2, r.stderr)
                self.assertIn("needs the db key (SBDIR)", r.stderr)
                self.assertFalse(os.path.exists(os.path.join(self.d, "out")))

    def rauc_keys_step(self, **secrets):
        with open(os.path.join(REPO, ".github", "workflows", "security-nightly.yml")) as f:
            wf = f.read()
        job = wf.split("\n  rauc-keys:\n", 1)[1].split("\n  decide:\n", 1)[0]
        script = textwrap.dedent(re.match(r"((?:(?: {10}.*)?\n)*)", job.split("        run: |\n", 1)[1]).group(1))
        out = os.path.join(tempfile.mkdtemp(dir=self.d), "out")
        env = dict(os.environ, HAVE_KEY="true", RAUC_CERT="", RAUC_KEYRING="", GITHUB_OUTPUT=out, GITHUB_STEP_SUMMARY=out + ".md")
        for k, n in secrets.items():
            with open(os.path.join(self.d, n)) as f:
                env[k] = f.read()
        r = subprocess.run(["bash", "-e", "-c", script], cwd=REPO, env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(out) as f:
            return f.read().strip()

    def test_the_workflow_reports_each_state_to_decide(self):
        self.assertEqual(self.rauc_keys_step(RAUC_CERT="signer.pem", RAUC_KEYRING="ca.pem"), "state=ok")
        self.assertEqual(self.rauc_keys_step(RAUC_CERT="signer.pem"), "state=no-keyring")
        self.assertEqual(self.rauc_keys_step(RAUC_CERT="signer.pem", RAUC_KEYRING="signer.pem"), "state=bad")
        self.assertEqual(self.rauc_keys_step(), "state=absent")


if __name__ == "__main__":
    unittest.main()
