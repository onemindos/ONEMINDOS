# SPDX-License-Identifier: Apache-2.0
"""scripts/ceremony-guide.py (REL-01, D-010): the refusals. They need no python-tuf and no keys.
The end-to-end rehearsal and the no-secret-in-the-log test are in os/update/tests/test_ceremony_guide.py."""
import importlib.util, os, subprocess, sys, tempfile, unittest
import unittest.mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
GUIDE = os.path.join(ROOT, "scripts", "ceremony-guide.py")
spec = importlib.util.spec_from_file_location("ceremony_guide", GUIDE)
cg = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cg)


def run(*args, **env):
    e = {k: v for k, v in os.environ.items() if k not in ("CI", "GITHUB_ACTIONS", cg.PASSPHRASE_ENV)}
    e.update(env)
    return subprocess.run([sys.executable, GUIDE, *args], env=e, capture_output=True, text=True, stdin=subprocess.DEVNULL)


class Refusals(unittest.TestCase):
    def test_refuses_in_ci(self):
        for var in ("CI", "GITHUB_ACTIONS"):
            for args in ([], ["--rehearsal"]):
                r = run(*args, **{var: "true"})
                self.assertEqual(r.returncode, 1, r.stderr)
                self.assertIn("never in CI", r.stderr)

    def test_real_run_needs_a_terminal(self):
        r = run()
        self.assertEqual(r.returncode, 1)
        self.assertIn("terminal", r.stderr)

    def test_real_run_refuses_a_passphrase_in_the_environment(self):
        r = run(**{cg.PASSPHRASE_ENV: "x" * 20})
        self.assertEqual(r.returncode, 1)
        self.assertIn("unset it", r.stderr)

    def test_the_real_yubikey_run_is_no_longer_refused_but_needs_a_person_at_a_terminal(self):
        # rv8 F11 is closed: the guide now follows CEREMONY-CHECKLIST.md part Y, so the real run is not refused as
        # superseded. It still never runs without a person at a terminal (PINs are typed at no-echo prompts).
        for args in (["--yubikey"], ["--yubikey", "--online", tempfile.gettempdir()]):
            r = run(*args)
            self.assertEqual(r.returncode, 1, r.stderr)
            self.assertIn("terminal", r.stderr)
            self.assertNotIn("superseded", r.stderr)

    def test_online_belongs_to_the_yubikey_ceremony_and_is_not_rehearsed_alone(self):
        r = run("--online", tempfile.gettempdir())
        self.assertEqual(r.returncode, 1)
        self.assertIn("--yubikey --online", r.stderr)
        r = run("--yubikey", "--rehearsal", "--online", tempfile.gettempdir())
        self.assertEqual(r.returncode, 1)
        self.assertIn("already rehearses the online part", r.stderr)

    def test_solo_cannot_be_mixed_with_rehearsal(self):
        r = run("--rehearsal", cg.SOLO_FLAG)
        self.assertEqual(r.returncode, 1)

    def setUp(self):
        # preflight refuses in CI first; these tests must behave the same on a CI runner.
        env = {k: v for k, v in os.environ.items() if k not in ("CI", "GITHUB_ACTIONS")}
        p = unittest.mock.patch.dict(os.environ, env, clear=True)
        p.start()
        self.addCleanup(p.stop)

    def guide(self, work, **kw):
        return cg.Guide(cg.Io(auto=True), work, **kw)

    def test_refuses_with_a_default_route(self):
        with tempfile.TemporaryDirectory() as d:
            with unittest.mock.patch.dict(os.environ, {"ONEMIND_GUIDE_TEST_ROUTE": "present"}):
                with self.assertRaises(cg.Stop) as c:
                    self.guide(d).preflight()
        self.assertIn("default route", str(c.exception))
        self.assertIn("NO network", str(c.exception))

    def _linux_probe(self, v4, v6):
        """Stub for cg._probe on Linux: each of v4 / v6 is stdout text, or None for 'could not run'."""
        def probe(cmd):
            out = v4 if "-4" in cmd else v6
            return (False, "", "") if out is None else (True, out, "")
        return probe

    def _route(self, v4, v6):
        env = {k: v for k, v in os.environ.items() if k != "ONEMIND_GUIDE_TEST_ROUTE"}
        with unittest.mock.patch.dict(os.environ, env, clear=True), \
                unittest.mock.patch.object(cg.sys, "platform", "linux"), \
                unittest.mock.patch.object(cg, "_probe", self._linux_probe(v4, v6)):
            return cg.default_route()

    def test_route_probe_that_cannot_run_refuses(self):
        self.assertTrue(self._route(None, None))        # no ip binary
        self.assertTrue(self._route("", None))          # IPv6 probe fails: unknown
        self.assertTrue(self._route(None, ""))

    def test_ipv6_only_default_route_refuses(self):
        self.assertTrue(self._route("", "default via fe80::1 dev wlan0 proto ra metric 600\n"))

    def test_ipv4_default_route_refuses(self):
        self.assertTrue(self._route("default via 192.0.2.1 dev eth0\n", ""))

    def test_no_route_in_either_family_passes(self):
        self.assertFalse(self._route("", ""))

    def test_rehearsal_only_notes_the_route(self):
        with tempfile.TemporaryDirectory() as d:
            with unittest.mock.patch.dict(os.environ, {"ONEMIND_GUIDE_TEST_ROUTE": "present"}):
                g = self.guide(d, rehearsal=True)
                try:
                    g.preflight()
                except cg.Stop as e:                      # python-tuf may be missing here; not the route
                    self.assertNotIn("default route", str(e))

    def make_repo(self, d, dirty):
        repo = os.path.join(d, "repo")
        os.mkdir(repo)
        for a in (["init", "-q"], ["-c", "user.name=t", "-c", "user.email=ci", "commit", "-q", "--allow-empty", "-m", "x"]):
            subprocess.run(["git", "-C", repo, *a], check=True, capture_output=True)
        if dirty:
            open(os.path.join(repo, "f"), "w").write("x")
        return repo

    def test_refuses_a_dirty_tree_and_a_wrong_commit(self):
        with tempfile.TemporaryDirectory() as d, unittest.mock.patch.object(cg, "default_route", lambda: False):
            dirty = self.make_repo(d, True)
            with self.assertRaises(cg.Stop) as c:
                self.guide(os.path.join(d, "w1"), repo=dirty).preflight()
            self.assertIn("uncommitted", str(c.exception))
            os.makedirs(os.path.join(d, "clean"))
            clean = self.make_repo(os.path.join(d, "clean"), False)
            with self.assertRaises(cg.Stop) as c:
                self.guide(os.path.join(d, "w2"), repo=clean, expect_commit="0" * 12).preflight()
            self.assertIn("does not match", str(c.exception))

    def test_work_folder_must_be_outside_the_repo(self):
        with tempfile.TemporaryDirectory() as d, unittest.mock.patch.object(cg, "default_route", lambda: False):
            repo = self.make_repo(d, False)
            with self.assertRaises(cg.Stop) as c:
                self.guide(os.path.join(repo, "work"), repo=repo).preflight()
            self.assertIn("OUTSIDE", str(c.exception))

    def test_three_distinct_holders_unless_solo(self):
        with tempfile.TemporaryDirectory() as d:
            g = cg.Guide(cg.Io(answers=["Ann", "ann", "Cy"]), d)
            with self.assertRaises(cg.Stop) as c:
                g.holders()
            self.assertIn("cannot be the same person", str(c.exception))
            self.assertIn(cg.SOLO_FLAG, str(c.exception))
            self.assertIn("D-010", cg.D010)
            solo = cg.Guide(cg.Io(answers=["Ann"]), d, solo=True)
            solo.holders()
            self.assertEqual(set(solo.state["holders"].values()), {"Ann"})

    def test_solo_says_it_differs_from_d010(self):
        self.assertIn("NOT the ceremony D-010 requires", cg.SOLO_WARNING)
        self.assertIn("founder has to decide", cg.SOLO_WARNING)

    def test_a_stick_must_not_be_on_the_work_disk(self):
        with tempfile.TemporaryDirectory() as d:
            work = os.path.join(d, "work"); os.mkdir(work)
            g = cg.Guide(cg.Io(answers=[os.path.join(d, "fake-stick")]), work, repo=ROOT)
            g.state["holders"] = {"A": "Ann", "B": "Bo", "C": "Cy"}
            os.mkdir(os.path.join(d, "fake-stick"))
            with self.assertRaises(cg.Stop):
                g.stick_path("A", need_key=False)


class SigningSticks(unittest.TestCase):
    """The signing step with two separate stick folders (throwaway files; no keys, no passphrases)."""

    class Talk(cg.Io):
        def __init__(self, answers, after=None):
            super().__init__(answers=answers)
            self.lines, self.after, self.n = [], after, 0

        def say(self, text="", err=False):
            self.lines.append(text)

        def ask(self, prompt, auto=None):
            r = super().ask(prompt, auto)
            self.n += 1
            if self.after:
                self.after(self.n)
            return r

    def setup_guide(self, d, after=None):
        work = os.path.join(d, "work"); os.mkdir(work)
        self.a, self.b = os.path.join(d, "stick-a"), os.path.join(d, "stick-b")
        for p in (self.a, self.b):
            os.mkdir(p)
            open(os.path.join(p, "root.key"), "w").write("throwaway")
        answers = [self.a, "ENCRYPTED", self.b, "ENCRYPTED"]
        io = self.Talk(answers, after and (lambda n: after(n)))
        g = cg.Guide(io, work, repo=ROOT)
        g.state["holders"] = {"A": "Ann", "B": "Bo", "C": "Cy"}
        g.state["signers"] = ["A", "B"]
        self.calls = []
        g.run_script = lambda *a, **k: (self.calls.append(a), os.makedirs(a[1]), open(os.path.join(a[1], "root.json"), "w").write("{}"), 0)[3]
        return g, io

    def patches(self):
        ids = iter(["uuid-a", "uuid-b"])
        return (unittest.mock.patch.object(cg.Guide, "on_work_disk", lambda self, p: False),
                unittest.mock.patch.object(cg, "stick_identity", lambda p: (next(ids), None)))

    def test_second_signer_is_told_to_keep_the_first_stick(self):
        with tempfile.TemporaryDirectory() as d:
            g, io = self.setup_guide(d)
            p1, p2 = self.patches()
            with p1, p2:
                g.sign()
            text = "\n".join(io.lines)
            second = text.split("signer B")[1]
            self.assertIn("KEEP holder A (Ann)'s stick PLUGGED IN", second)
            self.assertNotIn("remove any other stick", second)
            self.assertIn("remove any other stick", text.split("signer B")[0])    # fine for the first signer
            create = self.calls[0]
            self.assertIn(os.path.join(os.path.realpath(self.a), "root.key"), create)
            self.assertIn(os.path.join(os.path.realpath(self.b), "root.key"), create)

    def test_a_missing_key_names_the_holder_not_the_passphrase(self):
        with tempfile.TemporaryDirectory() as d:
            g, io = self.setup_guide(d, after=lambda n: n == 4 and os.remove(os.path.join(self.a, "root.key")))
            p1, p2 = self.patches()
            with p1, p2, self.assertRaises(cg.Stop) as c:
                g.sign()
            msg = str(c.exception)
            self.assertIn("holder A (Ann)'s stick is not plugged in", msg)
            self.assertIn("KEEP the other signer's stick", msg)
            self.assertNotIn("passphrase", msg)
            self.assertEqual(self.calls, [])

    def test_failed_create_with_both_keys_present_still_says_how_to_retry(self):
        with tempfile.TemporaryDirectory() as d:
            g, io = self.setup_guide(d)
            g.run_script = lambda *a, **k: 1
            p1, p2 = self.patches()
            with p1, p2, self.assertRaises(cg.Stop) as c:
                g.sign()
            self.assertIn("plug in their sticks together", str(c.exception))

    def test_same_label_sticks_are_different_by_volume_id_same_stick_refused(self):
        with tempfile.TemporaryDirectory() as d:
            work = os.path.join(d, "work"); os.mkdir(work)
            s = os.path.join(d, "STICK"); os.mkdir(s)
            for ids, ok in ((["u1", "u2"], True), (["u1", "u1"], False)):
                it = iter(ids)
                g = cg.Guide(cg.Io(answers=[s, "ENCRYPTED", s, "ENCRYPTED"]), work, repo=ROOT)
                g.state["holders"] = {"A": "Ann", "B": "Bo", "C": "Cy"}
                with unittest.mock.patch.object(cg.Guide, "on_work_disk", lambda self, p: False), \
                        unittest.mock.patch.object(cg, "stick_identity", lambda p: (next(it), None)):
                    g.stick_path("A", need_key=False)
                    if ok:
                        g.stick_path("B", need_key=False)
                    else:
                        with self.assertRaises(cg.Stop):
                            g.stick_path("B", need_key=False)

    def test_no_identifier_says_what_could_not_be_done(self):
        sid, note = (None, None)
        with unittest.mock.patch.object(cg, "_probe", lambda cmd: (False, "", "")):
            sid, note = cg.stick_identity(tempfile.gettempdir())
        self.assertIsNone(sid)
        self.assertIn(sys.platform, note)

    def test_ipv6_off_in_kernel_refuses_and_says_why(self):
        env = {k: v for k, v in os.environ.items() if k != "ONEMIND_GUIDE_TEST_ROUTE"}
        probe = lambda cmd: (False, "", "") if "-6" in cmd else (True, "", "")
        with unittest.mock.patch.dict(os.environ, env, clear=True), \
                unittest.mock.patch.object(cg.sys, "platform", "linux"), \
                unittest.mock.patch.object(cg, "_probe", probe), \
                unittest.mock.patch.object(cg.os.path, "exists", lambda p: False if p == "/proc/net/if_inet6" else True):
            self.assertTrue(cg.default_route())
            self.assertIn("IPv6 is switched off", cg._ROUTE_REASON)


FAKE_PRIVATE = "-----BEGIN " + "PRIVATE KEY-----\n"     # split so secret scanners do not flag a test string


class YubiKeyFailClosed(unittest.TestCase):
    """The guided YubiKey ceremony (CEREMONY-CHECKLIST.md part Y) stops on anything unexpected. These need no
    python-tuf, no SoftHSM and no YubiKey; the whole rehearsal path is in os/update/tests/test_tuf_token_ceremony.py."""

    def setUp(self):
        env = {k: v for k, v in os.environ.items() if k not in ("CI", "GITHUB_ACTIONS", "ONEMIND_GUIDE_TEST_ROUTE")}
        p = unittest.mock.patch.dict(os.environ, env, clear=True)
        p.start()
        self.addCleanup(p.stop)
        self.d = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, self.d, True)

    def drive(self, plain_key=False, private_in_pub=False, bad_age=False, extra=False):
        t = os.path.join(self.d, "drive")
        for rel in cg.PUBLIC_FILES:
            os.makedirs(os.path.dirname(os.path.join(t, rel)), exist_ok=True)
            with open(os.path.join(t, rel), "w") as f:
                f.write(FAKE_PRIVATE if private_in_pub and rel.endswith("a.pub") else f"public {rel}\n")
        for rel in cg.PRIVATE_FILES:
            with open(os.path.join(t, rel + ".age"), "wb") as f:
                f.write(b"age-encryption.org/v1\n-> X25519 abc\n" if bad_age else b"age-encryption.org/v1\n-> scrypt abc 18\nxyz\n")
        if plain_key:
            with open(os.path.join(t, "online", "targets.key"), "w") as f:
                f.write(FAKE_PRIVATE)
        if extra:
            with open(os.path.join(t, "pubs", "notes.txt"), "w") as f:
                f.write("x")
        return t

    def test_a_good_transfer_drive_passes_and_every_bad_one_is_named(self):
        self.assertEqual(cg.transfer_problems(self.drive()), [])
        __import__("shutil").rmtree(os.path.join(self.d, "drive"))
        self.assertTrue(any("PLAIN KEY FILE" in p for p in cg.transfer_problems(self.drive(plain_key=True))))
        for kw, word in (({"private_in_pub": True}, "PLAIN PRIVATE KEY"), ({"bad_age": True}, "not a passphrase-encrypted"),
                         ({"extra": True}, "unexpected file")):
            __import__("shutil").rmtree(os.path.join(self.d, "drive"))
            self.assertTrue(any(word in p for p in cg.transfer_problems(self.drive(**kw))), kw)
        os.remove(os.path.join(self.d, "drive", "rauc", "signer.key.age"))
        self.assertIn("missing rauc/signer.key.age", cg.transfer_problems(os.path.join(self.d, "drive")))

    def test_the_copy_list_is_the_checklists_and_never_the_ca_key(self):
        self.assertIn("rauc-ca/rauc-ca.pem", cg.PUBLIC_FILES)
        self.assertNotIn("rauc-ca/rauc-ca.key", cg.PRIVATE_FILES + cg.PUBLIC_FILES)
        self.assertEqual(sorted(cg.PRIVATE_FILES), ["online/snapshot.key", "online/targets.key", "online/timestamp.key",
                                                     "rauc/signer.key"])
        for x in "abc":
            for s in (".pub", "-attest.pem", "-f9.pem"):
                self.assertIn(f"pubs/{x}{s}", cg.PUBLIC_FILES)

    def test_attestation_ok_is_required(self):
        pub = os.path.join(self.d, "a.pub")
        with open(pub, "w") as f:
            f.write("-----BEGIN PUBLIC KEY-----\n")
        good = cg.ATTEST_OK + "\n" + cg.POLICY_OK + "\n"
        self.assertIsNone(cg.check_attested(0, good, pub))
        self.assertIn("exit 1", cg.check_attested(1, good, pub))
        self.assertIn("did not print", cg.check_attested(0, cg.POLICY_OK, pub))
        self.assertIn("attestation FAILED", cg.check_attested(0, good + "attestation FAILED\n", pub))
        self.assertIn("WITHOUT", cg.check_attested(0, good + "attestation OK WITHOUT Yubico's CA (spare trial only)", pub))
        self.assertIn(cg.POLICY_OK, cg.check_attested(0, cg.ATTEST_OK, pub))
        self.assertIn("missing", cg.check_attested(0, good, pub + ".nope"))

    def ceremony(self, answers=(), rehearsal=True):
        return cg.YubiKeyCeremony(cg.Io(answers=list(answers), auto=not answers), os.path.join(self.d, "work"),
                                  rehearsal=rehearsal)

    def test_y4_stops_without_attestation_ok_and_makes_nothing_usable(self):
        g = self.ceremony()
        os.makedirs(os.path.join(g.work, "pubs"))
        with open(os.path.join(g.work, "pubs", "a.pub"), "w") as f:
            f.write("-----BEGIN PUBLIC KEY-----\n")
        g.state.update(serials={"A": "1", "B": "2", "C": "3"}, prepared=["A", "B", "C"])
        g.hands = g.expect_plugged = lambda *a: None
        g.script = lambda *a, **k: (0, cg.POLICY_OK + "\n")
        with self.assertRaises(cg.Stop) as c:
            g.y4_keys()
        self.assertIn("attestation OK", str(c.exception))
        self.assertEqual(g.state["made"], [])

    def test_y4_an_unattested_key_left_by_an_interruption_sends_the_key_back_to_y2(self):
        g = self.ceremony()
        g.state.update(serials={"A": "1", "B": "2", "C": "3"}, prepared=["A", "B", "C"], done=["y0", "y1", "y2"])
        os.makedirs(g.work)
        g.hands = g.expect_plugged = lambda *a: None
        g.script = lambda *a, **k: (2, "refusing: YubiKey 1 already holds a key in slot 9c.")
        with self.assertRaises(cg.Stop) as c:
            g.y4_keys()
        self.assertIn("piv reset", str(c.exception))
        self.assertNotIn("A", g.state["prepared"])
        self.assertNotIn("y2", g.state["done"])

    def test_option_b_not_confirmed_stops_before_any_rauc_key(self):
        g = self.ceremony(answers=["no"])
        with self.assertRaises(cg.Stop) as c:
            g.y7c_rauc()
        self.assertIn("not confirmed", str(c.exception))
        self.assertFalse(os.path.exists(os.path.join(g.work, "rauc-ca")))
        self.assertNotIn("option_b", g.state)
        self.assertIn("PROPOSED", cg.OPTION_B_TEXT)

    def test_a_network_route_refuses_the_real_run_before_anything(self):
        with unittest.mock.patch.dict(os.environ, {"ONEMIND_GUIDE_TEST_ROUTE": "present"}):
            with self.assertRaises(cg.Stop) as c:
                self.ceremony(rehearsal=False).preflight()
        self.assertIn("refusing", str(c.exception))
        self.assertIn("NO network", str(c.exception))
        # the same through scripts/ceremony-offline.sh, when the guide's own probe says offline
        b = os.path.join(self.d, "netbin")
        os.makedirs(b)
        for n, body in (("ip", '[ "$1" = -4 ] && echo "default via 192.0.2.1 dev eth0"\nexit 0'), ("route", "exit 0")):
            with open(os.path.join(b, n), "w") as f:
                f.write("#!/bin/sh\n" + body + "\n")
            os.chmod(os.path.join(b, n), 0o755)
        with unittest.mock.patch.dict(os.environ, {"PATH": b + os.pathsep + os.environ.get("PATH", "")}), \
                unittest.mock.patch.object(cg, "default_route", lambda: False):
            with self.assertRaises(cg.Stop) as c:
                self.ceremony(rehearsal=False).preflight()
        self.assertIn("ceremony-offline.sh", str(c.exception))

    def test_real_run_refuses_rehearsal_switches_in_the_environment(self):
        for k in ("ONEMIND_CEREMONY_ALLOW_NETWORK", "ONEMIND_ATTEST_WITHOUT_CA", "ONEMIND_RAUC_REHEARSAL_ONLINE"):
            with unittest.mock.patch.dict(os.environ, {k: "yes"}):
                with self.assertRaises(cg.Stop) as c:
                    self.ceremony(rehearsal=False).preflight()
            self.assertIn("unset " + k, str(c.exception))

    def test_the_rehearsal_stand_ins_are_refused_in_a_real_run(self):
        b = os.path.join(self.d, "bin")
        os.makedirs(b)
        with open(os.path.join(b, "ykman"), "w") as f:
            f.write("#!/bin/sh\n# " + cg.STANDIN_MARKER + "\n")
        os.chmod(os.path.join(b, "ykman"), 0o755)
        with unittest.mock.patch.dict(os.environ, {"PATH": b + os.pathsep + os.environ.get("PATH", "")}):
            with self.assertRaises(cg.Stop) as c:
                self.ceremony(rehearsal=False).refuse_standins(["ykman"])
        self.assertIn("REHEARSAL stand-in", str(c.exception))

    def online(self, answers):
        os.makedirs(os.path.join(self.d, "online-work"), exist_ok=True)
        return cg.OnlineHandoff(cg.Io(answers=list(answers)), self.drive(), os.path.join(self.d, "online-work"))

    def test_online_a_wrong_sha256_stops_before_anything_else(self):
        g = self.online(["0" * 16])
        with self.assertRaises(cg.Stop) as c:
            g.o_verify()
        self.assertIn("does not match", str(c.exception))

    def test_online_a_plain_key_on_the_drive_stops(self):
        g = self.online([])
        with open(os.path.join(g.drive, "rauc", "signer.key"), "w") as f:
            f.write(FAKE_PRIVATE)
        with self.assertRaises(cg.Stop) as c:
            g.o_verify()
        self.assertIn("PLAIN KEY FILE", str(c.exception))

    def test_online_no_wipe_unless_every_secret_is_listed(self):
        g = self.online(["SET"])
        g.secret_from_age = g.secret_from_file = lambda *a: None
        listed = "ONEMIND_TUF_TARGETS_KEY\tx\nONEMIND_TUF_SNAPSHOT_KEY\tx\n"
        g.gh = lambda *a, **k: subprocess.CompletedProcess(a, 0, listed, "")
        with self.assertRaises(cg.Stop) as c:
            g.o_secrets()
        self.assertIn("ONEMIND_TUF_TIMESTAMP_KEY", str(c.exception))
        self.assertIn("Do NOT wipe", str(c.exception))
        self.assertTrue(os.path.exists(os.path.join(g.drive, "rauc", "signer.key.age")))

    def test_online_the_keyring_must_be_the_ca_not_the_signer(self):
        g = self.online(["SET"])
        __import__("shutil").copyfile(os.path.join(g.drive, "rauc", "signer.pem"), os.path.join(g.drive, "rauc-ca", "rauc-ca.pem"))
        with self.assertRaises(cg.Stop) as c:
            g.o_secrets()
        self.assertIn("never the signer", str(c.exception))

    def test_online_an_environment_not_on_main_only_stops_before_any_secret(self):
        g = self.online([])
        g.gh = lambda *a, **k: subprocess.CompletedProcess(a, 0, '{"protected_branches": true, "custom_branch_policies": false}'
                                                           if "-q" in a and ".deployment_branch_policy" in a else "main\n", "")
        with self.assertRaises(cg.Stop) as c:
            g.verify_env("tuf-signing")
        self.assertIn("No secret was set", str(c.exception))

    def test_a_tty_tool_gets_the_rehearsal_passphrase_and_it_never_shows(self):
        feed = "throwaway-for-the-test"
        prog = "import getpass; p = getpass.getpass('Enter passphrase: '); print('LEN', len(p))"
        rc, text = cg.run_tty([sys.executable, "-c", prog], dict(os.environ), feed=feed, timeout=60)
        self.assertEqual(rc, 0, text)
        self.assertIn(f"LEN {len(feed)}", text)
        self.assertNotIn(feed, text)

    def test_the_paper_sheet_has_blanks_and_no_secret_words(self):
        text = cg.paper_sheet({"serials": {"A": "1", "B": "2", "C": "3"}, "root_sha256": "ab" * 32})
        self.assertIn("abab abab abab abab", text)
        self.assertIn("______", text)
        for word in ("PIN:", "PUK:", "passphrase:"):
            self.assertNotIn(word, text)


class DressRehearsalFindings(unittest.TestCase):
    """What the 2026-12-06 dress rehearsal (Debian 13 VM, the guide's REAL mode, SoftHSM in place of YubiKeys, LUKS and
    exFAT loop-file sticks) found a non-technical person would get stuck on. No python-tuf, SoftHSM or YubiKey needed."""

    def setUp(self):
        env = {k: v for k, v in os.environ.items() if k not in ("CI", "GITHUB_ACTIONS", "ONEMIND_GUIDE_TEST_ROUTE")}
        p = unittest.mock.patch.dict(os.environ, env, clear=True)
        p.start()
        self.addCleanup(p.stop)
        self.d = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, self.d, True)

    def ceremony(self, answers=()):
        return cg.YubiKeyCeremony(cg.Io(answers=list(answers), auto=not answers), os.path.join(self.d, "work"),
                                  rehearsal=False)

    def fake_tool(self, name, body):
        b = os.path.join(self.d, "bin")
        os.makedirs(b, exist_ok=True)
        with open(os.path.join(b, name), "w") as f:
            f.write("#!/bin/sh\n" + body + "\n")
        os.chmod(os.path.join(b, name), 0o755)
        return unittest.mock.patch.dict(os.environ, {"PATH": b + os.pathsep + os.environ.get("PATH", "")})

    def test_no_git_is_a_plain_stop_not_a_traceback(self):
        # The Debian live image ships no git; the guide's first commit check must say what to install.
        with unittest.mock.patch.object(cg.subprocess, "run", side_effect=FileNotFoundError("git")):
            with self.assertRaises(cg.Stop) as c:
                cg.git(ROOT, "rev-parse", "HEAD")
        self.assertIn("apt-get install git", str(c.exception))

    def test_ykman_warnings_are_not_read_as_serials(self):
        # ykman 5.6.1 exits 0 and prints its PC/SC warning on stderr when pcscd refuses the session.
        with self.fake_tool("ykman", 'echo "WARNING: PC/SC not available. Smart card (CCID) protocols will not function." >&2\n'
                                     'echo "ERROR: Unable to list devices for connection" >&2\nexit 0'):
            with self.assertRaises(cg.Stop) as c:
                self.ceremony().plugged()
        self.assertIn("pcscd", str(c.exception))
        self.assertNotIn("seen 2", str(c.exception))
        with self.fake_tool("ykman", 'echo 12345678\necho "WARNING: something harmless" >&2\nexit 0'):
            self.assertEqual(self.ceremony().plugged(), ["12345678"])

    def test_mounted_sticks_are_offered_by_kind(self):
        out = ("/ / ext4\n/media/user/TRANSFER\\x20DRIVE /dev/sdb1 exfat\n/media/user/CA1 /dev/mapper/luks-1 ext4\n"
               "/boot/efi /dev/sda1 vfat\n")

        def probe(cmd):
            if cmd[0] == "findmnt":
                return True, out, ""
            return True, ("crypt\n" if cmd[-1] == "/dev/mapper/luks-1" else "part\n"), ""
        with unittest.mock.patch.object(cg, "_probe", probe):
            self.assertEqual(cg.media_mounts("exfat"), ["/media/user/TRANSFER DRIVE"])
            self.assertEqual(cg.media_mounts("crypt"), ["/media/user/CA1"])
            g = self.ceremony(answers=[""])
            self.assertEqual(g.ask_mount("CA stick 1", "crypt"), "/media/user/CA1")      # Enter takes the offer
            g = self.ceremony(answers=["/elsewhere"])
            self.assertEqual(g.ask_mount("CA stick 1", "crypt"), "/elsewhere")

    def test_a_root_owned_stick_gets_a_plain_fix_not_read_only(self):
        p = os.path.join(self.d, "stick")
        os.makedirs(p)
        g = self.ceremony(answers=["no"])
        with unittest.mock.patch.object(cg.os, "access", lambda *_a: False):
            with self.assertRaises(cg.Stop) as c:
                g.ensure_writable(p, "CA stick 1")
        self.assertIn("sudo chown", str(c.exception))
        self.assertNotIn("read-only", str(c.exception))
        ran = []
        g = self.ceremony(answers=["FIX"])
        state = {"ok": False}
        with unittest.mock.patch.object(cg.os, "access", lambda *_a: state["ok"]), \
                unittest.mock.patch.object(cg.subprocess, "run", lambda cmd, **_k: (ran.append(cmd), state.update(ok=True))):
            g.ensure_writable(p, "CA stick 1")
        self.assertEqual(ran[0][:2], ["sudo", "chown"])
        self.assertEqual(ran[0][-1], p)

    def test_the_public_ceremony_certificates_are_not_git_ignored(self):
        # *.pem is ignored repo-wide; without the exceptions `git add` skips the attestation evidence silently.
        paths = ["os/update/rauc-ca.pem", "os/update/rauc-signer.pem", "os/update/ceremony-records/2027-01-01/a-attest.pem",
                 "os/update/ceremony-records/2027-01-01/rauc-ca.pem"]
        r = subprocess.run(["git", "-C", ROOT, "check-ignore", "--no-index", *paths], capture_output=True, text=True)
        self.assertEqual(r.stdout.strip(), "", "ignored: " + r.stdout)
        r = subprocess.run(["git", "-C", ROOT, "check-ignore", "--no-index", "os/update/x.key", "somewhere/else.pem"],
                           capture_output=True, text=True)
        self.assertEqual(len(r.stdout.split()), 2, "keys and other pem files must stay ignored")


class LivePrepare(unittest.TestCase):
    """scripts/ceremony-live-prepare.sh refuses before touching anything when the commit is missing or wrong, and never
    runs in CI. (The full run needs a network and the Debian live USB; rehearsed in a Debian 13 VM, 2026-12-06.)"""
    SH = os.path.join(ROOT, "scripts", "ceremony-live-prepare.sh")

    def run_sh(self, *args, **env):
        e = dict(os.environ, **env)
        return subprocess.run(["sh", self.SH, *args], env=e, capture_output=True, text=True, stdin=subprocess.DEVNULL)

    def test_refuses_without_a_reviewed_commit(self):
        for args in ((), ("not-hex!",), ("abc123",)):
            r = self.run_sh(*args, CI="true")
            self.assertEqual(r.returncode, 2, args)
            self.assertIn("commit", r.stderr)

    def test_never_runs_in_ci_or_off_linux(self):
        r = self.run_sh("0123456789abcdef", CI="true")
        self.assertEqual(r.returncode, 2)
        self.assertTrue("never in CI" in r.stderr or "Debian live laptop" in r.stderr, r.stderr)

    def test_it_installs_what_the_live_image_lacks_and_the_bundle_covers_new_firmware(self):
        text = open(self.SH).read()
        for pkg in ("git", "python3-venv", "yubikey-manager", "ykcs11", "pcscd", "age"):
            self.assertRegex(text, r'PKGS="[^"]*\b' + pkg + r'\b')
        for f in ("yubico-piv-ca-1.pem", "yubico-intermediate.pem", "yubico-ca-1.pem"):
            self.assertIn(f, text)
        self.assertIn("--require-hashes", text)
        self.assertIn("--proto '=https'", text)


class SecureBootPart(unittest.TestCase):
    """The optional Secure Boot part of Y7c (generation only; enrolment is a later step). No efitools needed here; the
    whole path runs in os/update/tests/test_tuf_token_ceremony.py where efitools is installed."""

    def setUp(self):
        env = {k: v for k, v in os.environ.items() if k not in ("CI", "GITHUB_ACTIONS", "ONEMIND_GUIDE_TEST_ROUTE")}
        p = unittest.mock.patch.dict(os.environ, env, clear=True)
        p.start()
        self.addCleanup(p.stop)
        self.d = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, self.d, True)

    def drive(self, db_plain=False, db_age=True):
        t = os.path.join(self.d, "drive")
        for rel in cg.PUBLIC_FILES + cg.SB_PUBLIC:
            os.makedirs(os.path.dirname(os.path.join(t, rel)), exist_ok=True)
            with open(os.path.join(t, rel), "w") as f:
                f.write(f"public {rel}\n")
        for rel in cg.PRIVATE_FILES + (cg.SB_PRIVATE if db_age else []):
            with open(os.path.join(t, rel + ".age"), "wb") as f:
                f.write(b"age-encryption.org/v1\n-> scrypt abc 18\nxyz\n")
        if db_plain:
            with open(os.path.join(t, "sb", "db.key"), "w") as f:
                f.write(FAKE_PRIVATE)
        return t

    def test_the_drive_carries_db_only_age_encrypted_and_never_pk_or_kek(self):
        self.assertEqual(cg.transfer_problems(self.drive()), [])
        __import__("shutil").rmtree(os.path.join(self.d, "drive"))
        self.assertIn("missing sb/db.key.age", cg.transfer_problems(self.drive(db_age=False)))
        __import__("shutil").rmtree(os.path.join(self.d, "drive"))
        self.assertTrue(any("PLAIN KEY FILE on the drive: sb/db.key" in p for p in cg.transfer_problems(self.drive(db_plain=True))))
        for k in ("PK.key", "KEK.key", "db.key.enc"):
            self.assertNotIn("sb/" + k, cg.SB_PUBLIC + cg.SB_PRIVATE)       # those live on the CA sticks only
            self.assertIn(k, cg.SB_ON_STICKS)

    def test_the_trust_files_are_what_the_pipeline_and_the_installer_read(self):
        spec2 = importlib.util.spec_from_file_location("installer_payload", os.path.join(ROOT, "scripts", "release",
                                                                                          "installer-payload.py"))
        ip = importlib.util.module_from_spec(spec2)
        spec2.loader.exec_module(ip)
        self.assertEqual(sorted(cg.SB_TRUST), sorted(("db.crt",) + ip.ENROL))
        self.assertEqual(cg.SB_SECRETS["ONEMIND_SB_DB_KEY"], ("age", "sb/db.key.age"))

    def ceremony(self, answers=(), rehearsal=False):
        os.makedirs(os.path.join(self.d, "work"), exist_ok=True)
        return cg.YubiKeyCeremony(cg.Io(answers=list(answers), auto=not answers), os.path.join(self.d, "work"),
                                  rehearsal=rehearsal)

    def test_sb_needs_efitools_and_skip_goes_on_without_it(self):
        with unittest.mock.patch.dict(os.environ, {"PATH": os.path.join(self.d, "empty")}):
            g = self.ceremony(answers=["SB"])
            with self.assertRaises(cg.Stop) as c:
                g.sb_offer()
            self.assertIn("efitools", str(c.exception))
            self.assertNotIn("sb", g.state)
            g = self.ceremony(answers=["SKIP"])
            g.sb_offer()
            self.assertEqual(g.state["sb"], "skipped at the table")
            self.assertEqual(g.drive_lists(), (cg.PUBLIC_FILES, cg.PRIVATE_FILES))
            g = self.ceremony(answers=["maybe"])
            with self.assertRaises(cg.Stop):
                g.sb_offer()

    def test_the_offer_says_enrolment_waits(self):
        self.assertIn("NOT done today", cg.SB_TEXT)
        self.assertIn("enrolment", cg.SB_TEXT)
        self.assertIn("PROPOSED", cg.SB_TEXT)


if __name__ == "__main__":
    unittest.main()
