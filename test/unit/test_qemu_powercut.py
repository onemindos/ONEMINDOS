# SPDX-License-Identifier: Apache-2.0
"""The power-cut battery's helper logic (test/qemu/powercut.py, CRITERIA-FIRSTBOOT.md §21), fed canned guest output.

No VM: a fake `vm.run` returns what the booted image prints, so these tests pin how F26 reads "k3s healthy" and
"no empty k3s file", and that the criteria text and the harness agree on the file list and the 25 s cut."""
import importlib.util, os, re, threading, time, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def load():
    spec = importlib.util.spec_from_file_location("powercut", os.path.join(ROOT, "test", "qemu", "powercut.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class FakeVM:
    def __init__(self, out):
        self.out, self.cmds = out, []

    def run(self, cmd, timeout=None):
        self.cmds.append(cmd)
        return 0, self.out


class Helpers(unittest.TestCase):
    def setUp(self):
        self.pc = load()

    def test_healthy_needs_the_gates_ok(self):
        ok, last = self.pc.k3s_healthy(FakeVM("K3S=ok\nLAST=ok (fresh: kubelet)\n"))
        self.assertTrue(ok)
        ok, last = self.pc.k3s_healthy(FakeVM("K3S=timeout\nLAST=fail G1: no kubeconfig on this boot\n"))
        self.assertFalse(ok)
        self.assertIn("G1", last)

    def test_empty_files_are_reported_and_counted(self):
        bad, n = self.pc.empty_k3s_files(FakeVM("BAD /etc/rancher/node/password empty\nBAD /data/k3s/server/token missing\nCHECKED=9\n"))
        self.assertEqual(bad, ["/etc/rancher/node/password empty", "/data/k3s/server/token missing"])
        self.assertEqual(n, 9)
        self.assertEqual(self.pc.empty_k3s_files(FakeVM("CHECKED=12\n")), ([], 12))

    def test_criteria_and_harness_agree(self):
        text = open(os.path.join(ROOT, "test", "qemu", "CRITERIA-FIRSTBOOT.md")).read()
        sec = text[text.index("## 21. Amendment (2026-11-25): F26"):]
        self.assertIn(f"**{self.pc.CUT_AFTER_S} s**", sec)
        self.assertIn(f"**{self.pc.HEALTHY_S} s**", sec)
        for path in ("/data/k3s/server/token", "/data/k3s/server/tls", "/data/k3s/agent/kubelet.kubeconfig",
                     "/etc/rancher/node/password", "/data/k3s/agent/etc/containerd/config.toml"):
            self.assertIn(path, sec)
            self.assertIn(path, self.pc.K3S_FILES)
        for path in self.pc.MARKERS.values():
            self.assertIn(path, sec)

    def test_recovery_line_and_node_id_patterns(self):
        self.assertTrue(self.pc.RECOVERY.search("x ONEMIND-K3S-RECOVERY: repaired k3s state: 11 item(s)\n"))
        self.assertEqual(self.pc.NODE_ID.findall("ONEMIND-FIRSTBOOT: already configured role=hub node_id=ab12cd34ef56"), ["ab12cd34ef56"])

    def test_f19h_and_f20_helpers(self):
        h = self.pc.hold_state(FakeVM("ACTIVE=inactive\nRESULT=exec-condition\nNRESTARTS=0\nDB0=4096:ab\nDB1=absent\n"))
        self.assertEqual(h, {"active": "inactive", "result": "exec-condition", "nrestarts": "0", "db": ["4096:ab", "absent"]})
        dirs, last = self.pc.recovery_listing(FakeVM(
            "QDIR=/data/onemind/k3s-recovery/20261125T1/\nQDIR=/data/onemind/k3s-recovery/20261125T0/\n"
            'LAST={"action": "repaired", "scope": "agent", "moved": ["k3s/agent/client-kubelet.key"]}\n'))
        self.assertEqual(dirs, ["/data/onemind/k3s-recovery/20261125T0", "/data/onemind/k3s-recovery/20261125T1"])
        self.assertEqual(last["scope"], "agent")
        self.assertEqual(self.pc.recovery_listing(FakeVM("ls: no such file\n")), ([], {}))
        self.assertEqual(self.pc.app_uid(FakeVM("UID=1b2c-3d\n")), "1b2c-3d")

    def test_f27_starting_state_is_confirmed(self):
        # CI #1458: F35 rebooted the box just before F27; k3s had no kubeconfig yet, `k3s kubectl` reached the gateway
        # on localhost:8080 ("invalid character '<'"), the delete failed silently and the repair rightly saw an owner app.
        class Script:
            def __init__(self, *outs):
                self.outs, self.cmds = list(outs), []

            def run(self, cmd, timeout=None):
                self.cmds.append(cmd)
                return 0, self.outs.pop(0)

        gone = 'Error from server (NotFound): deployments.apps "broken-app" not found\nGONE=1\n'
        vm = Script("K3S=ok\nLAST=ok\n", "UID=1b2c\n", 'deployment.apps "broken-app" deleted\n' + gone)
        self.pc.delete_fixture_app(vm)
        self.assertIn("onemind-k3s-check", vm.cmds[0])                    # the gate's own check comes first
        self.assertIn("delete deployment broken-app", vm.cmds[2])
        html = "error: invalid character '<' looking for beginning of value\nGONE=0\n"
        with self.assertRaises(RuntimeError):
            self.pc.delete_fixture_app(Script("K3S=ok\nLAST=ok\n", "UID=1b2c\n", html))
        with self.assertRaises(RuntimeError):
            self.pc.delete_fixture_app(Script("K3S=ok\nLAST=ok\n", "UID=\n"))
        self.pc.diagnose = lambda vm, why: None
        with self.assertRaises(RuntimeError):
            self.pc.delete_fixture_app(Script("K3S=timeout\nLAST=fail G1: no kubeconfig on this boot\n"))
        src = open(os.path.join(ROOT, "test", "qemu", "powercut.py")).read()
        f27 = src[src.index('vm.mark("F27 corrupt'):src.index('record("F27"')]
        self.assertLess(f27.index("delete_fixture_app(vm)"), f27.index("empty_and_cut(vm)"))

    def test_section_25_and_the_harness_agree(self):
        text = open(os.path.join(ROOT, "test", "qemu", "CRITERIA-FIRSTBOOT.md")).read()
        sec = text[text.index("## 25. Amendment (2026-11-25, evening): F28h"):]
        for path in self.pc.DB_FILES:
            self.assertIn(path, sec)
        self.assertIn("**60 s**", sec)
        self.assertIn("`/data/k3s/agent/kubelet.kubeconfig` (nothing else)", sec)
        self.assertEqual(self.pc.AGENT_FILES.split(), ["/data/k3s/agent/*.crt", "/data/k3s/agent/*.key",
                                                       "/data/k3s/agent/kubelet.kubeconfig"])
        src = open(os.path.join(ROOT, "test", "qemu", "powercut.py")).read()
        # F33 runs between F27 and F28, and F28h inside F28 before the refused POSTs
        self.assertLess(src.index('record("F27"'), src.index('record("F33"'))
        self.assertLess(src.index('record("F33"'), src.index('record("F28h"'))
        self.assertLess(src.index('record("F28h"'), src.index("no_token = rescue_post"))

    def test_the_app_checks_answer_from_the_wait_loop_itself(self):
        """CI #1458: F28's wait for apps/broken-app succeeded, then a second kubectl call failed on its own and
        F28 read app_present=False. owner_app_present and app_uid now report the call that answered; an app that
        never answers is still absent (False / ""). Runs the real shell loops against a fake k3s."""
        import shutil, subprocess, tempfile
        if shutil.which("bash") is None:
            self.skipTest("needs bash")
        with tempfile.TemporaryDirectory() as d:
            os.mkdir(os.path.join(d, "bin"))
            fake = os.path.join(d, "bin", "k3s")
            with open(fake, "w") as f:  # fails until call $AFTER (never when AFTER=0), then answers
                f.write('#!/bin/bash\nn=$(( $(cat "$COUNT") + 1 )); echo $n > "$COUNT"\n'
                        '{ [ "$AFTER" = 0 ] || [ "$n" -lt "$AFTER" ]; } && { echo refused >&2; exit 1; }\n'
                        'case "$*" in *jsonpath*) printf uid-42;; *) echo deployment.apps/broken-app;; esac\n')
            os.chmod(fake, 0o755)
            count = os.path.join(d, "count")

            class ShellVM:
                def __init__(self, after):
                    self.after = after

                def run(self, cmd, timeout):
                    with open(count, "w") as f:
                        f.write("0")
                    env = {**os.environ, "PATH": os.path.join(d, "bin") + os.pathsep + os.environ["PATH"],
                           "COUNT": count, "AFTER": str(self.after)}
                    r = subprocess.run(["bash", "-c", cmd.replace("sleep 5", "sleep 0.2")], capture_output=True,
                                       text=True, env=env, timeout=timeout)
                    return r.returncode, r.stdout

            def calls():
                with open(count) as f:
                    return int(f.read())

            for after in (1, 3):  # answers at once, or on the third try: one call more would be the old bug
                self.assertTrue(self.pc.owner_app_present(ShellVM(after), wait=5))
                self.assertEqual(calls(), after)
                self.assertEqual(self.pc.app_uid(ShellVM(after), wait=5), "uid-42")
                self.assertEqual(calls(), after)
            self.assertFalse(self.pc.owner_app_present(ShellVM(0), wait=1))
            self.assertEqual(self.pc.app_uid(ShellVM(0), wait=1), "")
        src = open(os.path.join(ROOT, "test", "qemu", "powercut.py")).read()
        f28 = src[src.index('vm.mark("F28 owner app'):src.index('record("F28"')]
        self.assertIn("app = owner_app_present(vm)", f28)
        self.assertIn('"app_present": app,', f28)


class BootAgain(unittest.TestCase):
    """F26 failed in run 50470445761 (2026-12-19) with node_id=1d52bb4f1879/1: the box printed the full id, but
    boot_again matched "already configured" while its line was still arriving and kept the cut-off part."""
    CHUNKS = ["boot noise\nONEMIND-FIRSTBOOT: already configured role=hub node_id=1",
              "d52bb4f1879\n", "HEALTH-GATE: x RESULT committed-boot slot=A version=1\nroot@onemind:~# "]

    def make_vm(self):
        spec = importlib.util.spec_from_file_location("run_tests_pc", os.path.join(ROOT, "test", "qemu", "run-tests.py"))
        rt = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(rt)

        class Proc:
            returncode = None
            def poll(self):
                return None

        vm = rt.VM.__new__(rt.VM)
        vm.buf, vm.pos, vm.lock, vm.proc = "", 0, threading.Lock(), Proc()
        vm.failfast, vm._watch = False, None
        vm.restart = lambda tag: None
        vm.wait_gate = lambda *a, **k: ("committed-boot", "A", "1")
        vm.shell_ready = lambda: None
        return vm

    def feed(self, vm, chunks, gap=0.15):
        def run():
            for c in chunks:
                time.sleep(gap)
                with vm.lock:
                    vm.buf += c
        t = threading.Thread(target=run, daemon=True)
        t.start()
        return t

    def test_the_already_line_is_read_whole(self):
        pc = load()
        vm = self.make_vm()
        t = self.feed(vm, self.CHUNKS)
        al, g = pc.boot_again(vm, "after-cut")
        t.join()
        self.assertEqual(pc.NODE_ID.findall(al), ["1d52bb4f1879"])
        self.assertEqual(g, ("committed-boot", "A", "1"))

    def test_a_plain_match_on_the_partial_line_reads_the_cut_off_id(self):
        # The bug itself, without timing: only the first chunk has arrived.
        pc = load()
        vm = self.make_vm()
        vm.buf = self.CHUNKS[0]
        self.assertEqual(pc.NODE_ID.findall(vm.expect(pc.fb.ALREADY, 5).group(0)), ["1"])


class SettleProbe(unittest.TestCase):
    """The guest script F39 waits with, run for real against a fake systemctl and journalctl."""
    STARTED, SUCCEEDED, FAILED = ("39f53479d3a045ac8e11786248231fbf", "7ad2d189f7e94e70a38c781354912448",
                                  "d9b373ed55a64feb8242e02dbe79a49c")

    def look(self, unit, runs, marker="2026-12-31T12:55:33Z\n", wait=0, later=None):
        """(ok, facts) of settle_finished. `later` = (unit, runs, marker) from the third look on."""
        import subprocess, sys, tempfile
        pc = load()
        base = {"LoadState": "loaded", "ActiveState": "inactive", "SubState": "dead", "Result": "success",
                "ConditionResult": "yes", "ExecMainCode": "1", "ExecMainStatus": "0"}
        with tempfile.TemporaryDirectory() as d:
            mark = os.path.join(d, "k3s-settled")
            for n, (u, r, m) in enumerate([(unit, runs, marker), later or (unit, runs, marker)]):
                with open(os.path.join(d, f"show{n}"), "w") as f:
                    f.write("".join(f"{k}={v}\n" for k, v in {**base, **u}.items()))
                with open(os.path.join(d, f"log{n}"), "w") as f:
                    f.write("".join('{"MESSAGE_ID":"%s"}\n' % i for i in r))
                if m is not None:
                    with open(os.path.join(d, f"mark{n}"), "w") as f:
                        f.write(m)
            for name, body in (("systemctl", 'n=$(($(cat looks 2>/dev/null || echo 0) + 1)); echo $n > looks; p=$((n > 2)); '
                                             'rm -f k3s-settled; [ -e mark$p ] && cp mark$p k3s-settled; cat show$p'),
                               ("journalctl", 'cat log$(($(cat looks) > 2))')):
                with open(os.path.join(d, name), "w") as f:
                    f.write(f"#!/bin/sh\ncd '{d}'\n{body}\n")
                os.chmod(os.path.join(d, name), 0o755)
            env = {**os.environ, "PATH": d + os.pathsep + os.environ["PATH"]}
            r = subprocess.run([sys.executable, "-I", "-c", pc.SETTLE_PROBE, pc.SETTLE_UNIT, mark, str(wait), "0.01"],
                               capture_output=True, text=True, env=env, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return pc.settle_finished(FakeVM(r.stdout))

    def test_a_clean_end_with_the_marker_is_success(self):
        ok, facts = self.look({}, [self.STARTED, self.SUCCEEDED])
        self.assertTrue(ok, facts)

    def test_a_unit_systemd_has_forgotten_counts_by_systemds_own_message(self):
        gone = {"ConditionResult": "no", "ExecMainCode": "0"}
        self.assertTrue(self.look(gone, [self.STARTED, self.SUCCEEDED])[0])
        self.assertFalse(self.look(gone, [self.STARTED], wait=5)[0])   # the same facts, skipped: inactive alone is no success
        self.assertFalse(self.look(gone, [], wait=5)[0])               # never ran on this boot

    def test_failed_missing_and_unmarked_settles_are_named(self):
        for unit, runs, marker in (
                ({"ActiveState": "failed", "SubState": "failed", "Result": "exit-code", "ExecMainStatus": "1"},
                 [self.STARTED, self.FAILED], None),
                ({"ActiveState": "failed", "SubState": "failed", "Result": "exit-code", "ExecMainStatus": "1"},
                 [self.STARTED, self.SUCCEEDED, self.STARTED, self.FAILED], "an older run's\n"),
                ({"LoadState": "not-found", "ConditionResult": "no", "ExecMainCode": "0"}, [], "x\n"),
                ({}, [self.STARTED, self.SUCCEEDED], None),            # ended well, but no marker
                ({}, [self.STARTED, self.SUCCEEDED], "")):             # an empty marker is none
            ok, facts = self.look(unit, runs, marker, wait=30)
            self.assertFalse(ok, facts)
            self.assertTrue(facts.startswith("ended-without-success "), facts)

    def test_a_running_settle_is_waited_for_and_the_wait_ends(self):
        running = ({"ActiveState": "active", "SubState": "running", "ExecMainCode": "0"}, [self.STARTED], None)
        ok, facts = self.look(*running, wait=30, later=({}, [self.STARTED, self.SUCCEEDED], "t\n"))
        self.assertTrue(ok, facts)
        ok, facts = self.look(*running, wait=0.05)
        self.assertFalse(ok)
        self.assertTrue(facts.startswith("timeout "), facts)
        self.assertIn("ActiveState=active", facts)
        self.assertEqual(load().settle_finished(FakeVM("")), (False, "no answer"))


class F39Order(unittest.TestCase):
    """Run 52956036183: settle, started again by F28's reset, wrote k3s-settled after F39 had removed it. The next boot
    skipped settle, so the repair F39 judges never ran."""

    class Box:
        """settle is in its last 5 s: it ends when it is waited for, or else right after the damage."""
        def __init__(self, settle="finishes", stays=False):
            self.settle, self.stays, self.settling, self.marker = settle, stays, True, False
            self.damaged, self.at_cut = False, None

        def mark(self, msg):
            pass

        def end(self):
            if self.settling and self.settle == "finishes":
                self.marker = True
            self.settling = False

        def run(self, cmd, timeout=None):
            if "-I /run/f39-settle.py" in cmd:
                self.end()
                return 0, f"SETTLE={'ok' if self.marker else 'ended-without-success'} ActiveState=inactive\n"
            if "/run/f38-probe.py" in cmd:
                return 0, "F38REF=docker.io/x/coredns:1\nF38LAYER=/blob\nF38SNAP=/snap\n"
            if "systemctl stop k3s" in cmd:
                self.damaged, self.marker = True, self.stays
                out = f"HAD=yes\nGONE=yes\nUNSETTLED={'no' if self.marker else 'yes'}\n"
                self.end()
                return 0, out
            return 0, ""

        def kill(self):
            self.at_cut = self.marker
            raise StopIteration           # the rest of the case is the next boot

    def case(self, box, waits=True):
        pc = load()
        pc.k3s_healthy = lambda vm: (True, "ok")
        pc.recovery_listing = lambda vm: ([], {})
        pc.write_markers = lambda vm: {}
        pc.diagnose = lambda vm, why: None
        if not waits:                     # the old order: straight from "k3s is healthy" to the damage
            pc.settle_finished = lambda vm: (True, "not waited for")
        said = []
        pc.record = lambda test, ok, detail: said.append((test, ok, detail))
        try:
            pc.f38(box, "token")
        except StopIteration:
            pass
        return said

    def test_the_marker_is_not_written_again_after_the_damage(self):
        old, new = self.Box(), self.Box()
        self.case(old, waits=False)
        self.assertIs(old.at_cut, True)   # what the failing run had on its disk
        self.case(new)
        self.assertIs(new.at_cut, False)

    def test_a_settle_that_failed_fails_f39_before_any_damage(self):
        box = self.Box(settle="fails")
        said = self.case(box)
        self.assertEqual([(t, ok) for t, ok, _ in said], [("F39", False)])
        self.assertIn("settle did not finish, nothing was damaged", said[0][2])
        self.assertFalse(box.damaged)
        self.assertIsNone(box.at_cut)

    def test_a_marker_that_is_still_there_is_no_injection(self):
        box = self.Box(stays=True)
        said = self.case(box)
        self.assertEqual([(t, ok) for t, ok, _ in said], [("F39", False)])
        self.assertIn("injection not confirmed", said[0][2])
        self.assertIsNone(box.at_cut)     # no power cut on a box that would skip the repair

    def test_the_nine_checks_and_the_recovery_time_stay(self):
        pc = load()
        self.assertEqual(pc.HEALTHY_S, 900)
        self.assertEqual(pc.coredns_ready.__defaults__, (900,))
        src = open(os.path.join(ROOT, "test", "qemu", "powercut.py")).read()
        body = src[src.index("def f38(vm, token):"):src.index("def main():")]
        self.assertEqual(re.findall(r'"(\w+)": ', body[body.index("c = {"):body.index('record("F39", all(')]),
                         ["injected", "coredns_ready", "record_image_repaired", "record_names_coredns", "repaired_line",
                          "blob_back", "no_new_quarantine_folder", "markers_kept", "token_200"])


class PreRegistered(unittest.TestCase):
    def test_amendment_hash_is_registered(self):
        import hashlib
        d = os.path.join(ROOT, "test", "qemu")
        got = hashlib.sha256(open(os.path.join(d, "CRITERIA-FIRSTBOOT.md"), "rb").read()).hexdigest()
        lines = open(os.path.join(d, "PREREGISTRATION.sha256")).read().splitlines()
        # the current file's hash is registered (each later amendment appends its own line, so the note varies)
        self.assertTrue([l for l in lines if l.startswith(got + " ") and "CRITERIA-FIRSTBOOT.md" in l],
                        "CRITERIA-FIRSTBOOT.md changed after its hash was last registered")
        # The power-cut sections are §21, §22 and §25 (F26-F28, F28h and F33; first registered as §9/§10 with F13-F15,
        # then §12-§14 with F17-F20 on PR 1157/1155's branches). The hashes registered before the code are still in
        # the file, so the history of what was registered when is intact.
        for h in ("0adac04da0caa9dff936e6d0937fd2f76387c85dff493de2155a426261b07b88",
                  "60166bfb5bae78b8b865f5ce3e3059dbdd3d530232ed40ae196e9f955ebc5ab0",
                  "505308250e58ca08b3ae2e5b2da893fe9a4b7765230720196bab0582326d1da9",
                  "3d79aac266493d38ae566d56c421bdd31eada953312adab3f4dff1ce2b546ec5"):
            self.assertTrue([l for l in lines if l.startswith(h + " ") and "CRITERIA-FIRSTBOOT.md" in l], h)

    def test_section_22_points_at_the_power_cut_section_21(self):
        # Section 22 amends the F27 row of section 21 (PR 1323 review: one of its three cross-references still said
        # "Section 9", the disk-and-admin-tools amendment, left over from #1157's own numbering).
        crit = open(os.path.join(ROOT, "test", "qemu", "CRITERIA-FIRSTBOOT.md"), encoding="utf-8").read()
        s21 = crit[crit.index("\n## 21. "):crit.index("\n## 22. ")]
        s22 = crit[crit.index("\n## 22. "):crit.index("\n## 23. ")]
        self.assertIn("F26 and F27, a power cut", s21.splitlines()[1])
        self.assertIn("On the healthy box of F26", s21)                  # the words section 22 quotes
        self.assertIn('Section 21 said "on the healthy box of F26"', s22)
        self.assertEqual(s22.count("section 21") + s22.count("Section 21"), 3)
        self.assertIsNone(re.search(r"\b[Ss]ection (9|12)\b", s22), "section 22 still names #1157's own numbering")


if __name__ == "__main__":
    unittest.main()
