# SPDX-License-Identifier: Apache-2.0
"""A lock request that arrives while the previous lock is still closing.

The real loop (onemind_display.py serve) runs against stand-ins for the compositor, the lock and the gateway's answer.
No program starts. "Covered" is the stand-in's word that the lock is up, not proof of a real screen."""
import importlib.util
import os
import tempfile
import unittest
import unittest.mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SOURCE = os.path.join(ROOT, "os", "rootfs", "layers", "onemind", "usr", "lib", "onemind", "onemind_display.py")
spec = importlib.util.spec_from_file_location("onemind_display_closing_lock", SOURCE)
disp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(disp)

# Setup is finished and nobody has signed in at the lock since: no seat, so nothing may stay open on the desktop.
WAITING = {"state": "waiting", "pending": False, "enrolled": True}


class LockRequestWhileClosing(unittest.TestCase):
    def follow(self, old_lock_closing):
        """Six looks of the loop. The request comes after the first; the second is the one that sees it. With
        old_lock_closing the previous lock is still there on that look and gone from the next one on."""
        screen = {"lock": "closing" if old_lock_closing else None, "ended": False}
        history, asked = [], []

        with tempfile.TemporaryDirectory() as work:
            env = {"ONEMIND_SCREEN_READY": os.path.join(work, "ready"), "ONEMIND_DESKTOP_MODE": "desktop"}
            conf = os.path.join(work, "display")
            os.mkdir(conf)
            self.assertFalse(disp.setup_marker(env).exists())

            def start(argv, **_):
                self.assertIs(argv, disp.SWAYLOCK)
                asked.append(len(history) + 1)
                screen["lock"] = "covered"

            def end(_env):
                screen["ended"] = True

            def cover(_env):
                self.fail("the setup cover needs the marker, which is absent")

            def after_look(_seconds):
                history.append(screen["lock"])
                if len(history) == 1:
                    with open(os.path.join(conf, disp.LOCK_REQUEST), "w") as request:
                        request.write("2026-12-29T12:00:00Z\n")
                elif screen["lock"] == "closing":
                    screen["lock"] = None

            no_process = unittest.mock.Mock(side_effect=AssertionError("a real program was started"))
            with (unittest.mock.patch.object(disp.subprocess, "Popen", no_process),
                  unittest.mock.patch.object(disp, "commands", lambda _conf, **_: ([], [])),
                  unittest.mock.patch.object(disp, "publish", lambda _env: None),
                  unittest.mock.patch.object(disp, "end_session", end)):
                disp.serve(conf=conf, sleep=after_look, spawn=start, run=no_process, rounds=6,
                           find=lambda: (work, "wayland-0"), screens=lambda _env: None,
                           running=lambda: [41] if screen["lock"] else [], read_seat=lambda: dict(WAITING),
                           watch_seat=lambda seat: disp.finish_setup_cover(env, seat, cover))
            no_process.assert_not_called()
        return screen, history, asked

    def test_a_request_on_an_open_screen_covers_it(self):
        screen, history, asked = self.follow(old_lock_closing=False)
        self.assertEqual((screen["lock"], asked), ("covered", [2]), history)

    def test_a_request_during_the_old_locks_last_look_still_covers_the_screen(self):
        screen, history, asked = self.follow(old_lock_closing=True)
        self.assertEqual(history[:2], ["closing", "closing"])
        self.assertTrue(screen["lock"] == "covered" or screen["ended"],
                        f"without a live seat the screen is covered or its session ends: the lock after each look was {history}, "
                        f"lock starts={asked}, session ended={screen['ended']}")


if __name__ == "__main__":
    unittest.main()
