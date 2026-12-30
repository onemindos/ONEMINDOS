# SPDX-License-Identifier: Apache-2.0
"""F97 and F98 (test/qemu/twoscreens.py, CRITERIA-TWO-SCREENS.md) without a guest: every way a pair of pictures must not
count, the two judges, the VNC and QMP exchanges against small servers, and the whole run against a scripted guest."""
import base64, contextlib, copy, gzip, hashlib, importlib.util, io, json, os, shutil, socket, struct, subprocess, sys
import tempfile, threading, types, unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
QEMU = ROOT / "test" / "qemu"
spec = importlib.util.spec_from_file_location("firstboot_two", QEMU / "firstboot.py")
FB = importlib.util.module_from_spec(spec)
spec.loader.exec_module(FB)
TS = FB.twoscreens
MEASURED, MEASURE = {}, TS.measure


def measured(fb, image, view):
    """measure(), once per picture and view: the cases below show the same few pictures again and again."""
    key = (hashlib.sha1(Path(image).read_bytes()).digest(), bytes(view)) if image and os.path.isfile(image) else None
    if key is None:
        return MEASURE(fb, image, view)
    if key not in MEASURED:
        MEASURED[key] = MEASURE(fb, image, view)
    return copy.deepcopy(MEASURED[key])


SIZES = TS.MODES


def paint(size, ground, *boxes):
    """A picture: a ground colour and (left, top, width, height, colour) boxes."""
    w, h = size
    data = bytearray(bytes(ground) * (w * h))
    for x, y, bw, bh, colour in boxes:
        for line in range(y, y + bh):
            data[3 * (line * w + x):3 * (line * w + x + bw)] = bytes(colour) * bw
    return bytes(data)


def locked(size, form):
    w, h = size
    boxes = [(w // 2 - 30, h // 3, 60, 40, FB.MARK_RED), (w // 2 - 60, h // 3 + 60, 120, 20, (0xF3, 0xF2, 0xEF))]
    return paint(size, FB.SIGN_IN_BACKGROUND, *boxes, *([(w // 2 - 80, h // 2, 160, 36, FB.SIGN_IN_ACCENT)] if form else []))


def desktop(size):
    return paint(size, (0x30, 0x60, 0x70), (0, 0, size[0], 34, TS.NOTICE_GROUND), (100, 80, 700, 500, (240, 240, 240)))


def own_window(size):
    return paint(size, TS.WINDOW[0], (size[0] // 2, 0, size[0] // 2, size[1], TS.WINDOW[1]))


def with_notice(size, lines=2, border=TS.NOTICE_BORDER):
    x, y = size[0] - 300, 48
    text = [(x + 12, y + 10 + 18 * n, 180, 11, TS.NOTICE_TEXT) for n in range(lines)]
    return paint(size, (0x30, 0x60, 0x70), (x + 10, y, 280, 2, border), (x, y + 10, 300, 40, border), (x + 10, y + 58, 280, 2, border),
                 (x + 2, y + 2, 296, 56, TS.NOTICE_GROUND), *text)


LOCKED, OPEN = (locked(SIZES[0], True), locked(SIZES[1], False)), (desktop(SIZES[0]), own_window(SIZES[1]))
EMPTY = paint(SIZES[1], (0, 0, 0))   # an open second screen with no window: the desktop has no wallpaper
SEEN = {f"Virtual-{n + 1}": {"enabled": True, "size": list(SIZES[n])} for n in range(2)}


class Case(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix="f97-", dir="/tmp")   # short: a unix socket's path has room for about 100 letters
        cls.addClassCleanup(shutil.rmtree, cls.dir)
        cls.good = {"locked": cls.shots(LOCKED), "open": cls.shots(OPEN)}

    @classmethod
    def ppm(cls, size, pixels):
        path = os.path.join(cls.dir, hashlib.sha1(pixels).hexdigest() + ".ppm")
        with open(path, "wb") as f:
            f.write(b"P6\n%d %d\n255\n" % tuple(size) + pixels)
        return path

    @classmethod
    def shot(cls, size, pixels, view=None):
        return measured(FB, cls.ppm(size, pixels), TS.fields(*size, pixels) if view is None else view)

    @classmethod
    def shots(cls, pictures):
        return [cls.shot(SIZES[n], pictures[n]) for n in range(2)]

    def state(self, which="locked", seen=SEEN, shots=None):
        shots = copy.deepcopy(self.good[which]) if shots is None else shots
        return {"problems": TS.capture_problems(seen, shots), "outputs": seen, "shots": shots}


class Pictures(Case):
    def test_two_good_captures_count(self):
        self.assertEqual(self.state()["problems"], [])
        self.assertEqual(self.state("open")["problems"], [])

    def refused(self, why, **state):
        got = self.state(**state)
        self.assertTrue(any(why in p for p in got["problems"]), got["problems"])
        self.assertFalse(TS.both_covered(FB, got))
        self.assertFalse(TS.both_open(FB, got))

    def test_a_missing_screen(self):
        self.refused("Virtual-2: not connected", seen={"Virtual-1": SEEN["Virtual-1"]})
        self.refused("Virtual-1: not connected", seen={})

    def test_a_screen_the_compositor_does_not_use(self):
        for there in ({"enabled": False, "size": list(SIZES[1])}, {"enabled": True, "size": [None, None]}):
            self.refused("Virtual-2: not in use", seen={**SEEN, "Virtual-2": there})

    def test_a_blank_screen(self):
        for colour in ((0, 0, 0), FB.SIGN_IN_BACKGROUND, FB.LOCKED_RGB):
            self.refused("Virtual-2: blank", shots=[self.good["locked"][0], self.shot(SIZES[1], paint(SIZES[1], colour))])

    def test_an_open_second_screen_must_show_the_window(self):
        for picture in (EMPTY, desktop(SIZES[1]), paint(SIZES[1], TS.WINDOW[0]), LOCKED[1]):
            shot = self.shot(SIZES[1], picture)
            self.assertFalse(TS.shows_window(shot))
            got = self.state(shots=[self.good["open"][0], shot])
            holds = {"SIGNIN": "410", "SECOND": "2"}
            self.assertFalse(TS.f97_judge(FB, self.state(), holds, self.state(), holds, "0", got)["d_both_open_after_the_right_password"])
        self.assertTrue(TS.shows_window(self.good["open"][1]))
        self.assertFalse(TS.shows_window({}))

    def test_an_old_picture(self):
        """QEMU still has the locked frame while the compositor already shows the desktop, and the other way round."""
        for picture, now in ((LOCKED, OPEN), (OPEN, LOCKED)):
            old = self.shot(SIZES[1], picture[1], TS.fields(*SIZES[1], now[1]))
            self.refused("Virtual-2: not what the compositor shows now", shots=[self.good["locked"][0], old])

    def test_no_picture_from_qemu_or_from_the_compositor(self):
        self.refused("Virtual-2: not captured", shots=[self.good["locked"][0], {}])
        self.refused("not what the compositor shows", shots=[self.good["locked"][0], self.shot(SIZES[1], LOCKED[1], b"")])
        self.assertEqual(TS.measure(FB, None, b""), {})
        self.assertEqual(TS.measure(FB, os.path.join(self.dir, "none.ppm"), b""), {})

    def test_two_captures_of_one_screen(self):
        one = self.good["locked"][0]
        self.refused("both captures are of one screen", shots=[one, one])
        same = {**SEEN, "Virtual-2": SEEN["Virtual-1"]}      # also when both screens had the same size
        self.refused("both captures are of one screen", seen=same, shots=[one, one])
        self.refused("both captures are of one screen", shots=list(reversed(self.good["locked"]))[:1] * 2)

    def test_swapped_captures(self):
        self.refused("the capture is", shots=list(reversed(self.good["locked"])))

    def test_one_uncovered_screen_is_not_covered(self):
        for shots in ([self.good["locked"][0], self.good["open"][1]], [self.good["open"][0], self.good["locked"][1]]):
            got = self.state(shots=shots)
            self.assertEqual(got["problems"], [])
            self.assertFalse(TS.both_covered(FB, got))
            self.assertFalse(TS.both_open(FB, got))

    def test_the_form_is_on_exactly_one_screen(self):
        for forms in ((True, True), (False, False)):
            self.assertFalse(TS.both_covered(FB, self.state(shots=self.shots([locked(SIZES[n], forms[n]) for n in range(2)]))))

    def test_a_ticking_clock_is_still_the_same_picture(self):
        later = paint(SIZES[1], FB.SIGN_IN_BACKGROUND, (482, 256, 60, 40, FB.MARK_RED), (452, 316, 100, 20, (0xF3, 0xF2, 0xEF)))
        self.assertGreaterEqual(TS.alike(TS.fields(*SIZES[1], later), TS.fields(*SIZES[1], LOCKED[1])), TS.SAME_SHARE)

    def test_the_sizes_differ_and_the_device_has_both_heads(self):
        self.assertNotEqual(*SIZES)
        self.assertIn(f"id={TS.DEVICE},max_outputs=2", TS.DISPLAY)

    def test_the_notice(self):
        for size in SIZES:
            self.assertEqual(TS.notice_box(*size, with_notice(size)), 2)
            self.assertEqual(TS.notice_box(*size, with_notice(size, lines=1)), 1)      # the masked "OneMind" alone
            self.assertEqual(TS.notice_box(*size, with_notice(size, lines=0)), 0)
            self.assertEqual(TS.notice_box(*size, with_notice(size, border=(0xFF, 0, 0))), 0)
        for size, picture in (*zip(SIZES, LOCKED), *zip(SIZES, OPEN)):
            self.assertEqual(TS.notice_box(*size, picture), 0)


HELD = {"SIGNIN": "410", "SECOND": "2"}


class Judges(Case):
    def f97(self, **change):
        a = {"before": self.state(), "lock": HELD, "wrong": self.state(), "lock_after": HELD, "left": "0", "opened": self.state("open"), **change}
        return TS.f97_judge(FB, *a.values())

    def test_f97(self):
        self.assertEqual(set(self.f97().values()), {True})
        gone = self.state(seen={"Virtual-1": SEEN["Virtual-1"]})
        half = self.state(shots=[self.good["locked"][0], self.good["open"][1]])
        for change in ({"before": gone}, {"before": half}, {"before": self.state("open")}, {"lock": {}}, {"lock": {**HELD, "SECOND": "124"}},
                       {"lock": {**HELD, "SIGNIN": ""}}, {"wrong": gone}, {"wrong": half}, {"wrong": self.state("open")},
                       {"lock_after": {**HELD, "SIGNIN": "411"}}, {"lock_after": {**HELD, "SECOND": "0"}}, {"left": "1"}, {"left": None},
                       {"opened": gone}, {"opened": half}, {"opened": self.state()}):
            self.assertIn(False, self.f97(**change).values(), list(change))

    FACTS = {"FAILED": "1", "LEFT": "0", "STILL": "0", "LOCKED": "0"}
    NOTE = ("OneMind", TS.SUMMARY, TS.BODY)

    def f98(self, **change):
        a = {"before": self.state("open"), "facts": self.FACTS, "listed": [self.NOTE], "drawn": [[0, 0], [2, 0]], "after": self.state(),
             "lock": HELD, **change}
        return TS.f98_judge(FB, *a.values())

    def test_f98(self):
        self.assertEqual(set(self.f98().values()), {True})
        self.assertEqual(set(self.f98(listed=[("thunar", "a", "b"), self.NOTE], drawn=[[0, 3]]).values()), {True})
        noticed = self.state(shots=[self.shot(SIZES[0], with_notice(SIZES[0])), self.good["open"][1]])
        for change in ({"before": self.state()}, {"before": noticed}, {"facts": {**self.FACTS, "FAILED": "0"}}, {"facts": {}},
                       {"facts": {**self.FACTS, "LEFT": "1"}}, {"facts": {**self.FACTS, "LOCKED": "1"}}, {"facts": {**self.FACTS, "STILL": "1"}}, {"listed": None}, {"listed": []},
                       {"listed": [self.NOTE, self.NOTE]}, {"listed": [("OneMind", TS.SUMMARY, "")]}, {"listed": [("x", *self.NOTE[1:])]},
                       {"drawn": []}, {"drawn": [[0, 0]]}, {"drawn": [[1, 1]]}, {"after": self.state("open")}, {"lock": {}}):
            self.assertIn(False, self.f98(**change).values(), list(change))

    def test_f98_applies_only_with_both_parts(self):
        self.assertEqual(TS.f98_missing({"COMMAND": "yes", "NOTICE": "yes"}), "")
        for facts in ({"COMMAND": "no", "NOTICE": "no"}, {"COMMAND": "yes", "NOTICE": "no"}, {"COMMAND": "no", "NOTICE": "yes"}):
            self.assertTrue(TS.f98_missing(facts))
        for silent in ({}, {"COMMAND": "yes"}, {"COMMAND": "", "NOTICE": ""}):                # no answer is not "not applicable"
            self.assertRaises(RuntimeError, TS.f98_missing, silent)

    def test_makos_answer(self):
        n = {k: {"type": "s", "data": v} for k, v in zip(("app-name", "summary", "body"), self.NOTE)}
        self.assertEqual(TS.notices(json.dumps({"type": "aa{sv}", "data": [[n]]})), [self.NOTE])
        for broken in ("", "{}", '{"data": [[{}]]}', "Call failed"):
            self.assertIsNone(TS.notices(broken))


class Wires(Case):
    def served(self, server, client):
        ours, theirs = socket.socketpair()
        ours.settimeout(5), theirs.settimeout(5)
        worker = threading.Thread(target=server, args=(theirs,))
        worker.start()
        try:
            with ours:
                return client(ours)
        finally:
            worker.join(10)
            theirs.close()

    def vnc(self, answer, got, auth=1):
        def server(c):
            with contextlib.suppress(OSError, RuntimeError):
                c.sendall(b"RFB 003.008\n"), got.append(TS.exactly(c, 12))
                c.sendall(bytes((1, auth))), got.append(TS.exactly(c, 1)), c.sendall(bytes(4)), TS.exactly(c, 1)
                c.sendall(struct.pack(">HH16xI", 640, 480, 4) + b"QEMU"), got.append(TS.exactly(c, 8)), got.append(TS.exactly(c, 24))
                for reason, status in ((0, 0), (1, answer)):   # QEMU also reports a size of its own; that is no answer
                    c.sendall(struct.pack(">BxHHHHHiB3x16x", 0, 1, reason, status, 640, 480, -308, 1))
        return server

    def test_the_second_screen_is_plugged_in(self):
        got = []
        self.served(self.vnc(4, got), lambda c: TS.ask_for_size(c, *SIZES[1]))
        self.assertEqual(struct.unpack(">BxHHB", got[-1][:7]), (251, *SIZES[1], 1))
        self.assertEqual(struct.unpack(">HHI", got[-1][16:]), (*SIZES[1], 0))

    def test_a_refusal_is_an_error(self):
        for server in (self.vnc(3, []), self.vnc(4, [], auth=2), lambda c: c.sendall(b"nothing here"), lambda c: c.close()):
            with self.assertRaises((RuntimeError, OSError)):
                self.served(server, lambda c: TS.ask_for_size(c, *SIZES[1]))

    def test_each_head_is_named_and_an_old_file_never_counts(self):
        path, images, asked = os.path.join(self.dir, "q"), [os.path.join(self.dir, n) for n in ("a.ppm", "b.ppm")], []
        for image in images:
            Path(image).write_text("old")
        listener = socket.socket(socket.AF_UNIX)
        self.addCleanup(listener.close)
        listener.bind(path), listener.listen(1)

        def server():
            conn, _ = listener.accept()
            with conn, conn.makefile("rwb") as wire:
                wire.write(b'{"QMP": {}}\n'), wire.flush()
                for line in wire:
                    command = json.loads(line)
                    a, answer = command.get("arguments"), {"return": {}}
                    if a:
                        asked.append((a["device"], a["head"]))
                        if a["head"]:
                            answer = {"error": {"desc": "no surface"}}
                        else:
                            Path(a["filename"]).write_text("new")
                    wire.write(b'{"event": "X"}\n' + json.dumps(answer).encode() + b"\n"), wire.flush()
        worker = threading.Thread(target=server)
        worker.start()
        self.assertEqual(TS.screendumps(path, images), [images[0], None])
        worker.join(10)
        self.assertEqual(asked, [(TS.DEVICE, 0), (TS.DEVICE, 1)])
        self.assertEqual(Path(images[0]).read_text(), "new")
        self.assertFalse(os.path.exists(images[1]))


class Guest:
    """The guest and QEMU of one run: `screens` is what both screens show; the answers follow it."""
    board = "x86_64-efi"

    def __init__(self, parts="yes", stuck=False, broken=None, window="yes", closes="yes", idle="3600", back="yes", late=None):
        self.idle, self.back, self.late, self.asked, self.saved = idle, back, late, [], []
        self.window, self.closes, self.viewer = window, closes, mock.Mock()
        self.extra_args = ["-smbios", "x", "-device", FB.DISPLAY_DEVICE, "-qmp", "unix:/w/f36.qmp,server=on,wait=off"]
        self.had, self.parts, self.stuck, self.broken = list(self.extra_args), parts, stuck, broken
        self.screens, self.proc, self.owner_password, self.buf, self.killed = LOCKED, None, "p", "", False

    def mark(self, _): pass
    def shell_ready(self): pass
    def here(self): return len(self.buf)
    def since(self, i): return self.buf[i:]

    def restart(self, _):
        self.args, self.proc = list(self.extra_args), types.SimpleNamespace(poll=lambda: None)

    def kill(self): self.killed = True

    def expect(self, pattern, _):
        if self.broken and self.broken in pattern:
            raise TimeoutError("the guest did not come up")

    def run(self, cmd, timeout=None):
        if "f97-look" in cmd and "-I" in cmd:
            out = {n: {**SEEN[n], "view": base64.b64encode(TS.fields(*SIZES[k], self.screens[k])).decode()} for k, n in enumerate(SEEN)}
            return 0, "LOOK=" + json.dumps(out) + "\n"
        return 0, ""

    def probe(self, _vm, script, args="", timeout=0):
        self.asked.append(script)
        if script.endswith(TS.IDLE_LONG + TS.IDLE_NOW):
            assert self.screens is LOCKED, "the idle lock is set before the first picture"
            return f"KEPT=yes\nIDLE={self.idle}\n"
        if script.endswith(TS.IDLE_BACK):
            return f"BACK={self.back}\n"
        if script.endswith(TS.WINDOW_SAID):
            return "SAID=TypeError: no converter\n" if self.window != "yes" else "SAID=WINDOW=77\n"
        if script.endswith(TS.LOCKS):
            if self.late == sum(s.endswith(TS.LOCKS) for s in self.asked):   # the idle lock comes on
                self.screens = LOCKED
            return f"LOCKS={2 if self.screens is LOCKED else 0}\n"
        if script.endswith(TS.OPEN_WINDOW):
            if self.window == "yes" and self.screens is not LOCKED:   # a lock covers a window that opens behind it
                self.screens = OPEN
            return "SHOWN=77\n" if self.window == "yes" else "SHOWN=\n"
        if script.endswith(TS.CLOSE_WINDOW):
            self.screens = (OPEN[0], EMPTY)
            return f"CLOSED={self.closes}\n"
        if "COMMAND" in script:
            return f"COMMAND={self.parts}\nNOTICE={self.parts}\n"
        return "LEFT=0\n" if "LEFT" in script else "SIGNIN=410\nSECOND=2\n" if self.screens is LOCKED else "SIGNIN=\nSECOND=124\n"

    def type(self, _vm, *words):
        if "+secret" in words and not self.stuck:
            self.screens = (OPEN[0], EMPTY)

    def send(self, _):
        n = {k: {"data": v} for k, v in zip(("app-name", "summary", "body"), Judges.NOTE)}
        self.buf += "FAILED=1\nLEFT=0\nNOTICES=" + json.dumps({"data": [[n]]}) + f"\nSTILL={int(self.late == 0)}\nLOCKED=0\n"
        assert self.screens[1] is EMPTY, "the window is closed before the lock is made to fail"
        self.noticed, self.screens = True, LOCKED


class WholeRun(Case):
    def go(self, guest, owner=True, notice=True):
        results, env = {}, {}

        def dumps(_path, images):
            for n, image in enumerate(images):
                picture = with_notice(SIZES[n]) if "notice" in image and notice and not n else guest.screens[n]
                shutil.copy(self.ppm(SIZES[n], picture), image)
            return images
        clock = types.SimpleNamespace(now=0.0)
        fake_time = types.SimpleNamespace(time=lambda: clock.now, sleep=lambda s: setattr(clock, "now", clock.now + s))
        harness = {**vars(FB), "run_probe": guest.probe, "f8x_type": guest.type, "send_file": lambda *_: None,
                   "failed_journal": lambda _vm, _work, also: guest.saved.append((guest.killed, also))}
        with mock.patch.multiple(TS, measure=measured, screendumps=dumps, plug_in=lambda *a: setattr(guest, "plugged", a) or guest.viewer, time=fake_time), \
                contextlib.redirect_stdout(io.StringIO()) as said:
            self.details = {}
            TS.run(guest, self.dir, owner, lambda t, ok, d: self.details.update({t: d}) or results.setdefault(t, []).append((ok, d)), env, harness)
        return {t: [ok for ok, _ in r] for t, r in results.items()}, env, said.getvalue()

    def test_an_image_with_both_parts(self):
        guest = Guest()
        self.assertEqual(self.go(guest)[:2], ({"F97": [True], "F98": [True]}, {}))
        self.assertIn(TS.DISPLAY, guest.args)
        self.assertNotIn(FB.DISPLAY_DEVICE, guest.args)
        self.assertEqual(guest.args[-1], f"unix:{os.path.abspath(self.dir)}/f97.vnc,display={TS.DEVICE},head=1")
        self.assertEqual(guest.plugged[1], SIZES[1])
        self.assertEqual(guest.extra_args, guest.had)
        self.assertTrue(guest.killed)
        guest.viewer.close.assert_called_once_with()   # connected for the whole boot, then closed

    def test_an_image_without_them_is_not_applicable_and_never_a_pass(self):
        results, env, said = self.go(Guest(parts="no"))
        self.assertEqual(results, {"F97": [True]})
        self.assertIn("no Lock command", env["not_applicable"]["F98"])
        self.assertIn("===> F98: NOT APPLICABLE", said)

    def test_a_missing_notice_fails(self):
        self.assertEqual(self.go(Guest(), notice=False)[0], {"F97": [True], "F98": [False]})

    def test_a_screen_that_stays_shut_fails(self):
        self.assertEqual(self.go(Guest(stuck=True))[0], {"F97": [False], "F98": [False]})

    def test_an_empty_second_screen_fails(self):
        guest = Guest(window="no")
        self.assertEqual(self.go(guest)[0], {"F97": [False], "F98": [False]})
        self.assertIn("the harness's window did not come up: TypeError: no converter", self.details["F97"])
        self.assertEqual(guest.saved, [(False, {"window's output": "TypeError: no converter"})])   # before the guest goes off

    def test_a_lock_that_comes_up_is_named(self):
        """At the look for F97, before F98's step, and while the notice is looked at."""
        for late, case in ((1, "F97"), (2, "F98"), (0, "F98")):
            results, _, _ = self.go(Guest(late=late))
            self.assertEqual(results, {"F97": [case == "F98"], "F98": [False]}, late)
            self.assertIn(TS.CAME_UP, self.details[case])

    def test_the_idle_lock_is_kept_out_and_put_back(self):
        guest = Guest()
        self.go(guest)
        self.assertEqual(sum(s.endswith(TS.IDLE_BACK) for s in guest.asked), 1)
        self.assertEqual(self.go(Guest(idle="60"))[0], {"F97": [False], "F98": [False]})
        self.assertEqual(self.go(Guest(back="no"))[0], {"F97": [True], "F98": [False]})
        self.assertEqual(self.go(Guest(parts="no", back="no"))[:2], ({"F97": [True], "F98": [False]}, {}))
        for broken in (Guest(window="no"), Guest(closes="no"), Guest(idle="60")):
            self.go(broken)
            self.assertTrue(any(s.endswith(TS.IDLE_BACK) for s in broken.asked))

    def test_a_window_that_does_not_close_fails_f98(self):
        self.assertEqual(self.go(Guest(closes="no"))[0], {"F97": [True], "F98": [False]})

    def test_a_guest_that_does_not_answer_fails_both_once(self):
        for guest, owner in ((Guest(broken="already configured"), True), (Guest(parts=""), True), (Guest(), False)):
            results, env, _ = self.go(guest, owner)
            self.assertEqual(results["F98"], [False])
            self.assertEqual(len(results["F97"]), 1)
            self.assertEqual(env, {})
            self.assertEqual(guest.extra_args, guest.had)


class IdleFiles(unittest.TestCase):
    CONF = ("# head\ntimeout 60 '/usr/lib/onemind/onemind-display lock'\nbefore-sleep '/usr/lib/onemind/onemind-display lock'\n"
            "timeout 60 'wlopm --off \"*\"' resume 'wlopm --on \"*\"'\n")

    def test_only_the_lock_time_changes_and_comes_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            d, saved = Path(tmp, "display"), {"settings.json": json.dumps({"blank_after_minutes": 1, "lock_after_minutes": 1}, indent=2) + "\n",
                                              "swayidle.conf": self.CONF}
            d.mkdir()
            for name, text in saved.items():
                (d / name).write_text(text)

            def sh(script):
                script = script.replace("/data/onemind/display", str(d)).replace("/run/f97-display", tmp + "/kept")
                return subprocess.run(["bash"], input='ok() { echo "$1=$2"; }\n' + script, text=True, capture_output=True).stdout
            self.assertEqual(sh(TS.IDLE_LONG), "KEPT=yes\n")
            self.assertEqual((d / "swayidle.conf").read_text(), self.CONF.replace("timeout 60 '/usr", "timeout 3600 '/usr"))
            self.assertEqual(json.loads((d / "settings.json").read_text()), {"blank_after_minutes": 1, "lock_after_minutes": 60})
            self.assertEqual(sh(TS.IDLE_BACK), "BACK=yes\n")
            self.assertEqual({n: (d / n).read_text() for n in saved}, saved)


class Evidence(unittest.TestCase):
    PASSWORD, TOKEN = "abcdefghijkmnpqrstuvwxyz", "ab" * 32

    def script(self, journal):
        """The guest's script, run here with a journalctl of our own."""
        body = FB.JOURNAL_SAVE.split("import base64, gzip", 1)[1]
        said, fake = io.StringIO(), types.SimpleNamespace(returncode=0, stdout=journal.encode())
        with mock.patch.object(subprocess, "run", return_value=fake), contextlib.redirect_stdout(said):
            exec(compile("import base64, gzip" + body, "save", "exec"), {"typed_secret": lambda: f"{self.PASSWORD} {self.TOKEN}"})
        return said.getvalue()

    def save(self, answer, verdict="FAIL", also=None):
        with tempfile.TemporaryDirectory() as work, contextlib.redirect_stdout(io.StringIO()) as said, \
                mock.patch.object(FB, "RESULTS", [{"test": "F84", "verdict": "PASS"}, {"test": "F97", "verdict": verdict}]), \
                mock.patch.object(FB, "send_file"), mock.patch.object(FB, "run_with_secret", side_effect=answer) as asked:
            vm = types.SimpleNamespace(failfast=True, owner_password=self.PASSWORD, proc=types.SimpleNamespace(poll=lambda: None),
                                       since=lambda _: "ONEMIND OWNER TOKEN: " + self.TOKEN)
            name = FB.failed_journal(vm, work, also)
            again = FB.failed_journal(vm, work, also)
            self.assertTrue(vm.failfast)
            self.assertIsNone(again)
            return name, "".join(p.read_text() for p in Path(work).iterdir()), said.getvalue(), asked

    def test_no_password_token_or_code_is_saved(self):
        hidden = [self.PASSWORD, self.TOKEN, "om_plg_Zz91aa", "eyJhbGciOi", "ABCD-EFGH-1234", "Aa1" * 12, "hunter22", "cd" * 32]
        journal = (f"typed {hidden[0]}\nowner {hidden[1]}\nplugin {hidden[2]}\nAuthorization: Bearer {hidden[3]}\nenter {hidden[4]}\n"
                   f"session {hidden[5]}\npassword={hidden[6]}\ndigest {hidden[7]}\n[ 12.5] box labwc[7]: Traceback (most recent call last):\n")
        name, text, _, asked = self.save(lambda *_: (0, self.script(journal)), also={"window's output": "TypeError"})
        self.assertEqual(name, "journal-F97.txt")
        for secret in hidden:
            self.assertNotIn(secret, text)
        self.assertIn("labwc[7]: Traceback", text)
        self.assertIn("TypeError", text)
        self.assertNotIn(self.PASSWORD, asked.call_args[0][1])       # it goes in on standard input
        self.assertNotIn("Traceback", self.script(journal))          # nothing on the console looks like a fatal sign

    def test_a_secret_that_is_left_is_never_written(self):
        name, text, said, _ = self.save(lambda *_: (0, ""), also={"window's output": self.PASSWORD})
        self.assertEqual((name, text), (None, ""))
        self.assertIn("not saved", said)

    def test_a_guest_without_an_answer_leaves_a_note(self):
        name, text, _, _ = self.save(TimeoutError("no prompt"))
        self.assertIn("no journal: TimeoutError", text)
        self.assertEqual(self.save(None, verdict="PASS")[:2], (None, ""))

    def test_every_displayed_case_is_followed_by_it(self):
        import inspect
        src = inspect.getsource(FB.desktop_firstboot)
        for case in ("f36", "f44", "f67", "f68", "f87", "f81_to_f83", "f84", "f86", "f92", "f93", "f96"):
            after = src[src.index(f" {case}(vm"):]
            self.assertLess(after.index("failed_journal(vm, args.work)"), min(after.find("poweroff"), 700), case)
        self.assertIn("failed_journal(vm, work)", inspect.getsource(FB.f85))


class Wiring(unittest.TestCase):
    def test_the_guests_scripts_parse(self):
        compile(TS.LOOK, "look", "exec")
        compile(TS.SHOW, "show", "exec")
        compile(FB.JOURNAL_SAVE, "journal", "exec")
        for script in (TS.IDLE_LONG, TS.IDLE_NOW, TS.IDLE_BACK, TS.LOCKS, TS.WINDOW_SAID, TS.OPEN_WINDOW, TS.CLOSE_WINDOW, TS.F98_HAS, TS.F98_STEP):
            self.assertEqual(subprocess.run(["bash", "-n"], input=(FB.SCREEN_ENV + script).encode()).returncode, 0)

    def test_the_window_needs_no_cairo(self):
        self.assertNotIn("cr.", TS.SHOW)
        self.assertNotIn('"draw"', TS.SHOW)
        for colour in TS.WINDOW:
            self.assertIn(str(colour), TS.SHOW)

    def test_the_step_always_ends_with_the_ordinary_lock(self):
        step = TS.F98_STEP
        self.assertLess(step.index("trap lock_again EXIT"), step.index("unshare --mount"))
        self.assertIn("--propagation private", step)

    def test_it_runs_after_every_other_check_with_the_guest_off(self):
        import inspect
        src = inspect.getsource(FB.desktop_firstboot)
        self.assertLess(src.index("f96(vm, args.work)"), src.index("vm.poweroff()"))
        self.assertLess(src.index("vm.poweroff()"), src.index("twoscreens.run(vm, args.work, owner, record, env"))
        self.assertEqual(FB.DISPLAY_DEVICE, "VGA,edid=on,xres=1280,yres=800")   # the display of every other check

    def test_the_criteria_are_registered(self):
        digest = hashlib.sha256((QEMU / "CRITERIA-TWO-SCREENS.md").read_bytes()).hexdigest()
        self.assertIn(f"{digest}  CRITERIA-TWO-SCREENS.md  ", (QEMU / "PREREGISTRATION.sha256").read_text())

    def test_the_texts_are_those_of_the_criteria(self):
        said = (QEMU / "CRITERIA-TWO-SCREENS.md").read_text()
        self.assertIn(f'"{TS.SUMMARY}" and "{TS.BODY}"', said)


if __name__ == "__main__":
    unittest.main()
