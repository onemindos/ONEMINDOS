# SPDX-License-Identifier: Apache-2.0
"""OneMind's window at the box's own screen, closed and opened again: the lock comes first. The real supervisor
(`onemind-desktop dashboard --supervise`) and the real commands run; the programs they start are stand-ins."""

import importlib
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
from threading import Thread, get_ident
import time
import unittest
from unittest.mock import Mock, patch

LAYERS = Path(__file__).resolve().parents[2] / "os/rootfs/layers"
LAUNCHER = LAYERS / "desktop-pc/usr/lib/onemind/onemind-desktop"
GENERATION = "a" * 32
KIOSK = "http://localhost:8080/?kiosk=1"
PLAIN = KIOSK + "&waybar=1"
SIGN_OUT = KIOSK + "&open=sign-out&waybar=1"


class Handed(Exception):
    """What a real execv never does: come back."""


class Browser:
    def __init__(self, pid, address):
        self.pid, self.address, self.returncode = pid, address, None
        self.windows = ["OneMind"]       # the titles of its windows; it ends with the last one

    def poll(self):
        return self.returncode

    def wait(self, timeout=None):
        return self.returncode

    def terminate(self):
        self.returncode = 0

    kill = terminate


class WindowAgain(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="onemind-desktop-")
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)
        self.ready = self.dir / "screen-ready"
        self.ready.touch()
        self.events, self.browsers, self.steps = [], [], []
        self.locked, self.clock = False, 0.0
        self.title = "OneMind"           # what a window that opens now is called
        self.answer = "locks"            # what the lock command does: locks, refuses, says nothing, or lies
        self.env = {"ONEMIND_DESKTOP_MODE": "desktop", "ONEMIND_SCREEN_READY": str(self.ready),
                    "ONEMIND_DESKTOP_PROFILE": str(self.dir / "browser")}
        self.enterContext(patch.object(sys, "path", [str(LAYERS / "onemind/usr/lib/onemind"), str(LAUNCHER.parent), *sys.path]))
        display = importlib.import_module("onemind_display")
        test_thread = get_ident()
        real_sleep, real_monotonic = time.sleep, time.monotonic

        # Other threads in the unit runner must not advance the desktop story or read its fake clock.
        def sleep(seconds):
            if get_ident() == test_thread:
                self.sleep(seconds)
            else:
                real_sleep(seconds)

        def monotonic():
            return self.clock if get_ident() == test_thread else real_monotonic()

        for fake in (patch("subprocess.Popen", self.start), patch("subprocess.run", self.run_command),
                     patch.object(time, "sleep", sleep), patch.object(time, "monotonic", monotonic),
                     patch("os.geteuid", return_value=os.geteuid() or 965), patch("os.execv", self.execv),
                     patch.object(display, "desktop_idle_covered", lambda env: self.locked)):
            self.enterContext(fake)
        self.launcher = runpy.run_path(str(LAUNCHER))
        self.main = self.launcher["main"]
        handoff = self.launcher["handoff"]
        self.enterContext(patch.multiple(handoff, FORM=self.dir / "no-form", expire_abandoned=Mock(),
                                         ask=lambda path: (200, {**self.seat(), "pending": False})))
        self.enterContext(patch.dict(self.main.__globals__, launch_seat=lambda env: self.seat(), wait_for_gateway=Mock(),
                                     start_url=lambda up: KIOSK, profile_browsers=lambda profile: self.running(),
                                     stop_browsers=self.stop))

    # ---- the desktop around it ----------------------------------------------------------------------------------
    def seat(self):
        return {"state": "locked"} if self.locked else {"state": "live", "owner": True, "launch_generation": GENERATION}

    def running(self):
        return [b.pid for b in self.browsers if b.returncode is None]

    def show(self, address):
        """Chromium: a second start with the same profile hands its address to the first one and ends."""
        browser = Browser(100 + len(self.browsers), address)
        if self.running():
            browser.returncode = 0
            next(b for b in self.browsers if b.returncode is None).windows.append(self.title)
        else:
            browser.windows = [self.title]
        self.events.append(("behind the lock" if self.locked else "in the open", address))
        self.browsers.append(browser)
        return browser

    def start(self, command, **_):
        if command[0] == "/usr/bin/notify-send":
            self.events.append("message")
            return Mock()
        self.assertEqual(command[0], "/usr/bin/chromium")
        return self.show(next(word for word in command if word.startswith("--app=")).removeprefix("--app="))

    def execv(self, path, command):
        self.start(command)
        raise Handed

    def stop(self, pids, find):
        for browser in self.browsers:
            if browser.pid in pids:
                browser.returncode = 0
                self.events.append("stopped")

    def run_command(self, command, **_):
        if command[0] == "/usr/bin/wlrctl":
            titles = [word.removeprefix("title:") for word in command if word.startswith("title:")]
            shown = [title for b in self.browsers if b.returncode is None for title in b.windows]
            found = [title for title in shown if not titles or title in titles]     # every one has the same name
            if found and command[2] == "focus":
                self.events.append(("front", found[0]))
            return Mock(returncode=0 if found else 1)
        if command[0] == "/usr/bin/chromium":
            child = self.start(command)
            return Mock(returncode=child.returncode)
        self.assertEqual(command, ["/usr/lib/onemind/onemind-display", "lock"])
        self.events.append("lock")
        if self.answer == "silent":
            raise subprocess.TimeoutExpired(command, 75)
        self.locked = self.answer in ("locks", "held")
        return Mock(returncode={"held": 2, "refused": 1}.get(self.answer, 0))

    def sleep(self, seconds):
        self.clock += max(seconds, 0.5)
        if seconds != 0.15:               # only the supervisor's own pause moves the story on
            return
        if self.steps:
            self.steps.pop(0)()
        else:
            self.ready.unlink(missing_ok=True)
            self.close()

    # ---- what a person does -------------------------------------------------------------------------------------
    def close(self):
        for browser in self.browsers:
            browser.returncode = 0

    def press(self, *words):
        with patch.object(sys, "argv", [str(LAUNCHER), *words]):
            try:
                return self.main()
            except Handed:
                return 0

    def wait(self):
        pass

    def story(self, *steps):
        """The supervisor runs, and between two of its looks one step happens. The events after the first window."""
        self.steps = list(steps)
        with patch.dict(os.environ, self.env):
            self.press("dashboard", "--supervise")
        self.assertEqual(self.events[0], ("in the open", PLAIN))      # the first window after a start: no lock
        return self.events[1:]

    # ---- the cases ----------------------------------------------------------------------------------------------
    def test_closed_and_opened_again_the_lock_comes_first(self):
        for words in (("dashboard",), ("open", "sign-out"), ("open", "approvals"), ("open", "launchpad"), ("open", "spaces")):
            with self.subTest(words=words):
                self.events, self.browsers, self.locked = [], [], False
                self.ready.touch()
                tag = self.dir / "dashboard-profile-tag"
                got = self.story(self.close, lambda: tag.write_text("b" * 32), lambda: self.press(*words), self.wait)
                self.assertEqual(got, ["lock", ("behind the lock", PLAIN)])
                self.assertFalse(tag.exists())       # so the sign-in at the lock opens a signed-in window

    def test_a_running_window_is_opened_without_a_lock(self):
        got = self.story(self.wait, lambda: self.press("dashboard"), lambda: self.press("open", "sign-out"), self.wait)
        self.assertEqual(got, [("front", "OneMind"), ("in the open", SIGN_OUT)])     # handed to the browser that runs
        self.assertEqual(self.browsers[1].returncode, 0)

    def test_after_the_sign_in_at_the_lock_there_is_no_second_one(self):
        def signed_in():
            self.locked = False

        got = self.story(self.close, lambda: self.press("dashboard"), self.wait, signed_in, self.wait,
                         lambda: self.press("dashboard"), lambda: self.press("open", "sign-out"), self.wait)
        self.assertEqual(got, ["lock", ("behind the lock", PLAIN), ("front", "OneMind"), ("in the open", SIGN_OUT)])

    def test_without_a_lock_there_is_a_message_and_no_window_and_it_can_be_tried_again(self):
        for self.answer in ("refused", "silent", "lies"):
            with self.subTest(answer=self.answer):
                self.events, self.browsers, self.locked = [], [], False
                self.ready.touch()

                def works():
                    self.answer = "locks"

                got = self.story(self.close, lambda: self.press("open", "sign-out"), self.wait, works,
                                 lambda: self.press("dashboard"), self.wait)
                self.assertEqual(got, ["lock", "message", "lock", ("behind the lock", PLAIN)])

    def test_a_lock_that_somebody_else_holds_counts(self):
        self.answer = "held"
        self.assertEqual(self.story(self.close, lambda: self.press("dashboard"), self.wait), ["lock", ("behind the lock", PLAIN)])

    def test_two_at_once_bring_one_lock_and_one_window(self):
        def both():
            self.press("open", "sign-out")
            self.press("dashboard")
            self.press("open", "approvals")

        self.assertEqual(self.story(self.close, both, self.wait, self.wait), ["lock", ("behind the lock", PLAIN)])

    def test_an_address_handed_to_a_window_that_closed_in_that_moment(self):
        def too_late():
            first = self.browsers[0]
            looked = self.running()
            first.returncode = 0
            with patch.dict(self.main.__globals__, profile_browsers=lambda profile: looked):
                self.press("open", "sign-out")

        got = self.story(too_late, self.wait, self.wait)
        # The authoritative handle has already exited. Recover behind the lock without opening sign-out.
        self.assertEqual(got, ["lock", ("behind the lock", PLAIN)])

    # ---- an installed app's window beside it: the same browser and the same name, another title ---------------------
    def only_the_app(self):
        self.browsers[0].windows = ["Memos"]
        self.clock += 60

    def test_beside_an_app_onemind_opens_again_without_a_lock(self):
        def both_are_there():
            self.assertEqual((self.browsers[0].returncode, self.browsers[0].windows), (None, ["Memos", "OneMind"]))
            self.press("dashboard")

        got = self.story(self.only_the_app, lambda: self.press("dashboard"), self.wait, both_are_there, self.wait)
        self.assertEqual(got, [("in the open", PLAIN), ("front", "OneMind")])
        self.assertEqual(self.browsers[1].returncode, 0)              # handed over: the sign-in goes on in that browser
        self.events, self.browsers = [], []
        self.ready.touch()
        got = self.story(self.only_the_app, lambda: self.press("open", "sign-out"), self.wait)
        self.assertEqual(got, [("in the open", SIGN_OUT)])

    def test_with_the_app_closed_too_the_lock_comes_first(self):
        got = self.story(self.only_the_app, self.close, lambda: self.press("dashboard"), self.wait)
        self.assertEqual(got, ["lock", ("behind the lock", PLAIN)])

    def test_the_pages_before_the_dashboard_come_to_the_front_and_get_no_second_window(self):
        for title in ("OneMind is starting", "Opening OneMind"):
            self.events, self.browsers, self.title = [], [], title
            self.ready.touch()
            self.assertEqual(self.story(self.wait, lambda: self.press("dashboard"), self.wait), [("front", title)])

    def test_a_window_that_is_still_loading_gets_no_second_one(self):
        self.title = "localhost:8080/?kiosk=1"

        def loaded():
            self.browsers[0].windows = ["OneMind"]

        got = self.story(self.wait, lambda: self.press("dashboard"), self.wait, loaded, self.wait, self.wait)
        self.assertEqual(got, [("front", "OneMind")])

    def test_two_presses_beside_an_app_open_one_window(self):
        def loads():
            self.title = "localhost:8080/?kiosk=1"
            self.only_the_app()

        def background_yields():
            before = self.clock
            worker = Thread(target=time.sleep, args=(0,))
            worker.start()
            worker.join()
            self.assertEqual(self.clock, before)

        def loaded():
            self.browsers[0].windows[-1] = "OneMind"

        got = self.story(loads, lambda: self.press("dashboard"), background_yields, lambda: self.press("dashboard"),
                         self.wait, loaded, self.wait, self.wait)
        self.assertEqual(got, [("in the open", PLAIN), ("front", "OneMind")])

    def test_the_launcher_and_the_panel_know_the_same_titles(self):
        folder = LAUNCHER.parent
        panel = runpy.run_path(str(folder / "onemind-panel"))
        titles = runpy.run_path(str(folder / "onemind_desktop_lifecycle.py"))["DASHBOARD_TITLES"]
        self.assertEqual([f"title:{title}" for title in titles], [panel["DASHBOARD_TITLE"], *panel["BEFORE_TITLES"]])

    def test_a_locked_or_ended_seat_opens_nothing(self):
        for state in ("locked", "ended", "waiting"):
            with (patch.dict(self.main.__globals__, launch_seat=lambda env: {"state": state}), patch.dict(os.environ, self.env)):
                for words in (("dashboard",), ("open", "sign-out")):
                    with self.assertRaises(SystemExit):
                        self.press(*words)
        self.assertEqual((self.events, [p.name for p in self.dir.iterdir()]), ([], ["screen-ready"]))


class ProfileBrowsers(unittest.TestCase):
    def setUp(self):
        with patch.object(sys, "path", [str(LAYERS / "onemind/usr/lib/onemind"), *sys.path]):
            self.launcher = runpy.run_path(str(LAUNCHER))

    def test_only_the_main_process_of_the_dashboards_own_profile(self):
        ours = [*self.launcher["browser_args"](Path("/run/user/965/x/browser"), kiosk=False)]
        lists = {"10": ours, "11": ["/usr/lib/chromium/chromium", "--type=zygote", "--user-data-dir=/run/user/965/x/browser"],
                 "12": ["/usr/bin/chromium", "--user-data-dir=/run/user/965/y/browser"], "13": ["/bin/sh", *ours], "14": [],
                 "self": ours}
        with tempfile.TemporaryDirectory() as tmp:
            for name, words in lists.items():
                (Path(tmp) / name).mkdir()
                (Path(tmp) / name / "cmdline").write_bytes(b"".join(word.encode() + b"\0" for word in words))
            (Path(tmp) / "15").mkdir()         # it ended while we looked
            found = self.launcher["profile_browsers"](Path("/run/user/965/x/browser"), Path(tmp))
        self.assertEqual(sorted(found), [10, 13])

    def test_a_browser_that_does_not_stop_is_killed(self):
        sent, left = [], [7, 8]

        def kill(pid, sig):
            sent.append((pid, sig.name))
            if pid == 7 or sig.name == "SIGKILL":
                left.remove(pid)

        self.launcher["stop_browsers"]([7, 8], lambda: list(left), kill, lambda s: None)
        self.assertEqual(sent, [(7, "SIGTERM"), (8, "SIGTERM"), (8, "SIGKILL")])


if __name__ == "__main__":
    unittest.main()
