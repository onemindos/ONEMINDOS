# SPDX-License-Identifier: Apache-2.0
"""swaylock's exit code 2 is no cover. swaylock 1.8.2 ends with 2 when another program holds the lock, and also when
its connection fails before it could lock. Only the lock that this session's compositor confirmed (confirmed_lock) stops
the clock of a request.

Stand-ins and clock of test_lock_request_confirmed.py. No program, compositor or gateway runs."""
import unittest

import test_lock_request_exact as exact

base, disp = exact.base, exact.disp


class ExitTwo(exact.Screen):
    def setUp(self):
        super().setUp()
        self.keeper_is = lambda keeper: setattr(keeper, "status", disp.LOCK_HELD)

    def assert_ends_after(self, seconds):
        self.assertFalse(self.locks)
        self.assertTrue(self.ends, f"without a confirmed lock the session ends: lock starts={self.starts}")
        self.assertAlmostEqual(self.ends[0] - self.asked_at, seconds, delta=0.5)

    # ---- the time of the request
    def test_a_lock_that_always_ends_with_two_has_the_time_of_its_request(self):
        for kind, seconds in (("setup", disp.SEAT_SHUT), ("owner", disp.WINDOW_WAIT)):
            for seat in (base.WAITING, exact.LIVE):
                with self.subTest(kind=kind, seat=seat["state"]):
                    self.setUp()
                    self.seat(**seat)
                    self.watch({1: lambda: self.ask(kind)}, rounds=30)
                    self.assert_ends_after(seconds)

    def test_newer_requests_between_such_ends_do_not_move_the_end(self):
        for kind, seconds in (("setup", disp.SEAT_SHUT), ("owner", disp.WINDOW_WAIT)):
            with self.subTest(kind=kind):
                self.setUp()
                self.watch({at: lambda number=at: self.ask(kind, number) for at in range(1, 90, 4)}, rounds=30)
                self.assert_ends_after(seconds)

    def test_a_lock_of_another_compositor_or_a_name_is_no_holder_here(self):
        for noted in (True, False):
            with self.subTest(noted=noted):
                self.setUp()
                self.confirm(base.ORPHAN, compositor=400) if noted else self.orphan()
                self.watch({1: self.ask}, rounds=30)
                self.assert_ends_after(disp.WINDOW_WAIT)

    def test_a_request_removed_after_such_an_end_still_gets_its_lock(self):
        def removed():
            self.answered()
            self.comes_up()

        self.watch({1: self.ask, 4: removed})                       # the first start, at 3, ended with 2
        self.assertEqual((self.locks, len(self.starts), self.ends), ({base.KEEPER}, 2, []))

    # ---- the controls
    def test_control_another_confirmed_holder_keeps_the_session(self):
        for confirmed_at in (0, 5):                                 # up already; or still coming up while ours ends with 2
            with self.subTest(confirmed_at=confirmed_at):
                self.setUp()
                steps = {confirmed_at: lambda: self.confirm(base.ORPHAN)} if confirmed_at else {}
                if not confirmed_at:
                    self.confirm(base.ORPHAN)
                self.watch({1: self.ask, **steps}, rounds=60)
                self.assertEqual((self.locks, len(self.starts), self.ends),
                                 ({base.ORPHAN}, 1 if confirmed_at else 0, []))

    def test_control_a_closing_lock_is_followed_by_one_that_is_confirmed(self):
        self.orphan()                                               # it still holds the lock, and lets go at 8

        def closed():
            self.gone(base.ORPHAN)
            self.comes_up()

        self.watch({1: self.ask, 8: closed}, rounds=60)
        self.assertEqual((self.locks, self.ends), ({base.KEEPER}, []))

    def test_control_a_late_confirmation_in_time_keeps_the_session_and_its_unlock_is_the_last(self):
        kept = []

        def starts(keeper):
            kept.append(keeper)
            keeper.status = disp.LOCK_HELD if len(kept) < 3 else None

        def opened():
            self.answered()
            self.gone(base.KEEPER)
            kept[-1].status = 0
            self.seat(**exact.LIVE)

        self.keeper_is = starts
        self.watch({1: self.ask, 48: lambda: self.confirm(base.KEEPER), 80: opened}, rounds=60)
        self.assertEqual((len(self.starts), self.ends), (3, []))

    def test_a_new_request_after_a_confirmed_lock_has_its_whole_time(self):
        def lost():
            self.gone(base.ORPHAN)
            self.asked_at = None
            self.ask(number=2)

        self.confirm(base.ORPHAN)
        self.watch({1: self.ask, 40: lost}, rounds=60)
        self.assert_ends_after(disp.WINDOW_WAIT)

    def test_control_the_kiosk_has_no_session_to_end(self):
        self.watch({1: self.ask}, rounds=30, kiosk=True)
        self.assertTrue(self.starts)
        self.assertEqual(self.ends, [])


if __name__ == "__main__":
    unittest.main()
