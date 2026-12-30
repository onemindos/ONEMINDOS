# SPDX-License-Identifier: Apache-2.0
"""A lock request outlives a lock that could not start, and a new start of the watcher.

The real loop (onemind_display.py serve) runs against stand-ins, as in test_lock_request_while_closing.py. No program
starts. "Covered" is the stand-in's word that the lock is up, not proof of a real screen."""
import importlib.util
import os
import tempfile
import unittest
import unittest.mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SOURCE = os.path.join(ROOT, "os", "rootfs", "layers", "onemind", "usr", "lib", "onemind", "onemind_display.py")
spec = importlib.util.spec_from_file_location("onemind_display_lock_retry", SOURCE)
disp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(disp)

WAITING = {"state": "waiting", "pending": False, "enrolled": True}    # setup is finished, nobody has the desktop
LIVE = {"state": "live", "pending": False, "owner": True, "launch_generation": "a" * 32}


class LockRequestRetry(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.work, self.conf = work.name, os.path.join(work.name, "display")
        os.mkdir(self.conf)
        self.env = {"ONEMIND_SCREEN_READY": os.path.join(self.work, "ready"), "ONEMIND_DESKTOP_MODE": "desktop"}
        self.assertFalse(disp.setup_marker(self.env).exists())
        self.seat, self.covered, self.ended = dict(WAITING), False, False
        self.starts, self.failures, self.looks = [], 0, 0
        self.keeper = None    # the lock's keeper, for the test that opens its lock

    def request(self):
        with open(os.path.join(self.conf, disp.LOCK_REQUEST), "w") as request:
            request.write("2026-12-29T12:00:00Z\n")

    def watch(self, after_look=lambda look: None, rounds=5):
        """One run of the loop: what one start of the watcher does."""
        def start(argv, **_):
            self.assertIs(argv, disp.SWAYLOCK)
            self.starts.append(self.looks + 1)
            if self.failures:
                self.failures -= 1
                raise OSError("synthetic: the lock's keeper did not start")
            self.covered = True
            return self.keeper

        def end(_env):
            self.ended = True

        def pause(_seconds):
            self.looks += 1
            after_look(self.looks)

        no_process = unittest.mock.Mock(side_effect=AssertionError("a real program was started"))
        with (unittest.mock.patch.object(disp.subprocess, "Popen", no_process),
              unittest.mock.patch.object(disp, "commands", lambda _conf, **_: ([], [])),
              unittest.mock.patch.object(disp, "publish", lambda _env: None),
              unittest.mock.patch.object(disp, "end_session", end)):
            try:
                disp.serve(conf=self.conf, sleep=pause, spawn=start, run=no_process, rounds=rounds,
                           find=lambda: (self.work, "wayland-0"), screens=lambda _env: None,
                           running=lambda: [41] if self.covered else [], read_seat=lambda: dict(self.seat),
                           watch_seat=lambda seat: disp.finish_setup_cover(
                               self.env, seat, lambda _env: self.fail("the setup marker is absent")))
            finally:
                no_process.assert_not_called()

    def assert_shut(self):
        self.assertTrue(self.covered or self.ended,
                        f"without a live seat the screen is covered or its session ends; {self.looks} looks: "
                        f"lock starts={self.starts}, session ended={self.ended}")

    def test_a_lock_that_could_not_start_is_tried_again(self):
        self.failures = 1
        try:
            self.watch(lambda look: self.request() if look == 1 else None)
        except OSError:
            self.watch()    # session() follows again after an OSError; its socket and thread are left out here
        self.assertEqual(self.starts[:1], [2])
        self.assert_shut()

    def test_a_request_that_was_there_before_the_watcher_started_covers_the_desktop(self):
        """Setup is finished and nobody has the desktop, so the request from before the start still counts."""
        self.request()
        self.watch()
        self.assert_shut()

    def test_an_old_request_does_not_lock_the_person_who_has_the_desktop(self):
        self.request()
        self.seat = dict(LIVE)
        self.watch()
        self.assertEqual((self.starts, self.covered, self.ended), ([], False, False))

    def test_a_request_that_was_met_does_not_lock_again_after_the_sign_in(self):
        """Met: the lock that was started for it was opened (its keeper ended with 0). A live desktop alone does not say
        that (test_lock_request_exact.py)."""
        self.keeper = unittest.mock.Mock(**{"poll.return_value": None})

        def after_look(look):
            if look == 1:
                self.request()
            elif look == 2:
                self.assertTrue(self.covered)    # the control: a normal request does cover the screen
            elif look == 3:
                self.covered, self.seat, self.keeper.poll.return_value = False, dict(LIVE), 0

        self.watch(after_look, rounds=6)
        self.watch()    # nor when the watcher starts again
        self.assertEqual((self.starts, self.covered, self.ended), ([2], False, False))


if __name__ == "__main__":
    unittest.main()
