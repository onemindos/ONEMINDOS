# SPDX-License-Identifier: Apache-2.0
"""F84 (c) and (f) (CRITERIA-FIRSTBOOT.md section 73, WO-134): the verdict on stand-in recordings, and the recorder on a
made-up /proc with a clock of its own. No VM. On Linux the recorder also watches real processes once."""
import base64, importlib.util, inspect, json, os, subprocess, sys, tempfile, textwrap, time, unittest

from test_qemu_firstboot_checks import F81F83ScreenLock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, "test", "qemu", name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


FB, LR = load("firstboot"), load("lock_recorder")


def recording(file_after=0.8, programs=(), **facts):
    """A start whose first swaylock came at 30 s; the file says "locked" file_after seconds later (None: never)."""
    locked = None if file_after is None else 30.0 + file_after
    return {"session": 20.0, "late": False, "address": True, "lock": 30.0, "locked": locked, "written": locked,
            "programs": list(programs), **facts}


def program(name="chromium", started=25.0, same_look=False, kind=LR.WINDOW):
    return {"name": name, "kind": kind, "started": started, "seen": started, "same_look": same_look}


class Judge(unittest.TestCase):
    def checks(self, rec):
        return FB.f84_judge(True, {"A": "812", "B": "1", "C": "", "D": "1", "RECORD": rec}, F81F83ScreenLock.SHUT)[1]

    def verdict(self, rec):
        c = self.checks(rec)
        self.assertTrue(all(c[k] for k in ("a_desktop_up", "b_locked_at_start", "d_still_locked_after_boot_open",
                                           "e_locked")), c)
        return c["c_ready_says_locked"], c["f_nothing_opens_before_it"]

    def test_the_file_may_come_a_moment_after_the_lock(self):
        for after in (0.024, 0.8, 5.0):
            self.assertEqual(self.verdict(recording(after)), (True, True), after)

    def test_a_file_that_comes_too_late_or_never_fails(self):
        for after in (5.1, None):
            self.assertEqual(self.verdict(recording(after)), (False, True), after)
        self.assertFalse(self.verdict(recording(-0.1))[0])   # it said "locked" before any swaylock ran

    def test_no_lock_and_a_missing_address_fail(self):
        self.assertFalse(self.verdict(recording(lock=None))[0])
        self.assertFalse(self.verdict(recording(None, address=False))[0])

    def test_a_browser_before_the_file_fails_and_after_it_passes(self):
        self.assertEqual(self.verdict(recording(programs=[program()])), (True, False))
        self.assertEqual(self.verdict(recording(programs=[program(started=30.9, same_look=True)])), (True, True))

    def test_in_one_look_the_kernels_times_decide_and_a_tie_counts_as_before(self):
        for started, passes in ((30.7, False), (30.8, False), (30.805, False), (30.81, True)):
            self.assertEqual(self.verdict(recording(programs=[program(started=started, same_look=True)]))[1], passes, started)
        # A look that ended without "locked" has seen it before the file, whatever the times say.
        self.assertFalse(self.verdict(recording(programs=[program(started=99.0)]))[1])
        self.assertFalse(self.verdict(recording(programs=[program(started=99.0, same_look=True)], written=None))[1])

    def test_a_program_that_cannot_be_named_fails(self):
        self.assertFalse(self.verdict(recording(programs=[program("", None, kind=LR.UNKNOWN)]))[1])
        self.assertFalse(self.verdict(recording(programs=[program("", None, same_look=True, kind=LR.UNKNOWN)]))[1])

    def test_no_recording_or_one_that_began_too_late_fails(self):
        self.assertEqual(self.verdict(None), (False, False))
        self.assertFalse(self.verdict(recording(late=True))[1])
        self.assertFalse(self.verdict(recording(session=None))[1])


class Box:
    """A made-up /proc, and a clock that only sleep() and the steps below move."""
    WAYLAND = "7f00-7f01 r--p 0 00:00 0 /usr/lib/x86_64-linux-gnu/libwayland-client.so.0.23.1\n"

    def __init__(self, folder):
        self.proc, self.ready = os.path.join(folder, "proc"), os.path.join(folder, "screen-ready")
        os.makedirs(self.proc)
        self.now, self.steps, self.pid = 100.0, [], 500

    def write(self, pid, file, data):
        with open(os.path.join(self.proc, str(pid), file), "wb") as f:
            f.write(data if isinstance(data, bytes) else data.encode())

    def start(self, name, args=("x",), environ="", maps="", state="S"):
        self.pid += 1
        os.makedirs(os.path.join(self.proc, str(self.pid)))
        # The name can hold spaces and brackets; the 22nd field is the start in hundredths of a second.
        self.write(self.pid, "stat", f"{self.pid} (a) b) {state} 1 " + "0 " * 17 + f"{round(self.now * 100)} 0 0\n")
        for file, data in (("comm", name + "\n"), ("cmdline", "".join(a + "\0" for a in args)), ("environ", environ),
                           ("maps", maps)):
            self.write(self.pid, file, data)
        return self.pid

    def end(self, pid):
        for file in os.listdir(os.path.join(self.proc, str(pid))):
            os.unlink(os.path.join(self.proc, str(pid), file))
        os.rmdir(os.path.join(self.proc, str(pid)))

    def session(self):
        return self.start("labwc", environ=f"HOME=/h\0ONEMIND_SCREEN_READY={self.ready}\0")

    def say(self, text="locked\n"):
        with open(self.ready, "w") as f:
            f.write(text)
        os.utime(self.ready, (self.now, self.now))

    def at(self, second, step):
        self.steps.append((second, step))
        self.steps.sort(key=lambda s: s[0])

    def sleep(self, seconds):
        self.now += seconds
        while self.steps and self.steps[0][0] <= self.now:
            self.steps.pop(0)[1]()

    def record(self, uid=None, recorder=LR.Recorder):
        return recorder(os.getuid() if uid is None else uid, self.proc, clock=lambda: self.now, wall=lambda: self.now, ticks=100).run(self.sleep)


class OnAMadeUpBox(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.box = Box(folder.name)

    def good_start(self, file_at=103.8):
        b = self.box
        b.at(101, lambda: b.start("onemind-desktop", ("python3", "-I", "/usr/lib/onemind/onemind-desktop", "desktop")))
        b.at(102, b.session)
        b.at(102.5, lambda: b.start("python3", ("python3", "-I", "/usr/lib/onemind/onemind_display.py", "boot-lock")))
        b.at(103, lambda: b.start("swaylock", maps=b.WAYLAND))
        if file_at:
            b.at(file_at, b.say)
            b.at(file_at + 0.4, lambda: b.start("waybar", maps=b.WAYLAND))

    def judge(self):
        rec = json.loads(json.dumps(self.box.record()))   # as it comes over the serial console
        c = FB.f84_judge(True, {"RECORD": rec}, None)[1]
        return rec, c["c_ready_says_locked"], c["f_nothing_opens_before_it"]

    def test_a_good_start_passes_with_its_times(self):
        self.good_start()
        rec, in_time, nothing = self.judge()
        self.assertTrue(in_time and nothing, rec)
        self.assertAlmostEqual(rec["ms_lock_to_locked"], 800, delta=20)
        self.assertAlmostEqual(rec["ms_locked_to_first_after"], 400, delta=20)
        self.assertEqual((rec["programs"], rec["first_after"]["name"]), ([], "waybar"))
        self.assertEqual(rec["others"], ["labwc", "onemind-desktop", "python3 onemind_display.py", "swaylock"])
        self.assertLessEqual(rec["longest_gap_ms"], 50)

    def test_a_late_file_and_none_at_all_fail(self):
        self.good_start(file_at=108.1)
        rec, in_time, nothing = self.judge()
        self.assertFalse(in_time, rec)
        self.setUp()
        self.good_start(file_at=None)
        self.box.at(103.5, lambda: self.box.say("open: the box has no role yet\n"))
        rec, in_time, nothing = self.judge()
        self.assertFalse(in_time)
        self.assertEqual((rec["locked"], rec["text"]), (None, "open: the box has no role yet"))

    def test_sign_in_lock_is_a_lock_component_during_initialization(self):
        b = self.box

        def start_sign_in():
            pid = b.start("python3", (*LR.SIGN_IN_ENTRY, "9"), maps=b.WAYLAND)
            b.at(103.5, lambda: b.write(pid, "comm", "onemind-sign-in\n"))

        b.at(102, b.session)
        b.at(103, start_sign_in)
        b.at(103.8, b.say)
        b.at(104.2, lambda: b.start("waybar", maps=b.WAYLAND))
        rec, in_time, nothing = self.judge()
        self.assertTrue(in_time and nothing, rec)
        self.assertAlmostEqual(rec["ms_lock_to_locked"], 800, delta=20)
        self.assertIn("onemind-sign-in", rec["others"])

    def test_every_kind_of_window_before_the_file_fails(self):
        desktop = "/usr/lib/onemind/onemind-desktop"
        for name, args, maps in (("chromium", ("chromium", "--app=http://x/?token=secret"), ""), ("foot", ("foot",), ""),
                                 ("thunar", ("thunar",), ""), ("fuzzel", ("fuzzel",), ""), ("waybar", ("waybar",), ""),
                                 ("onemind-desktop", ("python3", "-I", desktop, "dashboard"), ""),
                                 ("python3", ("python3", "-I", desktop, "terminal"), ""),
                                 ("newterm", ("newterm",), Box.WAYLAND)):
            with self.subTest(name=name, args=args):
                self.setUp()
                self.good_start()
                self.box.at(103.4, lambda: self.box.start(name, args, maps=maps))
                rec, in_time, nothing = self.judge()
                self.assertTrue(in_time and not nothing, rec)
                self.assertAlmostEqual(rec["programs"][0]["ms_seen_to_locked"], 400, delta=20)
                self.assertNotIn("secret", json.dumps(rec))

    def test_the_address_and_a_window_library_may_come_after_the_name(self):
        self.good_start()
        b, pids = self.box, []
        b.steps = [s for s in b.steps if s[0] != 102]
        b.at(102, lambda: pids.append(b.start("labwc")))   # seen before its environment is there: one start in 28 (WO-70)
        b.at(102.2, lambda: b.write(pids[0], "environ", f"ONEMIND_SCREEN_READY={b.ready}\0"))
        rec, in_time, nothing = self.judge()
        self.assertTrue(in_time and nothing, rec)
        self.setUp()
        self.good_start()
        b = self.box
        b.at(103.5, lambda: pids.append(b.start("newterm")))
        b.at(103.6, lambda: b.write(pids[-1], "maps", b.WAYLAND))
        rec, _, nothing = self.judge()
        self.assertEqual((nothing, rec["programs"][0]["kind"]), (False, "window library"))

    def test_an_address_that_never_comes_fails(self):
        self.good_start()
        self.box.steps = [s for s in self.box.steps if s[0] != 102]
        self.box.at(102, lambda: self.box.start("labwc", environ="HOME=/h\0"))
        rec, in_time, _ = self.judge()
        self.assertFalse(in_time or rec["address"], rec)

    def test_a_program_that_cannot_be_named_fails_and_one_that_ended_does_not(self):
        self.good_start()
        self.box.at(103.4, lambda: self.box.start("", ()))
        rec, _, nothing = self.judge()
        self.assertEqual((nothing, rec["programs"][0]["kind"]), (False, "cannot be named"))
        self.setUp()
        self.good_start()
        b, pids = self.box, []
        # Python that is read once and then only waits to be collected: its arguments are gone, its name was known.
        b.at(103.2, lambda: pids.append(b.start("python3", ("python3", "/x/onemind_display.py", "arrange"))))
        b.at(103.3, lambda: b.write(pids[0], "cmdline", ""))
        b.at(103.4, lambda: b.end(pids[0]))
        rec, in_time, nothing = self.judge()
        self.assertTrue(in_time and nothing, rec)

    def test_a_slow_look_does_not_decide_the_order(self):
        for browser_at, passes in ((103.79, False), (104.1, True)):
            with self.subTest(browser_at=browser_at):
                self.setUp()
                self.good_start()
                b = self.box
                b.steps = [s for s in b.steps if s[0] < 103.8]

                def stall():   # half a second without a look: the file and the browser both come in it
                    for second, step in sorted(((103.8, b.say), (browser_at, lambda: b.start("chromium"))), key=lambda s: s[0]):
                        b.now = second
                        step()
                    b.now = 104.2
                b.at(103.7, stall)
                rec, in_time, nothing = self.judge()
                self.assertEqual((in_time, nothing), (True, passes), rec)
                self.assertGreater(rec["longest_gap_ms"], 400)
                self.assertEqual(rec["gaps_over_50_ms"], 1)

    def test_the_file_is_read_again_at_the_end_of_each_look(self):
        for browser_at, passes in ((103.79, False), (103.9, True)):
            with self.subTest(browser_at=browser_at):
                self.setUp()
                self.good_start()
                b = self.box
                b.steps = [s for s in b.steps if s[0] < 103.8]
                between = [(103.8, b.say), (browser_at, lambda: b.start("chromium"))]

                class HeldUp(LR.Recorder):
                    def read_file(self):   # one look is held up between its first reading and its list of programs
                        super().read_file()
                        if b.now >= 103.7:
                            while between:
                                b.now, step = between.pop(min(range(len(between)), key=lambda i: between[i][0]))
                                step()
                rec = json.loads(json.dumps(b.record(recorder=HeldUp)))
                self.assertEqual([p["same_look"] for p in rec["programs"]], [True], rec)
                self.assertEqual(not FB.f84_opened_before(rec), passes, rec)

    def test_a_program_that_hides_its_owner_is_seen_by_the_kernels_word(self):
        b, account = self.box, os.getuid() + 4000   # every folder here belongs to another account than the screen's
        kept = b.start

        def start(name, *args, user=account, **more):
            pid = kept(name, *args, **more)
            b.write(pid, "status", f"Name:\t{name}\nUid:\t0\t{user}\t0\t0\nGid:\t0\n")
        b.start = start
        self.good_start()
        b.at(103.4, lambda: start("chromium", user=account + 1))   # another account's
        rec = b.record(account)
        self.assertEqual((rec["programs"], FB.f84_file_in_time(rec)), ([], True), rec)
        self.setUp()
        b, kept = self.box, self.box.start
        b.start = start
        self.good_start()
        b.at(103.4, lambda: start("chromium"))
        self.assertEqual([p["name"] for p in b.record(account)["programs"]], ["chromium"])

    def test_a_recorder_that_began_too_late_fails(self):
        self.box.session()
        self.box.at(101, lambda: self.box.start("swaylock"))
        self.box.at(101.2, self.box.say)
        rec, _, nothing = self.judge()
        self.assertEqual((rec["late"], nothing), (True, False))

    def test_it_gives_up_when_no_session_comes(self):
        rec, in_time, nothing = self.judge()
        self.assertEqual((rec["session"], in_time, nothing), (None, False, False))


@unittest.skipUnless(os.path.exists("/proc/self/maps"), "needs Linux's /proc; the made-up one is tested everywhere")
class OnRealProcesses(unittest.TestCase):
    """The real /proc: the start's field, the clock, the environment, the name."""

    def start(self, name, **env):
        code = f"import time; open('/proc/self/comm', 'w').write({name!r}); time.sleep(60)"
        p = subprocess.Popen([sys.executable, "-I", "-c", code], env={"PATH": "/usr/bin:/bin", **env})
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)

    def test_it_sees_a_real_session_lock_and_open(self):
        with tempfile.TemporaryDirectory() as folder:
            ready = os.path.join(folder, "ready")

            def say():
                with open(ready, "w") as f:
                    f.write("locked\n")
            steps = [(0.3, lambda: self.start("labwc", ONEMIND_SCREEN_READY=ready)), (0.8, lambda: self.start("foot")),
                     (1.2, lambda: self.start("swaylock")), (1.7, say), (2.2, lambda: self.start("waybar"))]
            began = time.monotonic()

            def sleep(seconds):
                time.sleep(seconds)
                while steps and time.monotonic() - began >= steps[0][0]:
                    steps.pop(0)[1]()
            rec = LR.Recorder(os.getuid()).run(sleep)
        self.assertFalse(rec["late"], rec)
        self.assertTrue(FB.f84_file_in_time(rec), rec)
        self.assertTrue(0 < rec["ms_lock_to_locked"] < 5000, rec)
        self.assertLess(abs(rec["written"] - rec["locked"]), 0.5, rec)
        self.assertIn("foot", [p["name"] for p in FB.f84_opened_before(rec)])
        self.assertNotIn("waybar", [p["name"] for p in FB.f84_opened_before(rec)])


class Harness(unittest.TestCase):
    def test_the_unit_reaches_one_boot_only_and_starts_before_the_sign_in_service(self):
        args = FB.f84_recorder_args()
        self.assertEqual(args[::2], ["-smbios", "-smbios"])
        self.assertFalse(any("," in a.split(",value=", 1)[1] for a in args[1::2]))   # QEMU would cut the value there
        texts = {a.split("binary:", 1)[1].split("=", 1)[0]: base64.b64decode(a.split("binary:", 1)[1].split("=", 1)[1]).decode()
                 for a in args[1::2]}
        self.assertEqual(texts["systemd.unit-dropin.multi-user.target"], "[Unit]\nWants=onemind-f84-recorder.service\n")
        unit = texts["systemd.extra-unit.onemind-f84-recorder.service"].splitlines()
        for line in ("ConditionPathExists=/data/onemind-f84-recorder.py", "RequiresMountsFor=/data", "Before=greetd.service",
                     f"ExecStart={FB.PY} -I /data/onemind-f84-recorder.py /run/onemind-f84.json"):
            self.assertIn(line, unit)
        run, f84 = inspect.getsource(FB.desktop_firstboot), inspect.getsource(FB.f84)
        self.assertLess(run.index("f84_recorder_args()"), run.index("f85(vm"))          # before the VM's first start
        self.assertLess(f84.index("send_file(vm, F84_RECORDER"), f84.index("reboot_and_wait(vm)"))
        self.assertIn("rm -f /data/onemind-f84-recorder.py", FB.F84_READ)

    def test_the_recording_comes_back_whole_or_not_at_all(self):
        rec = recording(programs=[program()])
        block = "\n".join(textwrap.wrap(base64.b64encode(json.dumps(rec).encode()).decode(), 100))
        out = f"echo x | base64 -d\r\n== F84 RECORD BEGIN\n[  99.1] a console message\n{block}\n== F84 RECORD END\n"
        self.assertEqual(FB.f84_recording(out), rec)
        for bad in ("", "== F84 RECORD MISSING\nno such unit\n", out.replace(block[:50], ""), "== F84 RECORD BEGIN\n== F84 RECORD END\n"):
            self.assertIsNone(FB.f84_recording(bad), bad)


if __name__ == "__main__":
    unittest.main()
