# SPDX-License-Identifier: Apache-2.0
"""The box's lock stays up after the right password until the page behind it can be seen, and a lock that is asked for in
that time wins. The sign-in screen's side (onemind_sign_in.py) and its keeper's (onemind_display.py). No compositor,
browser or gateway runs here."""
import fcntl
import inspect
import json
import os
import pathlib
import runpy
import socket
import socketserver
import subprocess
import sys
import tempfile
import threading
import unittest
import unittest.mock

import test_sign_in as base

si, disp = base.si, base.disp
LAYERS = pathlib.Path(__file__).resolve().parents[2] / "os/rootfs/layers"
LAUNCHER, ONEMIND = LAYERS / "desktop-pc/usr/lib/onemind/onemind-desktop", LAYERS / "onemind/usr/lib/onemind"
NUMBER, PROFILE, END = "1" * 32, "a" * 32, "e" * 32


def state(number=NUMBER, shown=False):
    return 200, {"state": "live", "opening": {"number": number, "shown": shown, "seconds": 0.2}}, None


class NothingOpensBehindTheLock(unittest.TestCase):
    """After the right password the seat is live in the gateway while the lock still waits for the page. A terminal that
    is asked for in that time is refused. The real launcher asks the real seat socket here; only the gateway's answer,
    the lock's processes and the start of a program are stood in for."""

    def ask_for_a_terminal(self, lock_is_up):
        with unittest.mock.patch.object(sys, "path", [str(LAUNCHER.parent), str(ONEMIND), *sys.path]):
            launcher = runpy.run_path(str(LAUNCHER), run_name="launcher")
        guards = launcher["launch"].__globals__
        live = {"state": "live", "owner": True, "launch_generation": "c" * 32}
        started = []
        with tempfile.TemporaryDirectory(dir="/tmp") as d:      # a socket's name has to be short
            env = {"ONEMIND_SCREEN_READY": os.path.join(d, "ready"), "XDG_RUNTIME_DIR": d, "HOME": d}
            open(env["ONEMIND_SCREEN_READY"], "w").close()
            with open(os.path.join(d, disp.LOCK_NOTE), "w") as f:
                json.dump({"window": [11, 1], "keeper": [12, 1]}, f)
            with (unittest.mock.patch.object(disp, "desktop_seat", return_value=live),
                  unittest.mock.patch.object(disp, "still_runs", return_value=lock_is_up),
                  unittest.mock.patch.dict(guards, launch_seat=disp.launch_seat, pending=lambda env: False,
                                           run_unit=lambda *a, **k: started.append(a[0]) or 0),
                  socketserver.UnixStreamServer(disp.seat_socket(env), disp.SeatStatusRequest) as server):
                server.seat_env = env
                threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
                try:
                    return guards["launch"]("terminal", [], env), started
                except SystemExit as refused:
                    return str(refused), started
                finally:
                    server.shutdown()

    def test_a_terminal_is_refused_while_the_lock_is_up(self):
        self.assertEqual(self.ask_for_a_terminal(lock_is_up=True), ("Sign in on this screen first.", []))

    def test_the_same_terminal_opens_when_the_lock_is_gone(self):
        said, started = self.ask_for_a_terminal(lock_is_up=False)
        self.assertEqual((said, [command[0] for command in started]), (0, ["/usr/bin/foot"]))


class Behind(unittest.TestCase):
    def wait(self, *answers, number=NUMBER):
        """(what the wait said, seconds it took); the last answer is given again and again."""
        clock, left = [0.0], list(answers)

        def ask(method, path, timeout):
            self.assertEqual((method, path), ("GET", f"{si.HANDOFF}/state?opening=1"))
            return left.pop(0) if len(left) > 1 else left[0]

        def pause(seconds):
            clock[0] += seconds
        return si.behind(number, ask, pause, lambda: clock[0]), clock[0]

    def test_it_opens_when_the_page_can_be_seen_and_not_before(self):
        said, took = self.wait(state(), state(), state(), state(shown=True))
        self.assertEqual(said, "open")
        self.assertAlmostEqual(took, 3 * si.READY_LOOK)

    def test_a_page_that_never_gets_ready_opens_at_the_limit_and_not_later(self):
        said, took = self.wait(state())
        self.assertEqual(said, "open")
        self.assertTrue(si.READY_WAIT <= took <= si.READY_WAIT + si.READY_LOOK, took)

    def test_a_lock_in_that_time_keeps_it_shut(self):
        for gone in ((200, {"state": "locked"}, None), state(number="2" * 32), state(number="2" * 32, shown=True)):
            self.assertEqual(self.wait(state(), state(), gone)[0], "again")

    def test_a_gateway_that_goes_away_does_not_open_it(self):
        for gone in ((0, {}, None), (500, {}, None), (404, {}, None)):
            said, took = self.wait(state(), gone)
            self.assertEqual(said, "starting")
            self.assertLessEqual(took, si.READY_WAIT + si.READY_LOOK)
        self.assertEqual(self.wait((0, {}, None), state(shown=True))[0], "open")      # it came back in time

    def test_both_answers_are_words_for_the_person_and_open_nothing(self):
        for word, text in (("again", si.AGAIN), ("starting", si.STARTING)):
            door = si.Door(lambda: 0.0)
            door.people, door.person = [("u", "U")], "u"
            self.assertIsNotNone(door.submit("", "x"))
            self.assertFalse(door.answered((word, None)))
            self.assertEqual((door.text, door.checking), (text, False))              # the form takes a password again


class SignIn(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        env = {"ONEMIND_SCREEN_READY": os.path.join(self.dir.name, "screen-ready"), "XDG_RUNTIME_DIR": self.dir.name}
        patch = unittest.mock.patch.dict(os.environ, env)
        patch.start()
        self.addCleanup(patch.stop)

    def test_the_wait_comes_after_the_password_and_the_keepers_word(self):
        did = []

        def ask(method, path, body=None, timeout=15):
            did.append(method)
            return (200, {"handoff": "c" * 43, "opening": NUMBER, "prior_end": END}, None) if method == "POST" else state(shown=True)
        ours, keeper = socket.socketpair(socket.AF_UNIX, socket.SOCK_DGRAM)
        with ours, keeper:
            keeper.send(b"ok")
            answer = si.desktop_sign_in("synthetic", "u", None, ours, None, lambda: did.append("accepted"), ask=ask)
            sent = json.loads(keeper.recv(2048))
        self.assertEqual(did, ["POST", "accepted", "GET"])
        self.assertEqual(answer, ("open", (END, sent["profile"])))

    def test_a_wrong_password_waits_for_nothing(self):
        did = []

        def ask(method, *_args, **_more):
            did.append(method)
            return 401, {}, None
        self.assertEqual(si.desktop_sign_in("synthetic", "u", None, None, None, lambda: did.append("accepted"), ask=ask),
                         ("wrong", None))
        self.assertEqual(did, ["POST"])

    def test_the_former_desktop_counts_as_closed_by_its_receipt_or_by_the_page_that_took_it(self):
        directory = si.Path(self.dir.name)
        self.assertFalse(si.former_closed(directory, END, PROFILE))
        (directory / "dashboard-profile-tag").write_text("b" * 32)
        self.assertFalse(si.former_closed(directory, END, PROFILE))
        (directory / "dashboard-profile-tag").write_text(PROFILE)
        self.assertTrue(si.former_closed(directory, END, PROFILE))
        (directory / "dashboard-profile-tag").unlink()
        (directory / "desktop-end-complete").write_text(END)
        self.assertTrue(si.former_closed(directory, END, PROFILE))

    def test_every_lock_that_is_asked_for_changes_the_word(self):
        env, before = dict(os.environ), si.lock_asked()
        self.assertEqual(before, "")
        disp.note_asked(env)
        first = si.lock_asked()
        disp.note_asked(env)
        self.assertEqual(len({before, first, si.lock_asked()}), 3)
        self.assertEqual(os.stat(os.path.join(self.dir.name, si.LOCK_ASKED)).st_mode & 0o777, 0o600)
        self.assertEqual(si.LOCK_ASKED, disp.LOCK_ASKED)

    def test_a_lock_that_comes_while_the_screen_opens_waits_and_then_locks(self):
        env = dict(os.environ)
        disp.note_asked(env)
        word, held = si.lock_asked(), si.hold_asked()
        self.assertGreaterEqual(held, 0)
        self.assertIsNone(si.hold_asked())                       # somebody holds it: nothing opens now
        late = threading.Thread(target=disp.note_asked, args=(env,))
        late.start()
        late.join(0.3)
        self.assertTrue(late.is_alive())
        self.assertEqual(si.lock_asked(), word)
        os.close(held)
        late.join(10)
        self.assertFalse(late.is_alive())
        self.assertNotEqual(si.lock_asked(), word)

    def test_without_the_file_there_is_nothing_to_hold(self):
        self.assertEqual(si.hold_asked(), -1)

    def test_the_last_look_comes_right_before_it_opens(self):
        opens = inspect.getsource(si.run).split("def unlock(*_):")[1].split("\n    def arrange(")[0]
        order = ["hold_asked()", "if held is None:", "asked not in (None, lock_asked())", "if shut:", "os.close(held)",
                 "return True", "process_name(OPENING_NAME)", "lock.unlock_and_destroy()"]
        at = [opens.index(word) if word != "return True" else opens.index("return True", opens.index("os.close(held)"))
              for word in order]
        self.assertEqual(at, sorted(at))
        self.assertNotIn(si.OPENING_NAME, disp.LOCK_NAMES)       # so a lock that comes now is not taken for this one
        self.assertLessEqual(len(si.OPENING_NAME), 15)
        submit = inspect.getsource(si.run).split("def submit(self):")[1].split("def accepted(")[0]
        self.assertLess(submit.index('state["asked"] = lock_asked()'), submit.index("off_the_ui(work,"))


class Keeper(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.env = {"XDG_RUNTIME_DIR": self.dir.name, "ONEMIND_SCREEN_READY": os.path.join(self.dir.name, "screen-ready")}
        path = unittest.mock.patch.object(sys, "path", [os.path.join(base.LAYERS, "desktop-pc", "usr", "lib", "onemind"), *sys.path])
        path.start()
        self.addCleanup(path.stop)

    def test_the_page_opens_while_the_sign_in_screen_still_covers_it(self):
        """The keeper hands the page over on the accepted password, not after the lock went away."""
        ours, screen = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET if sys.platform == "linux" else socket.SOCK_DGRAM)
        launched, came = [], threading.Event()

        def launch(env, accepted, before):
            launched.append((accepted, before))
            came.set()
            return "helper"
        got = []
        keeper = threading.Thread(target=lambda: got.append(disp.receive_handoff(ours, self.env, launch)), daemon=True)
        keeper.start()
        packet = {"grant": "c" * 43, "profile": PROFILE, "deadline": 30.0, "switch": None, "prior_end": None}
        screen.send(json.dumps(packet).encode())
        self.assertEqual(screen.recv(16), b"ok")
        self.assertTrue(came.wait(10))
        self.assertTrue(keeper.is_alive())                       # the sign-in screen still runs, so the lock is up
        self.assertEqual(launched, [(("c" * 43, 30.0, PROFILE, None), None)])
        came.clear()
        screen.send(json.dumps(packet).encode())                 # a second password at the same lock
        self.assertEqual(screen.recv(16), b"ok")
        self.assertTrue(came.wait(10))
        self.assertEqual(launched[1][1], "helper")
        came.clear()
        screen.send(json.dumps({**packet, "grant": "short"}).encode())
        self.assertEqual(screen.recv(16), b"refused")
        self.assertEqual(len(launched), 2)
        screen.send(b"")
        if sys.platform == "linux":
            screen.close()
        keeper.join(10)
        self.assertEqual(got, [False])                           # the last one was refused

    def test_an_earlier_helper_gives_way(self):
        earlier = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        new = unittest.mock.MagicMock()
        self.assertIs(disp.launch_handoff(self.env, ("c" * 43, 30.0, PROFILE, None), earlier, lambda *a, **k: new), new)
        self.assertIsNotNone(earlier.poll())

    def test_a_lock_is_written_down_before_anyone_looks_for_a_running_one(self):
        did = []
        with unittest.mock.patch.object(disp, "note_asked", lambda env: did.append("asked")):
            disp.lock(self.env, run=lambda *a, **k: self.fail("it is locked"), running=lambda: did.append("looked") or [41],
                      is_configured=lambda: True, later=lambda env, ours: did.append("later"))
            self.assertEqual(did, ["asked", "looked", "later"])
            did.clear()
            with unittest.mock.patch.object(disp, "lock_keeper", side_effect=lambda *a, **k: did.append("keeper") or 0):
                disp.keep_locked(self.env)
            self.assertEqual(did, ["asked", "keeper"])

    def test_a_file_that_somebody_holds_does_not_stop_the_lock(self):
        """Another program holds the file of the word the whole time. Both ways to a lock still start its window."""
        self.assertGreater(disp.ASKED_WAIT, base.si.UNLOCK_WAIT)      # a sign-in screen that opens is always waited for
        self.assertLessEqual(disp.ASKED_WAIT, 5)
        path = os.path.join(self.dir.name, disp.LOCK_ASKED)
        with open(path, "w") as held:
            held.write("0" * 32)
            held.flush()
            fcntl.flock(held, fcntl.LOCK_EX)
            for way in ("lock", "keep_locked"):
                word, started, said = pathlib.Path(path).read_text(), threading.Event(), []
                seen = []

                def window(env, *_args, **_more):
                    seen.append(disp.ASKED_HELD in env)
                    started.set()
                    return 0

                def keeper(_argv=None, env=None, **_more):
                    code = disp.keep_locked(env, end=lambda env: None, there=lambda env: False)
                    return subprocess.CompletedProcess([], code)

                def go():                                  # `lock` starts the keeper: the limit is for both together
                    if way == "lock":
                        disp.lock(self.env, run=keeper, running=lambda: [], is_configured=lambda: True, later=lambda *_: None)
                    else:
                        keeper(env=dict(self.env))
                with (self.subTest(way), unittest.mock.patch.object(disp, "log", said.append),
                      unittest.mock.patch.object(disp, "lock_keeper", window)):
                    threading.Thread(target=go, daemon=True).start()
                    self.assertTrue(started.wait(disp.ASKED_WAIT + 2), "no lock came up")
                    self.assertNotEqual(pathlib.Path(path).read_text(), word)
                    self.assertEqual(seen, [False])        # what the keeper starts does not get its mark
                    self.assertEqual(len(pathlib.Path(path).read_text()), 32)
                    self.assertEqual(len(said), 1)

    def test_a_late_question_does_not_take_back_a_password_that_came_after_the_lock(self):
        now = disp.boot_seconds()
        for seat, since in (({"opening": {"number": NUMBER, "shown": False, "seconds": 2.0}}, True),
                            ({"opening": {"number": NUMBER, "shown": False, "seconds": 50.0}}, False),
                            ({"opening": {"seconds": True}}, False), ({"state": "locked"}, False), (None, False)):
            self.assertIs(disp.password_since(now - 10, lambda s=seat: s), since, seat)
        posted = []
        for opening, asked in ((lambda began: True, 1), (lambda began: len(posted) > 2, 3)):
            posted.clear()
            got = disp.hub_says(lambda p, b: posted.append(p) or (0, {}), lambda s: None, lambda: [41], opening=opening)
            self.assertEqual((got, len(posted)), ((0, None, [41]), asked))


if __name__ == "__main__":
    unittest.main()
