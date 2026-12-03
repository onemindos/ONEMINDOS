# SPDX-License-Identifier: Apache-2.0
"""Signing upkeep after the first ceremony (final review 2 on rv8):
F13 the RAUC signer and CA expiry is watched; F14 a renewed TUF root reaches the channel without a rebuild;
F17 the release stick is attached to its release with signed checksums; F19 the offline clock is checked;
F9 the transfer drive works with a Mac (age files on exFAT); F10 the public ceremony evidence is kept in the repo.

Run: python3 -I -m unittest test/unit/test_signing_upkeep.py (stdlib + openssl; throwaway certificates only).
"""
import os
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
NIGHTLY = os.path.join(ROOT, ".github", "workflows", "security-nightly.yml")
SUMS = os.path.join(ROOT, "scripts", "release", "installer-sums.sh")
EXPIRY = os.path.join(ROOT, "os", "update", "cert-expiry.sh")
CLOCK = os.path.join(ROOT, "os", "update", "clock-check.sh")
RECORDS = os.path.join(ROOT, "os", "update", "ceremony-records")
HAVE_OPENSSL = shutil.which("openssl") is not None


def read(*p):
    with open(os.path.join(ROOT, *p)) as f:
        return f.read()


def jobs():
    body = read(NIGHTLY).split("\njobs:\n", 1)[1]
    parts = re.split(r"(?m)^  ([a-z][a-z0-9_-]*):\s*$", body)
    return dict(zip(parts[1::2], parts[2::2]))


def run(*cmd, cwd=None, env=None):
    return subprocess.run(list(cmd), cwd=cwd, env=env, capture_output=True, text=True)


class Certs:
    """A throwaway RAUC CA and a signer issued by it (os/assemble/signer.ext), like scripts/rauc-ca.sh makes."""

    def __init__(self, d, signer_days=365, ca_days=3650, name="ca"):
        self.ca, self.ca_key = os.path.join(d, f"{name}.pem"), os.path.join(d, f"{name}.key")
        self.signer, self.key = os.path.join(d, f"{name}-signer.pem"), os.path.join(d, f"{name}-signer.key")
        run("openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", self.ca_key, "-out", self.ca,
            "-days", str(ca_days), "-subj", f"/CN=throwaway {name}", "-addext", "basicConstraints=critical,CA:TRUE",
            "-addext", "keyUsage=critical,keyCertSign")
        csr = os.path.join(d, f"{name}.csr")
        run("openssl", "req", "-newkey", "rsa:2048", "-nodes", "-keyout", self.key, "-out", csr, "-subj", "/CN=signer")
        run("openssl", "x509", "-req", "-in", csr, "-CA", self.ca, "-CAkey", self.ca_key, "-CAcreateserial",
            "-days", str(signer_days), "-extfile", os.path.join(ROOT, "os", "assemble", "signer.ext"), "-out", self.signer)


@unittest.skipUnless(HAVE_OPENSSL, "needs openssl")
class SignedInstallerSums(unittest.TestCase):
    """F17: scripts/release/installer-sums.sh sign (CI) and verify (anyone, against the committed CA)."""

    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        self.c = Certs(self.d)
        self.stick = os.path.join(self.d, "stick")
        os.makedirs(self.stick)
        shutil.copy(self.c.ca, os.path.join(self.stick, "release-ca.cert.pem"))
        with open(os.path.join(self.stick, "onemind-installer-x86_64-0.1.2.img.xz"), "w") as f:
            f.write("stick")

    def sign(self, signer=None, key=None):
        return run("sh", SUMS, "sign", self.stick, signer or self.c.signer, key or self.c.key)

    def test_signed_sums_verify_against_the_ca_and_cover_the_stick_and_the_ca_file(self):
        r = self.sign()
        self.assertEqual(r.returncode, 0, r.stderr)
        listed = read(self.stick, "installer-SHA256SUMS")
        self.assertIn("onemind-installer-x86_64-0.1.2.img.xz", listed)
        self.assertIn("release-ca.cert.pem", listed)
        self.assertNotIn("PRIVATE", read(self.stick, "installer-SHA256SUMS.p7s"))
        v = run("sh", SUMS, "verify", self.stick, self.c.ca)
        self.assertEqual(v.returncode, 0, v.stdout + v.stderr)
        self.assertIn("ok:", v.stdout)

    def test_a_changed_stick_or_another_ca_fails(self):
        self.assertEqual(self.sign().returncode, 0)
        other = Certs(self.d, name="other")
        r = run("sh", SUMS, "verify", self.stick, other.ca)
        self.assertEqual(r.returncode, 1)
        self.assertIn("does not verify", r.stderr)
        with open(os.path.join(self.stick, "onemind-installer-x86_64-0.1.2.img.xz"), "a") as f:
            f.write("tampered")
        r = run("sh", SUMS, "verify", self.stick, self.c.ca)
        self.assertEqual(r.returncode, 1)
        self.assertIn("does not match", r.stderr)

    def test_a_signer_of_another_ca_is_refused_before_signing(self):
        other = Certs(self.d, name="other")
        r = self.sign(other.signer, other.key)
        self.assertEqual(r.returncode, 1)
        self.assertIn("does not chain", r.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.stick, "installer-SHA256SUMS.p7s")))

    def test_the_key_is_never_printed(self):
        r = self.sign()
        self.assertNotIn("PRIVATE KEY", r.stdout + r.stderr)


class InstallerJobs(unittest.TestCase):
    """F17 wiring: sign in rauc-signing, attach with write access but no secret, both only on publishing runs."""

    def test_sign_and_attach_run_only_when_publishing_and_after_the_channel(self):
        j = jobs()
        sign, attach = j["installer-sign"], j["installer-attach"]
        for t in (sign, attach):
            self.assertIn("if: needs.decide.outputs.publish == 'true'", t)
        self.assertRegex(sign, r"(?m)^    needs: \[decide, installer\]$")
        self.assertRegex(attach, r"(?m)^    needs: \[decide, publish, installer-sign\]$")
        self.assertRegex(sign, r"(?m)^    environment: rauc-signing\b")
        self.assertNotIn("contents: write", sign)
        self.assertNotIn("secrets.", attach)
        self.assertNotIn("environment:", attach)
        self.assertIn("scripts/release/installer-sums.sh sign", sign)
        self.assertIn("name: installer-security-x86_64-release", sign)    # never the dev stick
        self.assertIn("RELEASE-keyed stick of security build $VERSION", sign)
        self.assertIn("scripts/release/installer-sums.sh verify", attach)
        up = attach[attach.index("gh release upload"):]
        for f in ("onemind-installer-*.img.xz", "release-ca.cert.pem", "installer-SHA256SUMS\"", "installer-SHA256SUMS.p7s"):
            self.assertIn(f, up)
        self.assertIn('"os-$CHANNEL-$VERSION"', up)

    def test_the_stick_is_still_not_a_publishing_gate(self):
        j = jobs()
        for gate in ("tuf", "publish"):
            needs = re.search(r"(?m)^    needs: (.*)$", j[gate]).group(1)
            self.assertNotIn("installer", needs, gate)


class RenewedRootGoesOut(unittest.TestCase):
    """F14: the 6-hourly timestamp job publishes a newly committed root; no rebuild needed."""

    def test_the_timestamp_job_adds_the_root_checks_the_chain_and_uploads_it_first(self):
        t = jobs()["timestamp"]
        self.assertIn('added=$($T add-root --repo repo --root "$root")', t)
        self.assertIn('$T verify --repo repo --root "repo/$first" --metadata-only', t)
        self.assertLess(t.index("add-root"), t.index('--root "repo/$first"'))
        up_roots = t.index('for f in $added; do gh release upload')
        self.assertLess(t.index('--root "repo/$first"'), up_roots)
        self.assertLess(up_roots, t.index("--clobber repo/targets.json"))
        self.assertLess(t.index("--clobber repo/targets.json"), t.index("--clobber repo/timestamp.json"))

    def test_the_tool_has_the_command(self):
        self.assertIn('sub.add_parser("add-root")', read("os", "update", "tuf-repo.py"))


@unittest.skipUnless(HAVE_OPENSSL, "needs openssl")
class SignerExpiry(unittest.TestCase):
    """F13: the nightly goes red 60 days before the committed signer or CA expires."""

    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)

    def test_red_inside_the_window_green_outside(self):
        c = Certs(self.d, signer_days=59, ca_days=3650)
        r = run("sh", EXPIRY, "--warn-days", "60", c.signer, c.ca)
        self.assertEqual(r.returncode, 1)
        self.assertIn("::error::", r.stdout)
        self.assertIn("part C", r.stdout)
        self.assertEqual(run("sh", EXPIRY, "--warn-days", "30", c.signer).returncode, 0)
        self.assertEqual(run("sh", EXPIRY, c.ca).returncode, 0)

    def test_a_private_key_or_garbage_is_refused(self):
        c = Certs(self.d)
        self.assertEqual(run("sh", EXPIRY, c.key).returncode, 1)
        junk = os.path.join(self.d, "junk.pem")
        with open(junk, "w") as f:
            f.write("not a certificate\n")
        self.assertEqual(run("sh", EXPIRY, junk).returncode, 1)

    def test_nothing_committed_is_green_and_the_nightly_runs_it(self):
        if not any(os.path.exists(os.path.join(ROOT, "os", "update", n)) for n in ("rauc-signer.pem", "rauc-ca.pem")):
            self.assertEqual(run("sh", EXPIRY).returncode, 0)
        self.assertIn("sh os/update/cert-expiry.sh --warn-days 60", jobs()["root-expiry"])
        self.assertIn("os/update/rauc-signer.pem is not the signer in rauc-signing", jobs()["rauc-keys"])

    def test_the_renewal_runbook_commits_the_new_signer(self):
        self.assertRegex(read("os", "update", "CEREMONY-CHECKLIST.md"), r"C4\. .*os/update/rauc-signer\.pem")


class OfflineClock(unittest.TestCase):
    """F19: refuse a clock earlier than the reviewed commit, before any expiry is stamped."""

    def git_repo(self, when):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        env = dict(os.environ, GIT_AUTHOR_DATE=when, GIT_COMMITTER_DATE=when, GIT_AUTHOR_NAME="t",
                   GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid")
        for cmd in (["git", "init", "-q"], ["git", "commit", "-q", "--allow-empty", "-m", "x"]):
            self.assertEqual(run(*cmd, cwd=d, env=env).returncode, 0)
        return d

    def test_a_clock_behind_the_commit_is_refused_a_sane_one_passes(self):
        future = self.git_repo("2099-01-01T00:00:00Z")
        r = run("sh", CLOCK, future)
        self.assertEqual(r.returncode, 1)
        self.assertIn("earlier than the reviewed commit", r.stderr)
        r = run("sh", CLOCK, self.git_repo("2020-01-01T00:00:00Z"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("compare it with a phone", r.stderr)

    def test_no_commit_only_warns(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        r = run("sh", CLOCK, d)
        self.assertEqual(r.returncode, 0)
        self.assertIn("WARNING", r.stderr)

    def test_every_command_that_stamps_an_expiry_checks_the_clock_first(self):
        boot = read("scripts", "tuf-bootstrap-root.sh")
        for case in ("create", "renew", "rotate-root"):
            body = re.search(rf"(?ms)^{re.escape(case)}\)\n(.*?)^  ;;", boot).group(1)
            self.assertIn('clock-check.sh" || exit 1', body.split("tuf ")[0], case)
        ca = read("scripts", "rauc-ca.sh")
        for case, call in (("ca", "make_ca"), ("signer", "make_signer")):
            body = re.search(rf"(?ms)^{case}\)\n(.*?)^  ;;", ca).group(1)
            self.assertLess(body.index("clock-check.sh"), body.index(call), case)

    def test_the_online_computer_checks_again(self):
        self.assertIn("Check the clock a second time (rv8 F19)", read("os", "update", "CEREMONY.md"))


class TransferDrive(unittest.TestCase):
    """F9: exFAT + age, so the online computer may be a Mac; private keys never travel in plain."""

    def test_private_files_travel_only_age_encrypted(self):
        doc = read("os", "update", "CEREMONY.md")
        start = doc.index("### Before the day")
        steps = doc[start:doc.index("## Words you need")]
        self.assertIn("exFAT", steps)
        self.assertNotIn("must be Linux", steps)
        self.assertNotRegex(steps, r"< (online|rauc)/[a-z]+\.key\b")           # no plain key piped into gh
        for role in ("targets", "snapshot", "timestamp"):
            self.assertIn(f"age -d online/{role}.key.age", steps)
        self.assertIn("age -d rauc/signer.key.age", steps)
        self.assertIn('age -p -o "$T/online/$k.key.age"', steps)
        sheet = read("os", "update", "CEREMONY-CHECKLIST.md")
        self.assertNotIn("LUKS transfer drive", sheet)
        runbook = read("os", "update", "CEREMONY-RUNBOOK.md")
        self.assertIn("exFAT transfer drive", runbook)
        self.assertNotIn("LUKS transfer drive", runbook)
        self.assertNotIn("is **Linux**", runbook)


class CeremonyRecords(unittest.TestCase):
    """F10: each os/update/ceremony-records/<date>/ keeps the full public evidence and nothing private."""

    REQUIRED = [f"{h}{s}" for h in "abc" for s in (".pub", "-attest.pem", "-f9.pem")] + ["rauc-ca.pem", "signer.pem", "SHEET.md"]

    def check(self, folder):
        problems = [f"missing {n}" for n in self.REQUIRED if not os.path.isfile(os.path.join(folder, n))]
        for name in sorted(os.listdir(folder)):
            if name.endswith((".key", ".age")):
                problems.append(f"{name}: a private file name")
            with open(os.path.join(folder, name), errors="replace") as f:
                if "PRIVATE KEY" in f.read():
                    problems.append(f"{name}: holds a private key")
        return problems

    def test_every_committed_record_is_complete_and_public(self):
        for name in sorted(os.listdir(RECORDS)):
            p = os.path.join(RECORDS, name)
            if os.path.isdir(p):
                self.assertTrue(re.fullmatch(r"\d{4}-\d{2}-\d{2}", name), name)
                self.assertEqual(self.check(p), [], name)

    def test_the_check_catches_a_missing_or_private_file(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        for n in self.REQUIRED:
            with open(os.path.join(d, n), "w") as f:
                f.write("public\n")
        self.assertEqual(self.check(d), [])
        os.remove(os.path.join(d, "c-f9.pem"))
        with open(os.path.join(d, "signer.key"), "w") as f:
            f.write("-----BEGIN PRIVATE KEY-----\n")
        self.assertEqual(self.check(d), ["missing c-f9.pem", "signer.key: a private file name", "signer.key: holds a private key"])

    def test_the_runbook_keeps_the_evidence_in_the_root_pr(self):
        doc = read("os", "update", "CEREMONY.md")
        self.assertIn("os/update/ceremony-records/<date>/", doc)
        self.assertIn("ceremony-records/README.md", doc)


if __name__ == "__main__":
    unittest.main()
