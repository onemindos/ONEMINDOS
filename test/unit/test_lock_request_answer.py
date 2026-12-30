# SPDX-License-Identifier: Apache-2.0
"""What answers a lock request, and what does not (onemind_display.py RequestCover, in the real serve loop).

Stand-ins as in test_lock_request_retry.py: no program, compositor or gateway. The gateway's half, which removes an
answered request, is core/tests/test_lock_request_answer.py."""
import importlib.util
import os
import tempfile
import unittest
import unittest.mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SOURCE = os.path.join(ROOT, "os", "rootfs", "layers", "onemind", "usr", "lib", "onemind", "onemind_display.py")
spec = importlib.util.spec_from_file_location("onemind_display_lock_answer", SOURCE)
disp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(disp)

WAITING = {"state": "waiting", "pending": False, "enrolled": True}
LIVE = {"state": "live", "pending": False, "owner": True, "launch_generation": "a" * 32}


class Keeper:
    """The lock-keeper process: status None while it runs, then its exit code."""
    def __init__(self, status=None):
        self.status = status

    def poll(self):
        return self.status


class LockRequestAnswer(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.work, self.stamp = work.name, 1_000_000_000
        self.seat, self.up, self.ended, self.starts, self.look = dict(WAITING), False, [], [], 0
        self.next_keeper = Keeper

    @property
    def path(self):
        return os.path.join(self.work, disp.LOCK_REQUEST)

    def request(self):
        self.stamp += 1_000_000_000
        with open(self.path, "w") as request:
            request.write("2026-12-29T12:00:00Z\n")
        os.utime(self.path, ns=(self.stamp, self.stamp))

    def watch(self, steps=None, rounds=6, kiosk=False):
        """steps: {look: what happens after it}, counted from this start of the loop."""
        self.look = 0

        def start(argv, **_):
            self.assertIs(argv, disp.SWAYLOCK)
            self.starts.append(self.look + 1)
            self.keeper = self.next_keeper()
            return self.keeper

        def pause(_seconds):
            self.look += 1
            (steps or {}).get(self.look, lambda: None)()

        seat = {} if kiosk else {"read_seat": lambda: self.seat and dict(self.seat), "watch_seat": lambda _seat: None}
        no_process = unittest.mock.Mock(side_effect=AssertionError("a real program was started"))
        with (unittest.mock.patch.object(disp.subprocess, "Popen", no_process),
              unittest.mock.patch.object(disp, "commands", lambda _conf, **_: ([], [])),
              unittest.mock.patch.object(disp, "publish", lambda _env: None),
              unittest.mock.patch.object(disp, "log", lambda _text: None),
              unittest.mock.patch.object(disp, "end_session", lambda _env: self.ended.append(self.look + 1))):
            disp.serve(conf=self.work, sleep=pause, spawn=start, run=no_process, rounds=rounds,
                       find=lambda: (self.work, "wayland-0"), screens=lambda _env: None,
                       running=lambda: [41] if self.up else [], **seat)

    def opened(self):
        """The password: the gateway removes the request, then the window goes and the keeper ends."""
        os.unlink(self.path)
        self.keeper.status = 0

    def test_a_plain_password_unlock_is_not_locked_again_not_even_after_a_restart(self):
        # No hand-off, so the gateway goes on saying "waiting": only the removed request tells that it was answered.
        self.watch({1: self.request, 3: self.opened})
        self.watch()
        self.assertEqual((self.starts, self.ended), ([2], []))

    def test_a_keeper_that_is_still_starting_gets_no_second_one(self):
        self.request()
        self.watch(rounds=8)
        self.assertEqual(self.starts, [1])

    def test_a_request_during_the_closing_of_its_own_lock_is_a_new_one(self):
        def opened_and_asked_again():
            os.unlink(self.path)
            self.request()                  # the keeper still runs: its window is closing

        def closed():
            self.up, self.keeper.status = False, 0

        self.watch({1: self.request, 2: lambda: setattr(self, "up", True), 3: opened_and_asked_again, 4: closed})
        self.assertEqual(self.starts, [2, 5])

    def test_a_newer_request_while_the_screen_is_locked_is_met_by_the_same_password(self):
        def covered_and_asked_again():
            self.up = True
            self.request()

        def opened():
            self.opened()
            self.up = False

        self.watch({1: self.request, 2: covered_and_asked_again, 4: opened}, rounds=8)
        self.assertEqual(self.starts, [2])

    def test_a_request_that_cannot_be_removed_does_not_lock_an_opened_screen_again(self):
        self.watch({1: self.request, 3: lambda: setattr(self.keeper, "status", 0)}, rounds=8)
        self.assertEqual(self.starts, [2])

    def test_a_lock_held_by_another_program_is_no_answer(self):
        self.next_keeper = lambda: Keeper(disp.LOCK_HELD)
        self.watch({1: self.request, 2: lambda: setattr(self, "up", True), 4: lambda: setattr(self, "up", False)})
        self.assertEqual((self.starts, self.ended), ([2, 5, 6], []))

    def test_three_failures_in_a_row_end_the_session(self):
        def fail():
            raise OSError("synthetic")

        for failing in (fail, lambda: Keeper(1)):
            self.starts, self.ended, self.next_keeper = [], [], failing
            self.request()
            self.watch(rounds=4)
            self.assertEqual((self.starts[:3], self.ended[0] in (3, 4), len(self.ended)), ([1, 2, 3], True, 1))

    def test_an_old_request_waits_for_the_gateways_word_that_somebody_can_open_the_lock(self):
        self.request()
        for seat in (None, {"state": "waiting", "pending": False}):    # no answer yet; nobody finished setup
            self.seat = seat
            self.watch()
            self.assertEqual(self.starts, [])
        self.seat = None
        self.watch({2: lambda: setattr(self, "seat", dict(WAITING))})
        self.assertEqual(self.starts, [3])

    def test_a_new_request_locks_without_an_answer_from_the_gateway(self):
        self.seat = None
        self.watch({1: self.request})
        self.assertEqual(self.starts, [2])

    def test_the_kiosk_follows_new_requests_only(self):
        self.request()
        self.watch(kiosk=True)
        self.assertEqual(self.starts, [])
        self.up = True
        self.watch({1: self.request, 2: lambda: setattr(self, "up", False)}, kiosk=True)
        self.assertEqual(self.starts, [3])

    def test_a_live_desktop_is_left_alone(self):
        """By a request from before the loop, which was answered then. A new one is not answered by a live desktop:
        another password can make it live (the pair of this test, below)."""
        self.request()
        self.seat = dict(LIVE)
        self.watch()
        self.assertEqual(self.starts, [])

    def test_a_new_request_locks_a_live_desktop(self):
        self.seat = dict(LIVE)
        self.watch({1: self.request})
        self.assertEqual(self.starts, [2])


if __name__ == "__main__":
    unittest.main()
