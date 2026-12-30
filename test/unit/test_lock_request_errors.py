# SPDX-License-Identifier: Apache-2.0
"""System errors, one after another, do not end the watch over an open desktop. The request keeps its first
deadline, also when no look gets as far as the request, and the loop ends when its compositor does.

The real session() and serve() with the stand-ins and clock of test_lock_request_exact.py. Nothing real runs."""
import contextlib
import os
import types
import unittest
import unittest.mock

import test_lock_request_exact as exact

base, disp = exact.base, exact.disp


class Errors(exact.Screen):
    ROUNDS = 40

    def setUp(self):
        super().setUp()
        self.runs, self.looks, self.errors = [], [], 0
        self.broken = lambda step: False                            # does this step of a look fail now?
        self.socket = os.path.join(self.work, "wayland-0")
        open(self.socket, "w").close()

    def fails(self, step):
        if self.broken(step):
            self.errors += 1
            raise OSError("synthetic")

    def session(self, steps, until=170.0):
        """session() until the clock says so: then the compositor goes, and it has to return."""
        steps, begun = {**steps, until - self.now: lambda: os.path.exists(self.socket) and os.unlink(self.socket)}, self.now
        pause = self.harness({at: step for at, step in steps.items()})["sleep"]

        def sleep(seconds):
            self.fails("wait")
            pause(seconds)

        def serve(**options):
            self.runs.append(self.now)
            self.assertLess(len(self.runs), 200, "it spins")
            options.pop("desktop_lid", None), options.pop("idle_default", None)
            mine, find = self.harness({}), options["find"]
            seat = mine["read_seat"]

            def look():
                self.looks.append(self.now)
                self.fails("find")
                return find()

            options.update(mine, sleep=sleep, find=look, read_seat=lambda: (self.fails("seat"), seat())[1],
                           screens=lambda _env: self.fails("screens"))
            disp.serve(rounds=self.ROUNDS, **options)

        lifecycle = types.SimpleNamespace(SeatEnd=lambda *a, **k: types.SimpleNamespace(observe=lambda *a, **k: None),
                                          seat_operation=self.keeper_lock)
        env = {"XDG_RUNTIME_DIR": self.work, "WAYLAND_DISPLAY": "wayland-0", "ONEMIND_DESKTOP_MODE": "desktop",
               "ONEMIND_SCREEN_READY": os.path.join(self.work, "screen-ready"), "LABWC_PID": str(base.LABWC)}
        self.assertEqual(begun, 100.0)
        with (self.patched(), unittest.mock.patch.dict("sys.modules", {"onemind_desktop_lifecycle": lifecycle}),
              unittest.mock.patch.object(disp.time, "sleep", pause),
              unittest.mock.patch.object(disp, "native_lid_events", lambda: None),
              unittest.mock.patch.object(disp, "seat_socket", lambda _env: os.path.join(self.work, "seat")),
              unittest.mock.patch.object(disp.socketserver, "UnixStreamServer", unittest.mock.MagicMock())):
            return disp.session(env, serve=serve)

    keeper_lock = staticmethod(lambda *a: contextlib.nullcontext())

    def assert_ends_after(self, seconds):
        self.assertTrue(self.ends, f"loop starts={self.runs} lock starts={self.starts}")
        self.assertAlmostEqual(self.ends[0] - self.asked_at, seconds, delta=0.5)

    # ---- the request is looked at, whatever fails
    def test_no_step_that_fails_at_every_look_stops_the_clock(self):
        for kind, seconds in (("setup", disp.SEAT_SHUT), ("owner", disp.WINDOW_WAIT)):
            for step in ("find", "seat", "screens", "wait"):
                with self.subTest(kind=kind, step=step):
                    self.setUp()
                    self.broken = lambda at, step=step: at == step and self.now >= 100
                    self.assertEqual(self.session({1: lambda kind=kind: self.ask(kind)}), 0)
                    self.assert_ends_after(seconds)
                    self.assertLess(len(self.runs), 40)             # a pause between the errors

    def test_errors_from_before_the_request_until_after_its_deadline(self):
        self.broken = lambda step: step == "screens"
        self.assertEqual(self.session({10: lambda: self.ask("setup")}), 0)
        self.assert_ends_after(disp.SEAT_SHUT)

    def test_an_old_setup_request_that_only_a_failing_look_saw(self):
        self.ask("setup")                                           # before the watcher started; its look then fails
        self.broken = lambda step: step == "screens"
        self.assertEqual(self.session({}), 0)
        self.assertTrue(self.starts)
        self.assert_ends_after(disp.SEAT_SHUT)

    def test_newer_requests_and_errors_give_no_more_time(self):
        self.broken = lambda step: step == "screens" and int(self.now) % 2 == 0
        self.session({1: lambda: self.ask("setup"), **{at: lambda at=at: self.ask("owner", at) for at in range(4, 40, 2)}})
        self.assert_ends_after(disp.SEAT_SHUT)

    def test_two_errors_then_a_healthy_loop(self):
        left = [1, 1]
        self.broken = lambda step: step == "screens" and self.now > 102 and bool(left) and bool(left.pop())
        self.session({1: self.ask})
        self.assertEqual(self.errors, 2)
        self.assert_ends_after(disp.WINDOW_WAIT)

    def test_an_error_while_the_error_is_handled(self):
        def running():
            self.fails("running")
            return []

        self.broken = lambda step: step in ("screens", "running")
        harness = self.harness
        self.harness = lambda steps: {**harness(steps), "running": running}
        self.assertEqual(self.session({1: lambda: self.ask("setup")}), 0)
        self.assert_ends_after(disp.SEAT_SHUT)

    def test_a_blocked_call_in_the_loop_is_an_error_and_not_another_keeper(self):
        def blocked():
            raise BlockingIOError("synthetic")

        self.read_seat = lambda: blocked() if self.now > 102 else dict(base.WAITING)
        self.assertEqual(self.session({1: lambda: self.ask("setup")}), 0)
        self.assert_ends_after(disp.SEAT_SHUT)

    # ---- it ends with its compositor
    def test_an_error_as_the_compositor_goes_ends_the_loop(self):
        def goes():
            os.unlink(self.socket)
            raise OSError("synthetic")

        self.assertEqual(self.session({1: self.ask, 8: goes}), 0)
        self.assertEqual((len(self.runs), self.ends), (1, []))
        self.assertLess(self.now, 112)

    def test_a_compositor_that_goes_during_the_pause_after_errors_ends_the_loop(self):
        self.broken = lambda step: step == "find" and os.path.exists(self.socket)
        self.assertEqual(self.session({8: lambda: os.unlink(self.socket)}), 0)
        self.assertLess(self.now, 115)
        self.assertEqual((self.starts, self.ends), ([], []))

    # ---- the controls
    def test_control_a_confirmed_lock_is_kept_through_the_errors(self):
        self.confirm(base.ORPHAN)
        self.broken = lambda step: step == "screens"
        self.session({1: lambda: self.ask("setup")})
        self.assertEqual((self.starts, self.ends), ([], []))

    def test_control_the_lock_comes_up_during_the_errors(self):
        self.comes_up()
        self.broken = lambda step: step == "screens"
        self.session({1: self.ask})
        self.assertEqual((self.locks, len(self.starts), self.ends), ({base.KEEPER}, 1, []))

    def test_control_the_locks_own_password_ends_it_during_the_errors(self):
        self.confirm(base.ORPHAN)

        def signs_in():
            self.answered()
            self.gone(base.ORPHAN)
            self.seat(**exact.LIVE)

        self.broken = lambda step: step == "screens"
        self.session({1: self.ask, 10: signs_in})
        self.assertEqual((self.starts, self.ends), ([], []))

    def test_control_errors_without_a_request_lock_nothing(self):
        self.seat(**exact.LIVE)
        self.broken = lambda step: step == "screens"
        self.assertEqual(self.session({}), 0)
        self.assertEqual((self.starts, self.ends), ([], []))
        self.assertLess(len(self.runs), 40)

    def test_control_another_keeper_already_there_is_still_1(self):
        def held(*_):
            raise BlockingIOError("synthetic")

        self.keeper_lock = held
        self.assertEqual((self.session({}), self.runs), (1, []))


if __name__ == "__main__":
    unittest.main()
