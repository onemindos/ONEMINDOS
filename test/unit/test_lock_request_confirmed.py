# SPDX-License-Identifier: Apache-2.0
"""A lock request is met by a lock that the compositor confirmed for this session, or the session ends.

The real loop (onemind_display.py serve, and session around it) runs against a stand-in clock, process table and gateway.
No program starts and no time passes. "Shut" is the stand-in's word, not proof of a real screen."""
import contextlib
import importlib.util
import json
import os
import tempfile
import types
import unittest
import unittest.mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SOURCE = os.path.join(ROOT, "os", "rootfs", "layers", "onemind", "usr", "lib", "onemind", "onemind_display.py")
spec = importlib.util.spec_from_file_location("onemind_display_lock_confirmed", SOURCE)
disp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(disp)

WAITING = {"state": "waiting", "pending": False, "enrolled": True}
NOBODY = {"state": "waiting", "pending": False}                     # nobody finished setup
LABWC, KEEPER, ORPHAN = 500, 700, 900
WALL = 1_000_000_000


class Keeper:
    def __init__(self, status=None):
        self.status = status

    def poll(self):
        return self.status


class LockRequestConfirmed(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.work, self.now = work.name, 100.0
        self.table = {LABWC: ("labwc", 5, os.getuid())}             # the process table: name, start time, owner
        self.locks = set()                                          # the windows that the compositor shut the screen for
        self.asked_at, self.starts, self.ends, self.opened_at = None, [], [], None
        self.read_seat = lambda: dict(WAITING)
        self.keeper_is = lambda keeper: None                        # what a new keeper does: nothing, it hangs

    # ---- what happens on the box
    def request(self):
        path = os.path.join(self.work, disp.LOCK_REQUEST)
        with open(path + ".new", "w") as request:
            request.write("2026-12-29T12:00:00Z\n")
        stamp = int((WALL + self.now) * 1e9)
        os.utime(path + ".new", ns=(stamp, stamp))
        os.replace(path + ".new", path)
        self.asked_at = self.asked_at or self.now

    def answered(self):
        os.unlink(os.path.join(self.work, disp.LOCK_REQUEST))       # the gateway accepted a password

    def confirm(self, pid, compositor=LABWC):
        """The compositor says to the keeper that `pid` locks the screen, and the keeper writes it down."""
        self.table[pid] = ("onemind-sign-in", 60, os.getuid())
        self.table[os.getpid()] = ("python3", 50, os.getuid())
        env = {"XDG_RUNTIME_DIR": self.work, "WAYLAND_DISPLAY": "wayland-0", "LABWC_PID": str(compositor)}
        with unittest.mock.patch.object(disp, "process", self.process):
            disp.note_lock(pid, env)
        if compositor == LABWC:
            self.locks.add(pid)

    def gone(self, pid):
        self.table.pop(pid, None)
        self.locks.discard(pid)

    def orphan(self, name="swaylock"):
        self.table[ORPHAN] = (name, 30, os.getuid())                # no lock: a process with that name, for ever

    def process(self, pid, proc="/proc"):
        return self.table.get(int(pid))

    # ---- the loop
    def harness(self, steps, kiosk=False):
        """serve()'s stand-ins. steps: {seconds after the start: what happens then}."""
        begun, steps = self.now, dict(steps)

        def start(argv, **_):
            self.assertIs(argv, disp.SWAYLOCK)
            self.starts.append(self.now)
            keeper = Keeper()
            self.keeper_is(keeper)
            return keeper

        def pause(seconds):
            self.assertGreater(seconds, 0)
            until = self.now + seconds
            for at in sorted(at for at in steps if begun + at <= until):
                self.now = max(self.now, begun + at)
                steps.pop(at)()
            self.now = until

        seat = {} if kiosk else {"read_seat": lambda: self.read_seat()}
        return dict(conf=self.work, sleep=pause, spawn=start, run=self.fail, find=lambda: (self.work, "wayland-0"),
                    screens=lambda _env: None, **seat,
                    running=lambda: [pid for pid, entry in self.table.items() if entry[0] in disp.LOCK_NAMES])

    @contextlib.contextmanager
    def patched(self):
        clock = types.SimpleNamespace(monotonic=lambda: self.now, time=lambda: WALL + self.now, sleep=self.fail)
        with (unittest.mock.patch.object(disp, "time", clock), unittest.mock.patch.object(disp, "process", self.process),
              unittest.mock.patch.object(disp.subprocess, "Popen", side_effect=AssertionError("a real program was started")),
              unittest.mock.patch.object(disp, "commands", lambda _conf, **_: ([], [])),
              unittest.mock.patch.object(disp, "publish", lambda _env: None),
              unittest.mock.patch.object(disp, "log", lambda _text: None),
              unittest.mock.patch.object(disp, "end_session", lambda _env: self.ends.append(self.now)),
              unittest.mock.patch.dict(os.environ, {"LABWC_PID": str(LABWC)})):
            yield

    def watch(self, steps, rounds=12, kiosk=False):
        watched = {} if kiosk else {"watch_seat": lambda _seat: None}
        with self.patched():
            disp.serve(rounds=rounds, **watched, **self.harness(steps, kiosk))

    def comes_up(self, after=0):
        """New keepers get their lock confirmed."""
        self.keeper_is = lambda keeper: self.confirm(KEEPER)

    def assert_shut_in_time(self):
        self.assertTrue(self.locks or self.ends, f"the screen has a confirmed lock or its session ends: lock starts={self.starts}")
        if not self.locks:
            self.assertLessEqual(self.ends[0] - self.asked_at, disp.SEAT_SHUT + 0.5)
            self.assertGreaterEqual(self.ends[0] - self.asked_at, disp.SEAT_SHUT - 0.01)

    # ---- shut in time
    def test_a_process_with_the_locks_name_does_not_keep_the_lock_away(self):
        for name in disp.LOCK_NAMES:
            with self.subTest(name=name):
                self.setUp()
                self.orphan(name)
                self.comes_up()
                self.watch({1: self.request})
                self.assertEqual((self.locks, len(self.starts), self.ends), ({KEEPER}, 1, []))

    def test_a_keeper_that_never_gets_its_lock_ends_the_session_in_time(self):
        for orphan in (False, True):
            with self.subTest(orphan=orphan):
                self.setUp()
                if orphan:
                    self.orphan()
                self.watch({1: self.request})
                self.assert_shut_in_time()
                self.assertEqual(len(self.starts), 1)              # and it got no second one beside it

    def test_a_keeper_that_died_before_its_window_was_ready_leaves_an_orphan(self):
        def dies(keeper):
            self.orphan("onemind-sign-in")
            keeper.status = -9

        self.keeper_is = dies
        self.watch({1: self.request})
        self.assertTrue(self.ends, f"lock starts={self.starts}")
        self.assertLessEqual(self.ends[0] - self.asked_at, disp.SEAT_SHUT + 0.5)

    def test_the_note_of_another_compositor_or_of_an_ended_window_is_no_lock_here(self):
        for ended in (False, True):
            with self.subTest(ended=ended):
                self.setUp()
                self.confirm(ORPHAN, compositor=400)
                if ended:
                    self.gone(ORPHAN)
                self.comes_up()
                self.watch({1: self.request})
                self.assertEqual((self.locks, len(self.starts)), ({KEEPER}, 1))

    def test_the_clock_goes_on_when_the_gateway_stops_answering(self):
        self.request()                                              # setup finished before the loop started
        self.watch({1: lambda: setattr(self, "read_seat", lambda: None)})
        self.assert_shut_in_time()

    def test_newer_requests_do_not_give_an_open_desktop_more_time(self):
        # From the first request that a look saw (at 3).
        self.watch({1: self.request, **{at: self.request for at in range(4, 30, 2)}})
        self.assert_shut_in_time()

    def test_the_loop_that_starts_again_after_an_error_keeps_the_request_and_its_clock(self):
        runs = []

        def fail():
            self.read_seat = lambda: None                           # the gateway is gone too
            raise OSError("synthetic")

        def serve(**options):
            runs.append(self.now)
            options.pop("desktop_lid", None), options.pop("idle_default", None)
            options.update(self.harness({1: self.request, 5: fail} if len(runs) == 1 else {}), until_gone=False)
            disp.serve(rounds=12, **options)

        lifecycle = types.SimpleNamespace(SeatEnd=lambda *a, **k: types.SimpleNamespace(observe=lambda *a, **k: None),
                                          seat_operation=lambda *a: contextlib.nullcontext())
        open(os.path.join(self.work, "wayland-0"), "w").close()
        env = {"XDG_RUNTIME_DIR": self.work, "WAYLAND_DISPLAY": "wayland-0", "ONEMIND_DESKTOP_MODE": "desktop",
               "ONEMIND_SCREEN_READY": os.path.join(self.work, "screen-ready"), "LABWC_PID": str(LABWC)}
        with (self.patched(), unittest.mock.patch.dict("sys.modules", {"onemind_desktop_lifecycle": lifecycle}),
              unittest.mock.patch.object(disp, "native_lid_events", lambda: None),
              unittest.mock.patch.object(disp, "seat_socket", lambda _env: os.path.join(self.work, "seat")),
              unittest.mock.patch.object(disp.socketserver, "UnixStreamServer", unittest.mock.MagicMock())):
            disp.session(env, serve=serve)
        self.assertEqual(len(runs), 2)
        self.assert_shut_in_time()

    def test_a_password_typed_elsewhere_does_not_answer_a_request_that_no_lock_met(self):
        self.orphan()
        self.comes_up()
        self.watch({1: self.request, 4: self.answered})             # the first look that sees the request is at 3
        self.assertEqual((self.locks, len(self.starts)), ({KEEPER}, 1))

    def test_an_unlock_while_the_seat_is_read_starts_no_second_lock(self):
        self.confirm(ORPHAN)
        reads = []

        def seat():
            reads.append(self.now)
            if len(reads) == 3:                                     # its answer is from before the password
                self.answered()
                self.gone(ORPHAN)
            return dict(WAITING)

        self.read_seat = seat
        self.watch({1: self.request})
        self.assertEqual((self.starts, self.ends), ([], []))

    # ---- the controls
    def test_a_confirmed_lock_of_this_session_meets_the_request(self):
        self.confirm(ORPHAN)
        self.watch({1: self.request}, rounds=30)
        self.assertEqual((self.starts, self.ends), ([], []))
        self.watch({1: self.answered, 2: lambda: self.gone(ORPHAN)})
        self.assertEqual((self.starts, self.ends), ([], []))

    def test_a_window_that_is_closing_is_followed_by_one_new_lock(self):
        for confirmed in (True, False):
            with self.subTest(confirmed=confirmed):
                self.setUp()
                self.confirm(ORPHAN) if confirmed else self.orphan()
                self.comes_up()
                self.watch({1: self.request, 4: lambda: self.gone(ORPHAN)})
                self.assertEqual((self.locks, self.starts, self.ends), ({KEEPER}, [106.0], []))

    def test_a_late_lock_of_a_replaced_request_covers_and_its_password_is_the_only_one(self):
        kept = []
        self.keeper_is = kept.append

        def opened():
            self.answered()
            self.gone(KEEPER)
            for keeper in kept:
                keeper.status = 0

        self.watch({1: self.request, 7: self.request, 8: lambda: self.confirm(KEEPER), 20: opened}, rounds=20)
        self.assertEqual(self.ends, [])
        self.assertLessEqual(len(self.starts), 2)
        self.assertLess(self.starts[-1], 110)

    def test_nobody_is_shut_out_before_setup_is_finished(self):
        self.request()
        self.read_seat = lambda: dict(NOBODY)
        self.orphan()
        self.watch({}, rounds=30)
        self.assertEqual((self.starts, self.ends), ([], []))

    def test_the_kiosk_gets_its_lock_and_its_session_never_ends(self):
        self.orphan()
        self.watch({1: self.request}, rounds=30, kiosk=True)
        self.assertEqual((len(self.starts), self.ends), (1, []))


if __name__ == "__main__":
    unittest.main()
