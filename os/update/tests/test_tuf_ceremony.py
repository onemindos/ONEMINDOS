# SPDX-License-Identifier: Apache-2.0
"""The root-key ceremony (D-010, #153): scripts/tuf-bootstrap-root.sh and its tuf-repo.py commands.

Everything here uses throwaway keys in a temp directory. Needs the pinned python-tuf
(os/update/requirements-tuf.txt); skipped when it is not installed."""
import json, os, shutil, subprocess, sys, tempfile, unittest
import unittest.mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _load import UPDATE, load, with_net  # noqa: E402

try:
    tr = load("tuf-repo")
except ImportError as e:          # pragma: no cover
    tr = None

SCRIPT = os.path.join(os.path.dirname(UPDATE), "..", "scripts", "tuf-bootstrap-root.sh")
SCRIPT = os.path.normpath(SCRIPT)
PASS = "throwaway-test-passphrase"
REHEARSED = "rehearsal-throwaway-passphrase"     # the fixed throwaway one `rehearse` sets for its keys


def script_env(_online=False, **extra):
    env = {k: v for k, v in os.environ.items()
           if k not in ("CI", "GITHUB_ACTIONS", "ONEMIND_TUF_PASSPHRASE", "ONEMIND_CEREMONY_ALLOW_NETWORK")}
    env["PYTHON"] = sys.executable
    env.update(extra)
    return with_net(env, _online)       # offline unless the test says otherwise (scripts/ceremony-offline.sh)


def run_script(*args, **env):
    return subprocess.run(["sh", SCRIPT, *args], env=script_env(**env), capture_output=True, text=True)


@unittest.skipIf(tr is None, "python-tuf not installed (pip install --require-hashes -r os/update/requirements-tuf.txt)")
class Ceremony(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        self.env = unittest.mock.patch.dict(os.environ, {tr.PASSPHRASE_ENV: PASS})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.p = lambda *a: os.path.join(self.d, *a)

    def sticks(self):
        for h in "abc":
            tr.keygen(self.p("sticks", h), ["root"], encrypt=True)
        tr.keygen(self.p("online"), ["targets", "snapshot", "timestamp"])
        return {"a": self.p("sticks", "a", "root.key"), "b": self.p("sticks", "b", "root.key"),
                "c_pub": self.p("sticks", "c", "root.pub")}

    def make_root(self, out="out", **kw):
        k = self.sticks() if not os.path.exists(self.p("sticks")) else {
            "a": self.p("sticks", "a", "root.key"), "b": self.p("sticks", "b", "root.key"),
            "c_pub": self.p("sticks", "c", "root.pub")}
        return tr.init_root([k["a"], k["b"]], [k["c_pub"]], 2, self.p("online", "targets.pub"),
                            self.p("online", "snapshot.pub"), self.p("online", "timestamp.pub"), self.p(out), **kw)

    # ---- keys on the sticks
    def test_root_keys_are_encrypted_and_never_overwritten(self):
        self.sticks()
        pem = open(self.p("sticks", "a", "root.key"), "rb").read()
        self.assertIn(b"ENCRYPTED PRIVATE KEY", pem)
        self.assertNotIn(b"ENCRYPTED PRIVATE KEY", open(self.p("online", "targets.key"), "rb").read())  # CI needs plain PEM
        self.assertEqual(os.stat(self.p("sticks", "a", "root.key")).st_mode & 0o077, 0)
        with self.assertRaises(SystemExit) as e:
            tr.keygen(self.p("sticks", "a"), ["root"], encrypt=True)
        self.assertIn("refusing to overwrite", str(e.exception))
        self.assertEqual(open(self.p("sticks", "a", "root.key"), "rb").read(), pem)

    def test_a_short_passphrase_is_refused_and_nothing_is_written(self):
        os.environ[tr.PASSPHRASE_ENV] = "short"
        with self.assertRaises(SystemExit):
            tr.keygen(self.p("s"), ["root"], encrypt=True)
        self.assertFalse(os.path.exists(self.p("s", "root.key")))

    def test_the_wrong_passphrase_does_not_sign(self):
        self.sticks()
        os.environ[tr.PASSPHRASE_ENV] = "not-the-right-passphrase"
        with self.assertRaises(SystemExit) as e:
            tr.load_signer(self.p("sticks", "a", "root.key"))
        self.assertIn("wrong passphrase", str(e.exception))

    # ---- 2-of-3 with one holder absent
    def test_two_of_three_with_one_holder_absent(self):
        md = self.make_root()
        root = md.signed
        self.assertEqual((root.roles["root"].threshold, len(root.roles["root"].keyids)), (2, 3))
        self.assertEqual(len(md.signatures), 2)         # holder C did not sign, their key is trusted
        lines, problems = tr.inspect_root(self.p("out", "root.json"), 2, 3)
        self.assertEqual(problems, [])
        self.assertIn("valid and trusted: 2", "\n".join(lines))

    def test_one_signer_is_not_enough(self):
        k = self.sticks()
        with self.assertRaises(SystemExit):
            tr.init_root([k["a"]], [k["b"].replace("root.key", "root.pub"), k["c_pub"]], 2, self.p("online", "targets.pub"),
                         self.p("online", "snapshot.pub"), self.p("online", "timestamp.pub"), self.p("out"))
        self.assertFalse(os.path.exists(self.p("out", "root.json")))

    def test_a_second_create_never_overwrites_the_root(self):
        self.make_root()
        before = open(self.p("out", "root.json"), "rb").read()
        with self.assertRaises(SystemExit) as e:
            self.make_root()
        self.assertIn("refusing to overwrite", str(e.exception))
        self.assertEqual(open(self.p("out", "root.json"), "rb").read(), before)

    # ---- the inspection catches what a box would reject
    def test_inspect_flags_a_wrong_shape_and_a_missing_signature(self):
        self.make_root()
        root = self.p("out", "root.json")
        self.assertTrue(tr.inspect_root(root, 3, 3)[1])             # expected 3-of-3, got 2-of-3
        self.assertTrue(tr.inspect_root(root, 2, 5)[1])
        doc = json.load(open(root))
        doc["signatures"] = doc["signatures"][:1]                    # one of the two needed signatures
        broken = self.p("one-sig.json")
        json.dump(doc, open(broken, "w"))
        problems = tr.inspect_root(broken, 2, 3)[1]
        self.assertTrue(any("threshold" in p for p in problems), problems)
        with self.assertRaises(Exception):                           # and a box refuses it as its trusted root
            os.makedirs(self.p("repo"))
            shutil.copy(broken, self.p("repo", "root.json"))
            tr.verify(self.p("repo"), broken, metadata_only=True)

    def test_inspect_flags_a_signature_that_was_changed(self):
        self.make_root()
        doc = json.load(open(self.p("out", "root.json")))
        doc["signed"]["expires"] = "2099-01-01T00:00:00Z"            # edited after signing
        tampered = self.p("tampered.json")
        json.dump(doc, open(tampered, "w"))
        self.assertTrue(tr.inspect_root(tampered, 2, 3)[1])

    def test_online_keys_must_differ_from_the_root_keys(self):
        k = self.sticks()
        tr.init_root([k["a"], k["b"]], [k["c_pub"]], 2, self.p("sticks", "a", "root.pub"),
                     self.p("online", "snapshot.pub"), self.p("online", "timestamp.pub"), self.p("reused"))
        problems = tr.inspect_root(self.p("reused", "root.json"), 2, 3)[1]
        self.assertTrue(any("own key" in p for p in problems), problems)

    # ---- the script, as the founder will run it
    def test_the_script_refuses_to_run_in_ci(self):
        for var in ("CI", "GITHUB_ACTIONS"):
            r = run_script("rehearse", self.p("nope"), **{var: "true"})
            self.assertEqual(r.returncode, 1)
            self.assertIn("never in CI", r.stderr)
            self.assertFalse(os.path.exists(self.p("nope")))

    def test_real_key_commands_refuse_a_network_like_rauc_ca(self):
        # Second review V-1611-3: the same offline rule as scripts/rauc-ca.sh (scripts/ceremony-offline.sh).
        self.sticks()
        root_args = (self.p("out"), "security", "2", self.p("sticks", "a", "root.key"), self.p("sticks", "b", "root.key"),
                     self.p("sticks", "c", "root.pub"), "--", self.p("online", "targets.pub"),
                     self.p("online", "snapshot.pub"), self.p("online", "timestamp.pub"))
        for args in (("root-key", self.p("stick-x"), "root"), ("online-keys", self.p("online2")), ("create",) + root_args,
                     ("renew", self.p("none.json"), self.p("renewed"), self.p("sticks", "a", "root.key")),
                     ("test-sign", self.p("none.json"), self.p("scratch"), self.p("sticks", "a", "root.key")),
                     ("rotate-root", self.p("none.json"), self.p("rot"), "security", "2", "a.key", "--", "b.key"),
                     ("token-keygen", "hsm:2?label=x"), ("yubikey-key", self.p("yk"), "a")):
            r = run_script(*args, _online=True, ONEMIND_TUF_PASSPHRASE=PASS)
            self.assertEqual(r.returncode, 2, (args[0], r.stderr))
            self.assertIn("refusing: this machine has a network route", r.stderr, args[0])
        for made in ("stick-x", "online2", "out", "renewed", "rot", "yk"):
            self.assertFalse(os.path.exists(self.p(made)), made)
        # The explicit override (throwaway keys only) lets it run, and says so.
        r = run_script("online-keys", self.p("online3"), _online=True, ONEMIND_CEREMONY_ALLOW_NETWORK="yes")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("ONEMIND_CEREMONY_ALLOW_NETWORK=yes", r.stderr)
        self.assertTrue(os.path.exists(self.p("online3", "targets.key")))
        for word in ("1", "true", "YES", ""):                              # only the exact word
            r = run_script("online-keys", self.p("online4"), _online=True, ONEMIND_CEREMONY_ALLOW_NETWORK=word)
            self.assertEqual(r.returncode, 2, word)

    def test_rehearsal_on_a_network_still_runs_and_warns(self):
        r = run_script("rehearse", self.p("run"), _online=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("WARNING: this machine has a default route", r.stderr)
        self.assertIn("REHEARSAL PASSED", r.stderr)

    def test_both_ceremony_scripts_share_one_offline_rule(self):
        repo = os.path.dirname(os.path.dirname(SCRIPT))
        for name in ("tuf-bootstrap-root.sh", "rauc-ca.sh"):
            with open(os.path.join(repo, "scripts", name)) as f:
                body = f.read()
            self.assertIn('. "$HERE/scripts/ceremony-offline.sh"', body, name)
            self.assertNotIn("online() {", body, name)                      # no second, different copy

    def test_the_rehearsal_runs_the_whole_ceremony_on_throwaway_keys(self):
        r = run_script("rehearse", self.p("run"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("REHEARSAL PASSED", r.stderr)
        self.assertIn("threshold 2 of 3", r.stdout)
        self.assertIn("tuf verify: 3 target(s) checked, 0 problem(s)", r.stdout)
        self.assertEqual(tr.inspect_root(self.p("run", "out", "root.json"), 2, 3)[1], [])
        again = run_script("rehearse", self.p("run"))               # never reuse a rehearsal directory
        self.assertEqual(again.returncode, 2)

    def test_test_sign_proves_a_key_signs_and_keeps_nothing(self):
        # rv8 F5: at the ceremony YubiKey C signs once (with B) into a scratch directory that is destroyed.
        r = run_script("rehearse", self.p("run"))
        self.assertEqual(r.returncode, 0, r.stderr)
        root, keys = self.p("run", "out", "root.json"), [self.p("run", "sticks", h, "root.key") for h in ("holder-b", "holder-c")]
        with open(root, "rb") as f:
            before = f.read()
        ok = run_script("test-sign", root, self.p("scratch"), *keys, **{tr.PASSPHRASE_ENV: REHEARSED})
        self.assertEqual(ok.returncode, 0, ok.stderr)
        self.assertIn("TEST-SIGN PASSED: 2 key(s)", ok.stderr)
        self.assertFalse(os.path.exists(self.p("scratch")))              # the validly signed throwaway never survives
        with open(root, "rb") as f:
            self.assertEqual(f.read(), before)                            # the real root is untouched
        alone = run_script("test-sign", root, self.p("scratch"), keys[1], **{tr.PASSPHRASE_ENV: REHEARSED})
        self.assertEqual(alone.returncode, 1)                             # below the threshold: refused
        self.assertIn("TEST-SIGN FAILED", alone.stderr)
        self.assertFalse(os.path.exists(self.p("scratch")))
        os.makedirs(self.p("taken"))
        again = run_script("test-sign", root, self.p("taken"), *keys, **{tr.PASSPHRASE_ENV: REHEARSED})
        self.assertEqual(again.returncode, 2)
        self.assertTrue(os.path.isdir(self.p("taken")))                   # an existing directory is never removed

    def test_the_real_steps_in_order_with_a_holder_absent(self):
        for h in "abc":
            r = run_script("root-key", self.p("stick-" + h), "root", ONEMIND_TUF_PASSPHRASE=PASS)
            self.assertEqual(r.returncode, 0, r.stderr)
        r = run_script("online-keys", self.p("online"))
        self.assertEqual(r.returncode, 0, r.stderr)
        r = run_script("create", self.p("root"), "security", "2", self.p("stick-a", "root.key"), self.p("stick-b", "root.key"),
                       self.p("stick-c", "root.pub"), "--", self.p("online", "targets.pub"), self.p("online", "snapshot.pub"),
                       self.p("online", "timestamp.pub"), ONEMIND_TUF_PASSPHRASE=PASS)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("os/rootfs/layers/base/usr/lib/onemind/tuf/security/root.json", r.stdout)
        self.assertIn("root      threshold 2", r.stdout)
        chk = run_script("check", self.p("root"), "2", "3")
        self.assertEqual(chk.returncode, 0, chk.stdout + chk.stderr)
        self.assertIn("sha256 ", chk.stdout)
        self.assertEqual(run_script("check", self.p("root"), "3", "3").returncode, 1)   # wrong shape is loud
        no_dash = run_script("create", self.p("root2"), "security", "2", self.p("stick-a", "root.key"))
        self.assertEqual(no_dash.returncode, 2)
        # create over an existing root: refused
        again = run_script("create", self.p("root"), "security", "2", self.p("stick-a", "root.key"), self.p("stick-b", "root.key"),
                           self.p("stick-c", "root.pub"), "--", self.p("online", "targets.pub"), self.p("online", "snapshot.pub"),
                           self.p("online", "timestamp.pub"), ONEMIND_TUF_PASSPHRASE=PASS)
        self.assertNotEqual(again.returncode, 0)
        self.assertIn("refusing to overwrite", again.stderr)

    def test_a_stick_mounted_at_a_path_with_spaces_works(self):
        sticks = {h: self.p("STICK " + h.upper()) for h in "abc"}
        for h, path in sticks.items():
            self.assertEqual(run_script("root-key", path, "root", ONEMIND_TUF_PASSPHRASE=PASS).returncode, 0)
        run_script("online-keys", self.p("on line"))
        r = run_script("create", self.p("the root"), "security", "2", sticks["a"] + "/root.key", sticks["b"] + "/root.key",
                       sticks["c"] + "/root.pub", "--", self.p("on line", "targets.pub"), self.p("on line", "snapshot.pub"),
                       self.p("on line", "timestamp.pub"), ONEMIND_TUF_PASSPHRASE=PASS)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(run_script("check", self.p("the root"), "2", "3").returncode, 0)

    def test_the_wrong_passphrase_stops_the_real_create(self):
        for h in "abc":
            run_script("root-key", self.p("stick-" + h), "root", ONEMIND_TUF_PASSPHRASE=PASS)
        run_script("online-keys", self.p("online"))
        r = run_script("create", self.p("root"), "security", "2", self.p("stick-a", "root.key"), self.p("stick-b", "root.key"),
                       self.p("stick-c", "root.pub"), "--", self.p("online", "targets.pub"), self.p("online", "snapshot.pub"),
                       self.p("online", "timestamp.pub"), ONEMIND_TUF_PASSPHRASE="a-different-passphrase")
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse(os.path.exists(self.p("root", "root.json")))

    # ---- root rotation with file keys (the hardware-token path is tests/test_tuf_hsm.py)
    def test_the_rotation_rehearsal_runs_and_the_ci_refusal_holds(self):
        r = run_script("rehearse-rotate", self.p("rot"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("REHEARSAL PASSED: v1 -> v2 rotation", r.stderr)
        self.assertIn("previous root v1: 2 of its keys signed this root too", r.stdout)
        self.assertEqual(tr.inspect_root(self.p("rot", "rotated", "root.json"), 2, 3, prev=self.p("rot", "out", "root.json"))[1], [])
        self.assertEqual(run_script("rehearse-rotate", self.p("rot")).returncode, 2)       # never reuse the directory
        self.assertEqual(run_script("rehearse-rotate", self.p("rot2"), CI="true").returncode, 1)

    def test_rotate_needs_a_threshold_of_old_and_of_new_keys(self):
        k = self.sticks()
        self.make_root()
        old_root = self.p("out", "root.json")
        for h in "abc":
            tr.keygen(self.p("new", h), ["root"], encrypt=True)
        new = {h: self.p("new", h, "root.key") for h in "abc"}
        pub_c = self.p("new", "c", "root.pub")
        with self.assertRaises(SystemExit):                       # one old key of two
            tr.rotate_root(old_root, [k["a"]], [new["a"], new["b"]], [pub_c], 2, self.p("r1"))
        with self.assertRaises(SystemExit):                       # one new signer of two
            tr.rotate_root(old_root, [k["a"], k["b"]], [new["a"]], [self.p("new", "b", "root.pub"), pub_c], 2, self.p("r2"))
        with self.assertRaises(SystemExit):                       # the old key c (a .pub holder) cannot sign: not a signer here
            tr.rotate_root(old_root, [new["a"], new["b"]], [new["a"], new["b"]], [pub_c], 2, self.p("r3"))
        self.assertFalse(any(os.path.exists(self.p(d)) for d in ("r1", "r2", "r3")))
        md = tr.rotate_root(old_root, [k["a"], k["b"]], [new["a"], new["b"]], [pub_c], 2, self.p("r4"))
        self.assertEqual(md.signed.version, 2)
        self.assertEqual(tr.inspect_root(self.p("r4", "root.json"), 2, 3, prev=old_root)[1], [])
        same = tr.rotate_root(self.p("r4", "root.json"), [new["a"], new["b"]], [new["a"], new["b"]], [pub_c], 2, self.p("r5"))
        self.assertEqual((same.signed.version, len(same.signatures)), (3, 2))                    # renewal: same keys, signs once


if __name__ == "__main__":
    unittest.main()
