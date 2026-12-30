# SPDX-License-Identifier: Apache-2.0
"""What the screen's side does with one exact lock request: a live desktop, a lock that is closing, the time an
owner's lock may take, and the request id that the two native sign-ins send.

Stand-ins and clock of test_lock_request_confirmed.py. No program, compositor or gateway runs."""
import importlib.util
import io
import json
import os
import tempfile
import unittest
import unittest.mock

import test_lock_request_confirmed as base

disp = base.disp
SIGN_IN = os.path.join(base.ROOT, "os", "rootfs", "layers", "desktop-pc", "usr", "lib", "onemind", "onemind_sign_in.py")
spec = importlib.util.spec_from_file_location("onemind_sign_in_exact", SIGN_IN)
si = importlib.util.module_from_spec(spec)
spec.loader.exec_module(si)

LIVE = {"state": "live", "pending": False, "owner": True, "launch_generation": "a" * 32}
FALLBACK = disp.SIGN_IN_WAIT     # the sign-in screen's turn; swaylock comes after it


class Screen(unittest.TestCase):
    Stand = base.LockRequestConfirmed    # its stand-ins, not its tests
    setUp, answered, confirm, gone, orphan = Stand.setUp, Stand.answered, Stand.confirm, Stand.gone, Stand.orphan
    process, harness, patched, watch, comes_up = Stand.process, Stand.harness, Stand.patched, Stand.watch, Stand.comes_up

    def ask(self, kind="owner", number=1):
        """The gateway's file: when, then what kind of request and which one."""
        path = os.path.join(self.work, disp.LOCK_REQUEST)
        with open(path + ".new", "w") as request:
            request.write(f"2026-12-29T12:00:00Z\n{kind} {number:032x}\n")
        stamp = int((base.WALL + self.now) * 1e9)
        os.utime(path + ".new", ns=(stamp, stamp))
        os.replace(path + ".new", path)
        self.asked_at = self.asked_at or self.now

    def seat(self, **state):
        self.read_seat = lambda: dict(state)


class LiveDesktop(Screen):
    def test_a_new_request_on_a_live_desktop_is_locked(self):
        self.seat(**LIVE)
        self.comes_up()
        self.watch({1: self.ask})
        self.assertEqual((self.locks, len(self.starts), self.ends), ({base.KEEPER}, 1, []))

    def test_a_desktop_that_turns_live_before_any_lock_met_the_request_is_locked(self):
        self.orphan()                                               # a name only: the first look waits for it
        self.comes_up()
        self.watch({1: self.ask, 4: lambda: self.seat(**LIVE)})
        self.assertEqual((self.locks, len(self.starts)), ({base.KEEPER}, 1))

    def test_a_request_seen_only_behind_a_closing_lock_is_locked_when_the_desktop_turns_live(self):
        self.confirm(base.ORPHAN)
        self.comes_up()
        self.watch({1: self.ask, 4: lambda: (self.seat(**LIVE), self.gone(base.ORPHAN))})
        self.assertEqual((self.locks, len(self.starts)), ({base.KEEPER}, 1))

    def test_an_old_request_that_this_loop_found_open_is_not_answered_by_a_live_desktop(self):
        self.ask()
        self.orphan()
        self.comes_up()
        self.watch({1: lambda: self.seat(**LIVE)})                  # the first look, at 0, saw it with nobody signed in
        self.assertEqual((self.locks, len(self.starts)), ({base.KEEPER}, 1))

    def test_control_an_old_request_of_a_live_desktop_is_left_alone(self):
        self.ask()
        self.seat(**LIVE)
        self.watch({}, rounds=30)
        self.assertEqual((self.starts, self.ends), ([], []))

    def test_control_a_native_sign_in_ends_it(self):
        self.confirm(base.ORPHAN)

        def signs_in():
            self.answered()
            self.gone(base.ORPHAN)
            self.seat(**LIVE)

        self.watch({1: self.ask, 7: signs_in}, rounds=30)
        self.assertEqual((self.starts, self.ends), ([], []))

    def test_control_the_opened_lock_of_a_request_that_could_not_be_removed_ends_it(self):
        def starts(keeper):
            self.keeper = keeper
            self.confirm(base.KEEPER)

        def signs_in():
            self.keeper.status = 0
            self.gone(base.KEEPER)
            self.seat(**LIVE)

        self.keeper_is = starts
        self.watch({1: self.ask, 7: signs_in}, rounds=30)
        self.assertEqual((len(self.starts), self.ends), (1, []))


class TwoClocks(Screen):
    """Setup: the desktop is gone SEAT_SHUT seconds after the request. An owner's lock of a working desktop: the keeper's
    whole time (WINDOW_WAIT), so that swaylock gets its turn after the sign-in screen's SIGN_IN_WAIT."""
    SEATS = (base.WAITING, LIVE, {**LIVE, "state": "locked"}, None)

    def test_the_fallback_after_the_sign_in_screens_turn_keeps_the_session(self):
        for seat in self.SEATS:
            with self.subTest(seat=seat):
                self.setUp()
                self.read_seat = lambda seat=seat: seat and dict(seat)
                self.watch({1: self.ask, FALLBACK + 8: lambda: self.confirm(base.KEEPER)}, rounds=40)
                self.assertEqual((self.locks, len(self.starts), self.ends), ({base.KEEPER}, 1, []))

    def test_a_lock_that_never_comes_still_ends_the_session(self):
        for seat in self.SEATS:
            with self.subTest(seat=seat):
                self.setUp()
                self.read_seat = lambda seat=seat: seat and dict(seat)
                self.watch({1: self.ask}, rounds=40)
                self.assertTrue(self.ends, f"lock starts={self.starts}")
                self.assertGreater(self.ends[0] - self.asked_at, FALLBACK)
                self.assertLessEqual(self.ends[0] - self.asked_at, disp.WINDOW_WAIT + 0.5)

    def test_setup_keeps_its_nine_seconds_also_when_an_owner_locks_after_it(self):
        for later in ({}, {5: lambda: self.ask(number=2)}):
            with self.subTest(later=bool(later)):
                self.setUp()
                self.watch({1: lambda: self.ask("setup"), **later}, rounds=40)
                self.assertAlmostEqual(self.ends[0] - self.asked_at, disp.SEAT_SHUT, delta=0.5)

    def test_a_setup_request_after_an_owners_lock_has_nine_seconds_of_its_own_at_most(self):
        self.watch({1: self.ask, 10: lambda: self.ask("setup", 2)}, rounds=40)
        self.assertLessEqual(self.ends[0] - 110, disp.SEAT_SHUT + 0.5)

    def test_a_lock_that_cannot_start_ends_the_session_long_before(self):
        def fails(keeper):
            raise OSError("synthetic")

        self.seat(**LIVE)
        self.keeper_is = fails
        self.watch({1: self.ask}, rounds=1 + disp.RELOCKS)
        self.assertEqual((len(self.starts), len(self.ends)), (disp.RELOCKS, 1))
        self.assertLessEqual(self.ends[0] - self.asked_at, disp.RELOCKS * disp.POLL)


class NativeSignIns(unittest.TestCase):
    """Both send the id of the request that is there when they send the password."""
    WINDOW, LABWC, HELPER, ASK = 41, 40, 43, "b" * 32

    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.proc, self.run, self.conf = (os.path.join(work.name, name) for name in ("proc", "run", "conf"))
        for folder in (self.proc, self.run, self.conf):
            os.mkdir(folder)
        self.request = os.path.join(self.conf, disp.LOCK_REQUEST)
        self.write(f"2026-12-29T12:00:00Z\nowner {self.ASK}\n")
        # labwc, swaylock's window, its password process, and the helper that this process stands for.
        for pid, name, parent, started in ((self.LABWC, "labwc", 1, 600), (self.WINDOW, "swaylock", 1, 700),
                                           (42, "swaylock", self.WINDOW, 701), (self.HELPER, "python3", 42, 702)):
            self.alive(pid, name, parent, started)
        self.note([self.WINDOW, 700], ["wayland-0", str(self.LABWC), 600])

    def write(self, text):
        with open(self.request, "w") as f:
            f.write(text)

    def alive(self, pid, name, parent, started):
        os.makedirs(os.path.join(self.proc, str(pid)), exist_ok=True)
        with open(os.path.join(self.proc, str(pid), "stat"), "w") as f:
            f.write(f"{pid} ({name}) S {parent} " + "0 " * 17 + f"{started} 0 0\n")

    def note(self, window, compositor=None):
        with open(os.path.join(self.run, disp.LOCK_NOTE), "w") as f:
            json.dump({"window": window, "keeper": [1, 1], **({"compositor": compositor} if compositor else {})}, f)

    def helper_sends(self, pid=HELPER):
        sent = []
        code = disp.unlock(io.BytesIO(b"synthetic password\0"), post=lambda _path, body: sent.append(body) or (200, {}),
                           receipt=lambda: None,
                           request=lambda: disp.native_request((self.run,), self.conf, self.proc, pid))
        self.assertEqual(code, 0)                                   # the password is sent either way
        return sent[0].get("lock_request")

    def test_swaylocks_helper_sends_it(self):
        self.assertEqual(self.helper_sends(), self.ASK)
        self.note([self.WINDOW, 700])                               # the kiosk's note names no labwc
        self.assertEqual(self.helper_sends(), self.ASK)

    def test_the_helper_sends_none_when_swaylocks_window_did_not_start_it(self):
        self.alive(50, "foot", 1, 800)
        self.alive(51, "python3", 50, 801)
        self.assertIsNone(self.helper_sends(51))                    # the same program, started from a terminal

    def test_the_helper_sends_none_for_an_old_note_or_an_ended_compositor(self):
        for window, compositor in (([self.WINDOW, 699], ["wayland-0", str(self.LABWC), 600]),
                                   ([self.WINDOW, 700], ["wayland-0", str(self.LABWC), 599]),
                                   ([self.WINDOW, 700], ["wayland-0", "39", None]), ([self.WINDOW, 700], ["half"])):
            with self.subTest(window=window, compositor=compositor):
                self.note(window, compositor)
                self.assertIsNone(self.helper_sends())
        os.unlink(os.path.join(self.run, disp.LOCK_NOTE))
        self.assertIsNone(self.helper_sends())

    def test_the_sign_in_screen_sends_it_both_ways(self):
        sent = []

        def ask(_method, path, body=None, timeout=15):
            sent.append((path, body))
            return 401, {}, None

        with (unittest.mock.patch.object(si, "LOCK_REQUEST", self.request, create=True),
              unittest.mock.patch.dict(os.environ, {"ONEMIND_SCREEN_READY": os.path.join(self.run, "screen-ready")})):
            si.sign_in("synthetic", "u1", ask=ask)
            si.desktop_sign_in("synthetic", "u1", None, None, None, ask=ask)
            self.assertEqual([(path, body.get("lock_request")) for path, body in sent],
                             [(si.UNLOCK, self.ASK), (f"{si.HANDOFF}/unlock", self.ASK)])

    def test_nothing_is_sent_for_a_request_without_an_id(self):
        for text in ("", "2026-12-29T12:00:00Z\n", f"2026-12-29T12:00:00Z\nowner {self.ASK[:-1]}\n",
                     f"2026-12-29T12:00:00Z\nother {self.ASK}\n", f"2026-12-29T12:00:00Z\nowner {self.ASK}\nmore\n"):
            with self.subTest(text=text):
                self.write(text)
                sent = []
                with unittest.mock.patch.object(si, "LOCK_REQUEST", self.request, create=True):
                    si.sign_in("synthetic", "u1", ask=lambda _m, _p, body: sent.append(body) or (401, {}, None))
                self.assertEqual(sent, [{"password": "synthetic", "person_id": "u1"}])
                self.assertIsNone(self.helper_sends())
        self.assertEqual(si.LOCK_REQUEST, f"{disp.CONF}/{disp.LOCK_REQUEST}")


if __name__ == "__main__":
    unittest.main()
