# SPDX-License-Identifier: Apache-2.0
"""The PC desktop keeps the kiosk's local sign-in and isolates browser state."""
import configparser
import json
import os
from pathlib import Path
import re
import runpy
import socket
import subprocess
import sys
import tempfile
import tomllib
import unittest
from unittest.mock import Mock, call, patch
from urllib.parse import urlsplit
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[2]
LAYERS = ROOT / "os/rootfs/layers"
LAYER = LAYERS / "desktop-pc"
LAUNCHER = LAYER / "usr/lib/onemind/onemind-desktop"
KIOSK = LAYERS / "onemind/usr/lib/onemind"
GENERATION = "a" * 32
LIVE_SEAT = {"state": "live", "owner": True, "launch_generation": GENERATION}


def window_name(command):
    """The Wayland app id Chromium gives the window of this command: host, "_" and path, each "/" as "_", and the profile."""
    address = urlsplit(next(a for a in command if a.startswith("--app=")).removeprefix("--app="))
    return f"chrome-{address.hostname or ''}_{address.path.replace('/', '_')}-Default"


class Desktop(unittest.TestCase):
    def setUp(self):
        with patch.object(sys, "path", [str(KIOSK), *sys.path]):
            self.launcher = runpy.run_path(str(LAUNCHER))

    def test_browser_modes_keep_the_loopback_and_idle_lock(self):
        args = self.launcher["browser_args"]
        profile = Path("/run/user/965/session/browser")
        desktop = args(profile, kiosk=False)
        self.assertIn("--app=http://localhost:8080/?kiosk=1", desktop)
        # labwc maximizes OneMind (rc.xml). Chromium must not ask for it itself: then its panels' windows would be full size too.
        self.assertNotIn("--start-maximized", desktop)
        rules = ElementTree.parse(LAYER / "etc/xdg/onemind-labwc/rc.xml").getroot().find("windowRules")
        self.assertIn([{"name": "Maximize"}], [[action.attrib for action in rule] for rule in rules
                                               if rule.get("identifier") == "chrome-localhost__-Default"])
        self.assertIn("--class=onemind-dashboard", desktop)
        kiosk = args(profile, kiosk=True)
        self.assertEqual(kiosk[-2:], ["--kiosk", "http://localhost:8080/?kiosk=1"])
        for command in (desktop, kiosk):
            self.assertIn(f"--user-data-dir={profile}", command)
            self.assertIn("--incognito", command)
            self.assertIn("--ozone-platform=wayland", command)
            self.assertIn("--disable-background-networking", command)
            self.assertNotIn("--no-sandbox", command)

    def test_panel_opens_only_fixed_window_in_current_live_profile(self):
        from contextlib import nullcontext

        request_surface = self.launcher["request_surface"]
        show_surface = self.launcher["show_surface"]
        env = {"ONEMIND_DESKTOP_MODE": "desktop", "ONEMIND_DESKTOP_PROFILE": "/existing/profile",
               "ONEMIND_SCREEN_READY": "/existing/screen-ready"}
        run = Mock(side_effect=[subprocess.CompletedProcess([], 1), subprocess.CompletedProcess([], 0)])
        with tempfile.TemporaryDirectory() as temporary, patch.dict(request_surface.__globals__, {
            "require_live": Mock(return_value=GENERATION), "matches_launch": Mock(return_value=True),
            "seat_operation": lambda _env: nullcontext(Path(temporary)),
        }), patch.object(show_surface.__globals__["handoff"], "end_is_clear", return_value=True):
            profile = Path(temporary) / "browser"
            browser = Mock(poll=Mock(return_value=None))
            self.assertEqual(request_surface("https://example.test", env), 1)
            self.assertEqual(request_surface("approvals", env), 1)
            run.assert_not_called()
            self.assertEqual(request_surface("controls", env), 0)
            show_surface(profile, browser, env, run)
            focus, chromium = (call.args[0] for call in run.call_args_list)
            self.assertEqual(focus, ["/usr/bin/wlrctl", "toplevel", "focus", "app_id:chrome-localhost__desktop-panel-Default"])
            self.assertIn("--app=http://localhost:8080/desktop-panel", chromium)
            self.assertIn(f"--user-data-dir={profile}", chromium)
            self.assertIn("--incognito", chromium)
            self.assertNotIn("--start-maximized", chromium)
            run.reset_mock()
            run.side_effect = None
            run.return_value = subprocess.CompletedProcess([], 0)
            self.assertEqual(request_surface("sign-out", env), 0)
            show_surface(profile, browser, env, run)
            self.assertIn("--app=http://localhost:8080/?kiosk=1&open=sign-out&waybar=1", run.call_args.args[0])
            run.reset_mock()
            self.assertEqual(request_surface("stop", env), 0)
            show_surface.__globals__["matches_launch"].return_value = False
            show_surface(profile, browser, env, run)
            run.assert_not_called()

    def test_panel_does_not_retry_after_uncertain_focus_or_replay_after_browser_close(self):
        from contextlib import nullcontext

        show = self.launcher["show_surface"]
        ready = {"ONEMIND_SCREEN_READY": "/existing/screen-ready"}
        for problem in ("timeout", "socket error", "browser closed"):
            with self.subTest(problem=problem), tempfile.TemporaryDirectory() as directory:
                folder = Path(directory)
                browser = Mock()
                browser.poll.return_value = None
                request = folder / "surface-stop"
                request.write_text(GENERATION)

                def respond(command, **_):
                    if command[0] == "/usr/bin/wlrctl":
                        if problem == "timeout":
                            raise subprocess.TimeoutExpired(command, 1)
                        if problem == "socket error":
                            return subprocess.CompletedProcess(command, 1, stderr=b"no answer")
                        return subprocess.CompletedProcess(command, 1)
                    if command[0] == "/usr/bin/chromium":
                        browser.poll.return_value = 0
                        return subprocess.CompletedProcess(command, 1)
                    return subprocess.CompletedProcess(command, 0)

                run = Mock(side_effect=respond)
                with patch.dict(show.__globals__, seat_operation=lambda _env: nullcontext(folder),
                                matches_launch=Mock(return_value=True)), \
                        patch.object(show.__globals__["handoff"], "end_is_clear", return_value=True):
                    show(folder / "browser", browser, ready, run)
                self.assertFalse(request.exists())
                commands = [call.args[0][0] for call in run.call_args_list]
                recovery = folder / "dashboard-open-request"
                if problem == "browser closed":
                    self.assertEqual(commands, ["/usr/bin/wlrctl", "/usr/bin/chromium"])
                    self.assertEqual(recovery.read_text(), GENERATION)
                else:
                    self.assertEqual(commands, ["/usr/bin/wlrctl", "/usr/bin/notify-send"])
                    self.assertFalse(recovery.exists())

    def test_waybar_lock_is_local_and_reports_unconfirmed_cover(self):
        from contextlib import nullcontext

        main = self.launcher["main"]
        guards = main.__globals__
        display = sys.modules["onemind_display"]
        native = Mock()
        catch_up = Mock()
        lock = Mock(side_effect=lambda env, **options: display.lock(
            env, **options, run=native, later=catch_up, ask=Mock(side_effect=AssertionError("hub before cover")),
        ))
        notice = Mock(return_value=subprocess.CompletedProcess([], 0))
        with tempfile.TemporaryDirectory() as runtime:
            seat = Path(runtime) / "onemind-desktop-test"
            seat.mkdir(mode=0o700)
            ready = seat / "screen-ready"
            ready.write_text("locked\n")
            env = {"ONEMIND_DESKTOP_MODE": "desktop", "ONEMIND_SCREEN_READY": str(ready),
                   "XDG_RUNTIME_DIR": runtime, "WAYLAND_DISPLAY": "wayland-test", "LABWC_PID": "123"}
            for case, live, operation, code, current, expected in (
                ("no hub response", None, nullcontext, 0, True, 0),
                ("slow hub", TimeoutError(), nullcontext, 0, True, 0),
                ("busy seat", LIVE_SEAT, Mock(side_effect=BlockingIOError), 0, True, 0),
                ("native failure", LIVE_SEAT, nullcontext, 1, True, 1),
                ("native timeout", LIVE_SEAT, nullcontext, subprocess.TimeoutExpired(["lock"], 60), True, 1),
                ("already locked", LIVE_SEAT, nullcontext, 2, True, 0),
                ("normal success", LIVE_SEAT, nullcontext, 0, True, 0),
                ("stale actor", LIVE_SEAT, nullcontext, 0, False, 1),
            ):
                with self.subTest(case=case):
                    lock.reset_mock()
                    native.reset_mock()
                    catch_up.reset_mock()
                    native.side_effect = code if isinstance(code, Exception) else None
                    native.return_value = subprocess.CompletedProcess([], code)
                    notice.reset_mock()
                    hub = Mock(side_effect=live if isinstance(live, Exception) else None, return_value=live)
                    operation = Mock(side_effect=operation)
                    actor = ("labwc", 1, os.getuid()) if current else None
                    with patch.object(sys, "argv", [str(LAUNCHER), "lock"]), patch.dict(os.environ, env, clear=True), \
                            patch("os.geteuid", return_value=os.getuid() or 965), patch("subprocess.run", notice), \
                            patch.object(Path, "is_socket", return_value=True), \
                            patch.dict(guards, launch_seat=hub, seat_operation=operation, configured=lambda: True,
                                       process=lambda _pid: actor, own_session=lambda _env: (runtime, "wayland-test"),
                                       lock_display=lock):
                        self.assertEqual(main(), expected)
                    hub.assert_not_called()
                    operation.assert_not_called()
                    if current:
                        lock.assert_called_once()
                        self.assertEqual(lock.call_args.args[0], env)
                        native.assert_called_once_with(display.SWAYLOCK, env=env, check=False, timeout=60)
                        catch_up.assert_called_once_with(env, code == 0)
                    else:
                        lock.assert_not_called()
                    if expected and current:
                        notice.assert_called_once()
                        self.assertEqual(notice.call_args.args[0][0], "/usr/bin/notify-send")
                        self.assertIn("Screen lock could not be confirmed", notice.call_args.args[0])
                    else:
                        notice.assert_not_called()

    def test_waybar_lock_refuses_outside_the_current_configured_desktop(self):
        lock = self.launcher["lock_local_desktop"]
        run = Mock()
        cover = Mock()
        with tempfile.TemporaryDirectory() as runtime:
            seat = Path(runtime) / "onemind-desktop-test"
            seat.mkdir(mode=0o700)
            ready = seat / "screen-ready"
            ready.write_text("locked\n")
            env = {"ONEMIND_DESKTOP_MODE": "desktop", "ONEMIND_SCREEN_READY": str(ready),
                   "XDG_RUNTIME_DIR": runtime, "WAYLAND_DISPLAY": "wayland-test", "LABWC_PID": "123"}
            with patch.dict(lock.__globals__, process=lambda _pid: ("labwc", 1, os.getuid()),
                            lock_display=cover, configured=lambda: False), patch("subprocess.run", run), \
                    patch("os.path.exists", return_value=True), patch.object(Path, "is_socket", return_value=True):
                self.assertEqual(lock({**env, "ONEMIND_DESKTOP_MODE": "kiosk"}), 1)
                self.assertEqual(lock({**env, "WAYLAND_SOCKET": "9"}), 1)
                self.assertEqual(lock({**env, "WAYLAND_DISPLAY": "/unrelated/wayland"}), 1)
                run.assert_not_called()
                self.assertEqual(lock(env), 1)  # setup, with no local role
                run.assert_called_once()
                (seat / "desktop-ending").touch()
                with patch.dict(lock.__globals__, configured=lambda: True):
                    self.assertEqual(lock(env), 1)
            cover.assert_not_called()

    def test_permanent_bar_resets_backoff_after_a_healthy_run(self):
        follow = runpy.run_path(str(LAUNCHER.with_name("onemind-panel")))["follow_permanent"]
        clock, waits, stopped, started = [0], [], [], []
        lifetimes = iter([0, 0, 40, 0])
        runtime = self.enterContext(tempfile.TemporaryDirectory())

        def watch(*_):
            clock[0] += next(lifetimes)

        def over(_session, wait=0):
            if wait:
                waits.append(wait)
            return len(waits) == 4

        with patch.dict(follow.__globals__, session_over=over, watch_change=watch, stop=stopped.append,
                        attempt=lambda run, *args: run(*args)), \
                patch("subprocess.Popen", side_effect=lambda args: started.append(args) or Mock(pid=7, **{"poll.return_value": 1})), \
                patch.dict(os.environ, {"XDG_RUNTIME_DIR": runtime}), \
                patch("time.monotonic", side_effect=lambda: clock[0]):
            follow(object())
        self.assertEqual(waits, [1, 2, 1, 2])
        # Its colours are a file of this session, dark until OneMind's page says otherwise.
        style = Path(runtime, "onemind-bar/style.css")
        self.assertEqual(started, [["/usr/bin/waybar", "-c", "/etc/xdg/waybar/onemind.conf", "-s", str(style)]] * 4)
        self.assertEqual(style.read_text(), '@import url("/etc/xdg/waybar/onemind-dark.css");\n')
        self.assertEqual(style.parent.stat().st_mode & 0o777, 0o700)

    def test_one_program_reads_the_presses_for_all_screens_and_is_started_again(self):
        """Waybar would start one for each screen, end the wrong one when a screen goes, and leave a bar that does nothing."""
        panel = runpy.run_path(str(LAUNCHER.with_name("onemind-panel")))
        keep, helper = panel["keep_helper"], panel["HELPER"]
        bar, asked = Mock(pid=4242), []
        bar.poll.side_effect = [None, None, 0]          # it ends twice while the bar runs, then the bar ends
        over = Mock(return_value=False)
        with patch.dict(keep.__globals__, session_over=over, watch_change=lambda *args: asked.append((*args, os.environ["ONEMIND_BAR_PID"]))), \
                patch.dict(os.environ):
            keep("seat", bar)
        self.assertEqual(asked, [("seat", bar, None, [helper], "4242")] * 3)
        self.assertEqual(over.mock_calls, [call("seat", 1)] * 2)
        self.assertEqual(helper[2], "/usr/lib/onemind/onemind-bar")
        text = (LAYER / "etc/xdg/waybar/onemind.conf").read_text()
        self.assertNotIn("/usr/lib/onemind", "".join(line for line in text.splitlines() if not line.lstrip().startswith("//")))

    def test_dashboard_fallback_requires_a_confirmed_failed_desktop_handoff(self):
        fallback = self.launcher["dashboard_fallback"]
        self.assertFalse(fallback({}))
        self.assertFalse(fallback({"state": "waiting", "pending": False}))
        for state in ("setup", "switching", "ended", "live"):
            self.assertFalse(fallback({"state": state, "pending": False, "fallback": True}))
        self.assertFalse(fallback({"state": "waiting", "pending": True, "fallback": True}))
        self.assertTrue(fallback({"state": "waiting", "pending": False, "fallback": True}))
        self.assertFalse(fallback({"state": "locked", "pending": False}))
        self.assertTrue(fallback({"state": "locked", "pending": False, "fallback": True}))
        self.assertEqual(self.launcher["FALLBACK_URL"], "http://localhost:8080/?kiosk=1&desktop-fallback=1")

    def test_desktop_keeps_the_seat_runtime_and_cleans_up_the_profile(self):
        main = self.launcher["main"]
        with tempfile.TemporaryDirectory() as runtime:

            def launch(argv, *, env, check):
                self.assertEqual(argv, ["/usr/bin/labwc", "--config-dir", "/etc/xdg/onemind-labwc"])
                self.assertEqual(env["XDG_RUNTIME_DIR"], runtime)
                self.assertEqual(env["XDG_CURRENT_DESKTOP"], "labwc")
                self.assertEqual(Path(env["ONEMIND_DESKTOP_PROFILE"]).parent.parent, Path(runtime))
                self.assertEqual(Path(env["HOME"]).parent, Path(runtime))
                return type("ProcessResult", (), {"returncode": 0})()

            with (patch.object(sys, "argv", [str(LAUNCHER)]),
                  patch.dict(os.environ, XDG_RUNTIME_DIR=runtime, HOME="/nonexistent"),
                  patch("os.geteuid", return_value=965),
                  patch("subprocess.run", side_effect=launch)):
                self.assertEqual(main(), 0)
            self.assertEqual(list(Path(runtime).iterdir()), [])

    # Live bug #1849, found in the x86 lab on the signed release (2026-12-08): three settings each sent every PC's
    # screen to the greeter (or to a blocked page) and no CI leg ran the desktop check (F36 needs FDESKTOP=1).
    def test_greetd_can_load_pam_systemd_because_its_locked_memory_is_not_capped(self):
        unit = (LAYER / "usr/lib/systemd/system/greetd.service").read_text().splitlines()
        caps = next(line for line in unit if line.startswith("CapabilityBoundingSet="))
        # greetd calls mlockall(MCL_CURRENT | MCL_FUTURE). Without CAP_IPC_LOCK the 8 MiB default limit applies and
        # dlopen(pam_systemd.so) fails: no logind session, no XDG_RUNTIME_DIR, the session ends at once.
        self.assertTrue("CAP_IPC_LOCK" in caps or "LimitMEMLOCK=infinity" in unit)

    def test_the_greeter_sandbox_leaves_tmp_writable_for_the_xwayland_socket(self):
        unit = (LAYER / "usr/lib/systemd/system/greetd.service").read_text().splitlines()
        self.assertIn("ProtectSystem=strict", unit)
        self.assertNotIn("PrivateTmp=yes", unit)            # user-manager apps must see /tmp/.X11-unix
        writable = next(line for line in unit if line.startswith("ReadWritePaths=")).split("=", 1)[1].split()
        self.assertIn("/tmp", writable)                      # labwc: "cannot create xwayland server" otherwise

    def test_a_screen_without_a_gpu_still_gets_the_desktop_and_a_missing_session_is_named(self):
        main = self.launcher["main"]
        seen = {}

        def launch(argv, *, env, check):
            seen.update(env)
            return type("ProcessResult", (), {"returncode": 0})()

        with tempfile.TemporaryDirectory() as runtime:
            with (patch.object(sys, "argv", [str(LAUNCHER)]),
                  patch.dict(os.environ, XDG_RUNTIME_DIR=runtime, HOME="/nonexistent"),
                  patch("os.geteuid", return_value=965), patch("subprocess.run", side_effect=launch)):
                self.assertEqual(main(), 0)
        self.assertEqual(seen["WLR_RENDERER_ALLOW_SOFTWARE"], "1")
        env = {k: v for k, v in os.environ.items() if k != "XDG_RUNTIME_DIR"}
        with (patch.object(sys, "argv", [str(LAUNCHER)]), patch.dict(os.environ, env, clear=True),
              patch("os.geteuid", return_value=965), patch("subprocess.run", side_effect=launch),
              patch("sys.stderr") as err):
            self.assertEqual(main(), 1)                      # was: KeyError traceback, lost with the session
        self.assertIn("pam_systemd", "".join(c.args[0] for c in err.write.call_args_list))

    def test_the_session_uses_only_the_gpu_with_the_connected_panel(self):
        # Live bug #1849 (Dell Inspiron 24 7459): labwc gets WLR_DRM_DEVICES naming the card that drives the panel.
        main = self.launcher["main"]
        seen = {}

        def launch(argv, *, env, check):
            seen["env"] = env
            return type("ProcessResult", (), {"returncode": 0})()

        with tempfile.TemporaryDirectory() as runtime:
            with (patch.object(sys, "argv", [str(LAUNCHER)]),
                  patch.dict(os.environ, XDG_RUNTIME_DIR=runtime, HOME="/nonexistent"),
                  patch.object(sys.modules["onemind_kiosk"], "panel_cards", return_value=["/dev/dri/card1"]),
                  patch("os.geteuid", return_value=965),
                  patch("subprocess.run", side_effect=launch)):
                os.environ.pop("WLR_DRM_DEVICES", None)
                self.assertEqual(main(), 0)
        self.assertEqual(seen["env"]["WLR_DRM_DEVICES"], "/dev/dri/card1")

    def test_greetd_never_falls_back_to_a_bare_sign_in_prompt(self):
        # Live bug #1849: greetd's greeter is the safe screen; tuigreet opens only from it, on Enter.
        config = tomllib.loads((LAYER / "etc/greetd/config.toml").read_text())
        command = config["default_session"]["command"]
        self.assertTrue(command.startswith("/usr/lib/onemind/onemind-screen --safe --sign-in /usr/bin/tuigreet "), command)
        self.assertEqual(config["default_session"]["user"], "_greetd")
        self.assertTrue((LAYERS / "onemind/usr/lib/onemind/onemind-screen").exists())


class KeepScreen(unittest.TestCase):
    """Live bug #1849: a compositor that ends or cannot start is retried, then the safe screen shows, never the greeter."""

    LABWC = ["/usr/bin/labwc", "--config-dir", "/etc/xdg/onemind-labwc"]
    SAFE = "/usr/lib/onemind/onemind-screen"

    def setUp(self):
        with patch.object(sys, "path", [str(KIOSK), *sys.path]):
            self.launcher = runpy.run_path(str(LAUNCHER))
        self.calls, self.sleeps = [], []

    def keep(self, codes, durations, rounds):
        codes, durations, now = iter(codes), iter(durations), [0.0]

        def run(argv, *, env, check):
            self.calls.append(argv)
            if argv[0] == self.SAFE:
                return type("ProcessResult", (), {"returncode": 0})()
            now[0] += next(durations)
            code = next(codes)
            if isinstance(code, Exception):
                raise code
            return type("ProcessResult", (), {"returncode": code})()

        with patch("sys.stderr"):
            return self.launcher["keep_screen"](self.LABWC, {}, run=run, sleep=self.sleeps.append,
                                                clock=lambda: now[0], rounds=rounds)

    def test_quick_failures_back_off_then_show_the_safe_screen_and_try_again(self):
        self.keep([1, 1, 1, 1], [1, 1, 1, 1], rounds=4)
        self.assertEqual(self.calls, [self.LABWC, self.LABWC, self.LABWC, [self.SAFE, "--safe", "--for", "300"],
                                      self.LABWC])
        self.assertEqual(self.sleeps, [2, 5, 2])

    def test_a_compositor_that_cannot_even_be_executed_counts_as_a_failure(self):
        self.keep([FileNotFoundError("labwc"), 1, 1], [0, 1, 1], rounds=3)
        self.assertEqual(self.calls[-1][0], self.SAFE)
        self.assertEqual(self.sleeps, [2, 5])

    def test_a_healthy_run_resets_the_count_and_a_clean_exit_ends_the_session(self):
        self.assertEqual(self.keep([1, 1, 2, 1, 0], [1, 1, 600, 1, 600], rounds=10), 0)
        self.assertNotIn(self.SAFE, [c[0] for c in self.calls])
        self.assertEqual(self.sleeps, [2, 5, 2, 5])

    def test_a_sign_out_leaves_a_mark_the_greeter_can_read_and_a_failure_does_not(self):
        """Issue #2385: after `labwc --exit` the safe screen said THE SCREEN COULD NOT START. A clean end marks the
        sign-out (mode 0644 despite the session's umask 0077, for greetd's _greetd account); every start clears it."""
        import stat as st
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            mark = os.path.join(d, "ended")
            old = os.umask(0o077)
            try:
                with patch("sys.stderr"):
                    self.assertEqual(self.launcher["keep_screen"](self.LABWC, {}, run=lambda argv, **kw: type(
                        "R", (), {"returncode": 0})(), sleep=self.sleeps.append, clock=lambda: 0.0, rounds=1,
                        ended=mark), 0)
            finally:
                os.umask(old)
            self.assertEqual(open(mark).read(), "signed-out\n")
            self.assertEqual(st.S_IMODE(os.stat(mark).st_mode), 0o644)
            with patch("sys.stderr"):
                self.launcher["keep_screen"](self.LABWC, {}, run=lambda argv, **kw: type("R", (), {"returncode": 1})(),
                                             sleep=self.sleeps.append, clock=lambda: 0.0, rounds=1, ended=mark)
            self.assertFalse(os.path.exists(mark))                 # a start clears it; a failure leaves none
        self.assertEqual(self.launcher["SESSION_ENDED"], "/run/onemind-session/ended")
        self.assertIn("d /run/onemind-session 0755 onemind-kiosk onemind-kiosk -",
                      (LAYER / "usr/lib/tmpfiles.d/onemind-desktop.conf").read_text().splitlines())
        session = (LAYER / "usr/share/wayland-sessions/onemind-desktop.desktop").read_text()
        self.assertIn("Exec=/usr/lib/onemind/onemind-desktop", session)

    def test_greetd_auto_login_and_choices_use_the_same_unprivileged_launcher(self):
        config = tomllib.loads((LAYER / "etc/greetd/config.toml").read_text())
        self.assertEqual(config["terminal"], {"vt": 7, "switch": True})
        self.assertEqual(config["initial_session"]["user"], "onemind-kiosk")
        for mode, name in (("desktop", "OneMind Desktop"), ("kiosk", "OneMind Kiosk")):
            file = LAYER / f"usr/share/wayland-sessions/onemind-{mode}.desktop"
            entry = configparser.ConfigParser()
            entry.read(file)
            suffix = " kiosk" if mode == "kiosk" else ""
            self.assertEqual(entry["Desktop Entry"]["Name"], name)
            self.assertEqual(entry["Desktop Entry"]["Exec"], config["initial_session"]["command"] + suffix)

    def test_native_desktop_is_packaged_only_for_the_pc_screen_board(self):
        rootfs = (ROOT / "os/rootfs/Containerfile").read_text()
        self.assertIn("COPY --from=image-context /image-context/layers/desktop-pc/ /tmp/onemind/desktop-pc/", rootfs)
        scripts = list((ROOT / "os/boards").glob("*/post-install.sh"))
        installers = [p.parent.name for p in scripts if "cp -a /tmp/onemind/desktop-pc/. /" in p.read_text()]
        self.assertEqual(installers, ["x86_64-efi"])
        desktop_pkgs = {"labwc", "greetd", "waybar", "fuzzel", "mako-notifier",
                        "xdg-desktop-portal", "xdg-desktop-portal-wlr", "wayvnc", "squeekboard",
                        "pipewire", "wireplumber"}
        pc_pkgs = (ROOT / "os/boards/x86_64-efi/packages-debian.txt").read_text()
        self.assertLessEqual(desktop_pkgs, set(pc_pkgs.split()))


class EverydayApps(unittest.TestCase):
    """The desktop's file manager, terminal and regular browser (founder, 2026-12-06; CRITERIA-FIRSTBOOT.md F44)."""

    def setUp(self):
        with patch.object(sys, "path", [str(KIOSK), *sys.path]):
            self.launcher = runpy.run_path(str(LAUNCHER))

    def test_the_regular_browser_keeps_a_profile_in_home_and_never_takes_a_url_as_a_flag(self):
        command = self.launcher["app_command"]("browser", ["--no-sandbox", "https://example.org"], Path("/home/onemind-kiosk"))
        self.assertEqual(command[0], "/usr/bin/chromium")
        self.assertIn("--user-data-dir=/home/onemind-kiosk/.config/chromium", command)
        self.assertEqual(command[-3:], ["--", "--no-sandbox", "https://example.org"])
        for flag in ("--incognito", "--kiosk", "--app=", "--class=onemind-dashboard"):
            self.assertFalse(any(a.startswith(flag) for a in command[:command.index("--")]), flag)
        self.assertEqual(self.launcher["app_command"]("terminal", [], Path("/h")),
                         ["/usr/bin/foot", "--config=/etc/xdg/onemind-foot/foot.ini"])
        self.assertEqual(self.launcher["app_command"]("files", ["/tmp/folder"], Path("/h")), ["/usr/bin/thunar", "--", "/tmp/folder"])
        with self.assertRaises(SystemExit):
            self.launcher["app_command"]("shell", [], Path("/h"))

    def test_apps_start_from_the_user_manager_outside_the_greeter_sandbox(self):
        # greetd.service binds Chromium's kiosk lockdown and sets no-new-privileges for everything it starts;
        # the regular apps start from the person's systemd user manager instead.
        env = {"WAYLAND_DISPLAY": "wayland-0", "HOME": "/home/onemind-kiosk", "XDG_CURRENT_DESKTOP": "labwc",
               "ONEMIND_DESKTOP_PROFILE": "/run/user/965/x/browser", "XDG_RUNTIME_DIR": "/run/user/965"}
        seen = []

        def run(argv, *, env, check, timeout):
            seen.append(argv)
            return type("ProcessResult", (), {"returncode": 0})()

        with (tempfile.TemporaryDirectory(prefix="onemind-desktop-") as folder,
              patch("subprocess.run", side_effect=run), patch("os.execve") as execve,
              patch.dict(self.launcher["launch"].__globals__, launch_seat=Mock(return_value=LIVE_SEAT))):
            ready = Path(folder) / "screen-ready"
            ready.write_text("locked\n")
            self.assertEqual(self.launcher["launch"]("browser", ["https://example.org"], dict(env, ONEMIND_SCREEN_READY=str(ready))), 0)
        execve.assert_not_called()
        argv = seen[0]
        self.assertEqual(argv[:3], ["/usr/bin/systemd-run", "--user", "--collect"])
        self.assertIn("--property=UMask=0027", argv)  # worklist 60: the gateway can read what it saves for quarantine
        self.assertTrue(any(a.startswith("--slice=onemind-seat-") for a in argv))
        self.assertIn("--service-type=exec", argv)
        self.assertNotIn("--no-block", argv)
        self.assertTrue(any(a.startswith("--property=ExecCondition=/usr/lib/onemind/onemind-desktop check-launch ") for a in argv))
        self.assertIn("--setenv=WAYLAND_DISPLAY=wayland-0", argv)
        self.assertIn("--setenv=HOME=/home/onemind-kiosk", argv)
        self.assertFalse(any("ONEMIND_DESKTOP_PROFILE" in a for a in argv))    # the dashboard's private profile stays its own
        self.assertEqual(argv[argv.index("--") + 1], "/usr/bin/chromium")

    def test_without_a_user_manager_the_app_cannot_escape_the_managed_slice(self):
        with (tempfile.TemporaryDirectory(prefix="onemind-desktop-") as folder,
              patch("subprocess.run", return_value=Mock(returncode=1)) as run, patch("os.execve") as execve,
              patch.dict(self.launcher["launch"].__globals__, launch_seat=Mock(return_value=LIVE_SEAT))):
            ready = Path(folder) / "screen-ready"
            ready.write_text("locked\n")
            self.assertEqual(self.launcher["launch"]("terminal", [], {"ONEMIND_SCREEN_READY": str(ready)}), 1)
        start, stop = [call.args[0] for call in run.call_args_list]
        unit = next(arg.removeprefix("--unit=") for arg in start if arg.startswith("--unit="))
        self.assertEqual(stop, ["/usr/bin/systemctl", "--user", "--no-block", "stop", unit])
        execve.assert_not_called()

    def test_first_login_seeds_downloads_and_the_onemind_files_bookmarks(self):
        seed = self.launcher["seed_home"]
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            seed(home, home / ".config", "onemind-7k2m9q")
            self.assertTrue((home / "Downloads").is_dir())
            self.assertEqual((home / ".config/user-dirs.dirs").read_text(), 'XDG_DOWNLOAD_DIR="$HOME/Downloads"\n')
            marks = (home / ".config/gtk-3.0/bookmarks").read_text().splitlines()
            # WebDAV refuses loopback (files/webdav.py), so the bookmark names the box's LAN name, never 127.0.0.1;
            # it is never the raw /data/onemind/files folder (that would skip Trash, versions and the index).
            self.assertEqual(marks, [f"{(home / 'Downloads').as_uri()} Downloads",
                                     "davs://onemind-7k2m9q.local/dav/Home OneMind Files",
                                     "davs://onemind-7k2m9q.local/dav/Shared OneMind Shared"])
            self.assertNotIn("/data/onemind/files", "\n".join(marks))
            # A person's own changes are kept on the next login.
            (home / ".config/gtk-3.0/bookmarks").write_text("file:///tmp Mine\n")
            seed(home, home / ".config", "onemind-7k2m9q")
            self.assertEqual((home / ".config/gtk-3.0/bookmarks").read_text(), "file:///tmp Mine\n")

    def test_an_odd_host_name_gets_no_webdav_bookmark(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            self.launcher["seed_home"](home, home / ".config", "box name/../x")
            self.assertNotIn("davs://", (home / ".config/gtk-3.0/bookmarks").read_text())

    def test_the_desktop_session_keeps_its_lasting_home(self):
        main = self.launcher["main"]
        with tempfile.TemporaryDirectory() as runtime, tempfile.TemporaryDirectory() as home:

            def launch(argv, *, env, check):
                self.assertEqual(env["HOME"], home)
                self.assertNotIn("XDG_CONFIG_HOME", env)
                self.assertTrue((Path(home) / ".config/gtk-3.0/bookmarks").is_file())
                return type("ProcessResult", (), {"returncode": 0})()

            env = {k: v for k, v in os.environ.items() if not k.startswith("XDG_")}
            with (patch.object(sys, "argv", [str(LAUNCHER)]),
                  patch.dict(os.environ, env, clear=True),
                  patch.dict(os.environ, XDG_RUNTIME_DIR=runtime, HOME=home),
                  patch("os.geteuid", return_value=965),
                  patch("socket.gethostname", return_value="onemind-7k2m9q"),
                  patch("subprocess.run", side_effect=launch)):
                self.assertEqual(main(), 0)

    def test_the_account_home_is_on_data_and_made_at_boot(self):
        tmpfiles = (LAYER / "usr/lib/tmpfiles.d/onemind-desktop.conf").read_text()
        self.assertIn("d /home/onemind-kiosk 0700 onemind-kiosk onemind-kiosk -", tmpfiles.splitlines())
        fstab = (LAYERS / "base/etc/fstab").read_text()
        self.assertRegex(fstab, r"(?m)^/data/state/home\s+/home\s+none\s+bind")
        # The account comes from sysusers.d (fixed id 965, #1752); the build checks the home it gets there.
        self.assertIn('test "$(getent passwd onemind-kiosk | cut -d: -f6)" = /home/onemind-kiosk',
                      (ROOT / "os/rootfs/Containerfile").read_text())
        self.assertIn('u onemind-kiosk 965 "OneMind kiosk" /home/onemind-kiosk /usr/sbin/nologin',
                      (LAYERS / "onemind/usr/lib/sysusers.d/onemind-kiosk.conf").read_text().splitlines())

    def test_packages_and_wiring(self):
        lines = (ROOT / "os/boards/x86_64-efi/packages-debian.txt").read_text().splitlines()
        pkgs = {word for line in lines for word in line.split("#", 1)[0].split()}
        self.assertLessEqual({"thunar", "tumbler", "xfconf", "gvfs", "gvfs-backends", "gvfs-daemons", "gvfs-fuse",
                              "glib-networking", "libnss-mdns", "xdg-desktop-portal-gtk", "foot", "xdg-utils"}, pkgs)
        self.assertNotIn("thunar-volman", pkgs)      # plugged-in drives never open by themselves
        # Issue #2340: the bar's SVG icons are drawn by gdk-pixbuf's SVG loader, a Recommends only (Recommends are off).
        self.assertIn("librsvg2-common", pkgs)
        self.assertIn("grep -q 'image/svg+xml' /usr/lib/x86_64-linux-gnu/gdk-pixbuf-2.0/2.10.0/loaders.cache",
                      (ROOT / "os/boards/x86_64-efi/post-install.sh").read_text().splitlines())
        portals = configparser.ConfigParser()
        portals.read(LAYER / "etc/xdg/xdg-desktop-portal/labwc-portals.conf")
        self.assertEqual(dict(portals["preferred"]), {"default": "none", "org.freedesktop.impl.portal.filechooser": "gtk"})
        mime = configparser.ConfigParser()
        mime.read(LAYER / "etc/xdg/mimeapps.list")
        self.assertEqual(mime["Default Applications"]["inode/directory"], "thunar.desktop")
        self.assertEqual(mime["Default Applications"]["x-scheme-handler/https"], "chromium.desktop")
        for app, exec_ in (("chromium", "/usr/lib/onemind/onemind-desktop browser %U"),
                           ("foot", "/usr/lib/onemind/onemind-desktop terminal")):
            entry = configparser.ConfigParser(interpolation=None)
            entry.read(LAYER / f"usr/local/share/applications/{app}.desktop")
            self.assertEqual(entry["Desktop Entry"]["Exec"], exec_)
        rc = (LAYER / "etc/xdg/onemind-labwc/rc.xml").read_text()
        for app in ("files", "terminal", "browser"):       # the keys; the dock has their tiles (dashboard/src/shell/boxScreen.test.tsx)
            self.assertIn(f'command="/usr/lib/onemind/onemind-desktop {app}"', rc)
        foot = (LAYER / "etc/xdg/onemind-foot/foot.ini").read_text()
        self.assertIn("shell=/usr/lib/onemind/onemind-shell", foot.splitlines())
        gtk = configparser.ConfigParser()
        gtk.read(LAYER / "etc/xdg/gtk-3.0/settings.ini")
        self.assertEqual(gtk["Settings"]["gtk-theme-name"], "OneMind")
        self.assertTrue((LAYER / "usr/share/themes/OneMind/gtk-3.0/gtk.css").is_file())

    # WO-102: Debian's typefaces and small desktop tools, only on the PC image.
    TYPEFACES = {"fonts-inter", "fonts-jetbrains-mono", "fonts-liberation", "fonts-noto-color-emoji",
                 "fonts-noto-core", "fonts-unifont"}
    TOOLS = {"cliphist", "libnotify-bin", "slurp", "swappy", "wf-recorder", "wlsunset", "wob", "xdg-user-dirs"}

    def test_typefaces_and_small_tools_are_on_the_pc_image_only_and_licence_watched(self):
        def names(path):
            return [word for line in path.read_text().splitlines() for word in line.partition("#")[0].split()]

        wanted = self.TYPEFACES | self.TOOLS
        self.assertEqual(len(wanted), 14)
        pc = ROOT / "os/boards/x86_64-efi/packages-debian.txt"
        watch = names(ROOT / "os/update/licence-watch.txt")
        for package in sorted(wanted):
            self.assertEqual(names(pc).count(package), 1, package)
            self.assertEqual(watch.count(package), 1, package)
        # wdisplays goes past the gateway, xdg-terminal-exec is one more way to a terminal, lxpolkit needs polkitd (F24).
        left_out = {"wdisplays", "xdg-terminal-exec", "lxpolkit", "polkitd"}
        self.assertFalse(left_out & (set(names(pc)) | set(watch)))
        lists = {*(ROOT / "os/boards").glob("*/*.txt"), *(ROOT / "os/rootfs/packages").glob("*.txt")} - {pc}
        self.assertGreater(len(lists), 5)
        for path in sorted(lists):
            self.assertFalse((wanted | left_out) & set(names(path)), path)

    def test_mako_activation_keeps_the_desktop_notification_policy(self):
        command = "/usr/bin/mako --config /etc/xdg/mako/onemind.conf"
        startup = (LAYER / "etc/xdg/onemind-labwc/autostart").read_text().splitlines()
        activation = (LAYER / "usr/share/onemind/desktop/mako-activation.dbus").read_text().splitlines()
        build = (ROOT / "os/boards/x86_64-efi/post-install.sh").read_text()
        unit = (LAYER / "usr/lib/systemd/user/mako.service.d/20-onemind-privacy.conf").read_text().splitlines()
        self.assertIn(command + " &", startup)
        self.assertIn("Name=org.freedesktop.Notifications", activation)
        self.assertIn("Exec=" + command, activation)
        self.assertIn("install -Dm644 /usr/share/onemind/desktop/mako-activation.dbus "
                      "/usr/local/share/dbus-1/services/fr.emersion.mako.service", build.splitlines())
        self.assertIn("ExecStart=" + command, unit)

        policy = (LAYER / "etc/xdg/mako/onemind.conf").read_text()
        defaults, criteria = policy.split("[]\n", 1)
        for rule in ("format=OneMind", "actions=0", "icons=0", "history=0", "ignore-timeout=1", "default-timeout=1"):
            self.assertIn(rule, defaults.splitlines())
        self.assertTrue(criteria.startswith("invisible=1\n"))
        critical, *fixed = criteria.strip().split("\n\n")[1:]
        match, *rules = (line for line in critical.splitlines() if not line.startswith("#"))
        self.assertEqual(match, '[app-name="thunar" urgency=critical !expiring !actionable]')
        self.assertEqual(set(rules), {
            r"format=Device operation in progress\nDo not disconnect media until the operation finishes.",
            "invisible=0", "ignore-timeout=0", "default-timeout=0", "on-button-right=none", "on-touch=none",
        })
        self.assertIn("sort=-priority", defaults.splitlines())
        restored = [block.splitlines()[0] for block in fixed]
        self.assertEqual(len(restored), 5)
        for match in restored:
            self.assertIn('app-name="OneMind" app-icon="" category="" desktop-entry="" !actionable', match)
            self.assertIn('body="', match)

    def test_the_desktop_uses_one_typeface_and_the_terminal_its_own(self):
        xdg = LAYER / "etc/xdg"
        css = (xdg / "waybar/onemind.css").read_text()
        self.assertRegex(css, r'(?m)^\* \{ font-family: "Inter"; font-size: 14px; ')
        self.assertEqual(set(re.findall(r"font-family: ([^;]+);", css)), {'"Inter"'})
        self.assertRegex(css, r'(?m)^#custom-clock \{[^}]*font-feature-settings: "tnum";')   # the minute never moves the bar
        for file, line in (("fuzzel/fuzzel.ini", "font=Inter:size=11"), ("mako/onemind.conf", "font=Inter 11"),
                           ("gtk-3.0/settings.ini", "gtk-font-name=Inter 11"),
                           ("onemind-foot/foot.ini", "font=JetBrains Mono:size=11")):
            self.assertIn(line, (xdg / file).read_text().splitlines(), file)
        for path in xdg.rglob("*"):
            if path.is_file():
                self.assertNotIn("DejaVu", path.read_text(), path)
        # fontconfig never reports a missing typeface, so the image build compares its answers.
        build = (ROOT / "os/boards/x86_64-efi/post-install.sh").read_text()
        self.assertIn("for want in 'Inter=Inter' 'emoji=Noto Color Emoji' 'JetBrains Mono=JetBrains Mono'; do", build)
        self.assertIn("got=$(fc-match -f '%{family[0]}' \"${want%%=*}\")", build)

    def test_the_small_tools_start_nothing_by_themselves(self):
        build = (ROOT / "os/boards/x86_64-efi/post-install.sh").read_text().splitlines()
        named = next(i for i, line in enumerate(build)
                     if line.startswith('login_start="app-$(systemd-escape xdg-user-dirs)@autostart.service"'))
        self.assertEqual(build[named + 1:named + 3], [
            'systemctl --global mask "$login_start"',
            'test "$(readlink "/etc/systemd/user/$login_start")" = /dev/null'])
        # No key, no autostart line, no bar button and no unit of the desktop names one of them: no copy history either.
        commands = {"cliphist", "notify-send", "slurp", "swappy", "wf-recorder", "wlsunset", "wob", "xdg-user-dirs-update"}
        pattern = re.compile(r"(?<![\w-])(%s)(?![\w-])" % "|".join(sorted(commands)))
        # Three files may name one tool: the message that no program opens an office file yet (WO-119), the one that
        # OneMind's window did not open because the screen could not be locked first, and the bar's, that OneMind does not answer.
        found = {str(path.relative_to(LAYER)): set(pattern.findall(path.read_text()))
                 for path in LAYER.rglob("*") if path.is_file() and path.parent.name != "__pycache__"}     # Python's own, left by a test that ran a file
        self.assertEqual({path: names for path, names in found.items() if names},
                         {"usr/lib/onemind/onemind-no-office": {"notify-send"}, "usr/lib/onemind/onemind-desktop": {"notify-send"},
                          "usr/lib/onemind/onemind-bar": {"notify-send"}})

    def test_the_one_bar_has_every_item_in_order_and_each_press_is_one_word(self):
        """Founder 2026-12-31: OneMind's own bar over every program. The apps moved to the dock (founder 2026-12-06)."""
        import json
        waybar = LAYER / "etc/xdg/waybar"
        text = (waybar / "onemind.conf").read_text()
        bar = json.loads("\n".join(line for line in text.splitlines() if not line.lstrip().startswith("//")))
        shown = []
        for key in ("modules-left", "modules-center", "modules-right"):
            for module in bar[key]:
                shown += bar[module]["modules"] if module.startswith("group/") else [module]
        words = {"custom/onemind": "onemind", "custom/space": "space", "custom/app": "app", "custom/notes": "app-notes",
                 "custom/health": "health", "network": "network", "pulseaudio": "sound", "battery": "battery",
                 "custom/controls": "controls", "custom/stop": "stop", "custom/clock": "notifications", "custom/count": "notifications"}
        self.assertEqual(shown, list(words))
        for item, word in words.items():       # a press says which item, and starts no program
            # labwc's menu, opened while the button is down, would keep the release, and Waybar gives every later click to that item.
            event = "on-click-release" if item == "custom/app" else "on-click"
            self.assertEqual({key: bar[item][key] for key in bar[item] if key.startswith("on-")},
                             {event: f"echo {word} 1<>$XDG_RUNTIME_DIR/onemind-bar/press"}, item)
        # Every text that a person or a program can choose is escaped: Waybar reads markup.
        for item in ("custom/onemind", "custom/space", "custom/app", "custom/stop", "custom/clock"):
            self.assertIs(bar[item]["escape"], True, item)
        # The window manager keeps the bar's room free, so a bar that starts again changes no window.
        rc = (LAYER / "etc/xdg/onemind-labwc/rc.xml").read_text()
        self.assertEqual(re.findall(r'<margin top="([0-9]+)" />', rc), [str(bar["height"])])
        self.assertEqual((bar["layer"], bar["exclusive"], bar["margin-top"]), ("top", False, -bar["height"]))
        for gone in ("wireplumber", "custom/local", "wlr/taskbar", "custom/lock", "image#"):
            self.assertNotIn(f'"{gone}', text)
        # Every picture the styles name is on the image, drawn there and fetched from nowhere, and none sits unused.
        icons = LAYER / "usr/share/onemind/icons"
        styles = "".join((waybar / name).read_text() for name in ("onemind.css", "onemind-light.css", "onemind-dark.css"))
        named = set(re.findall(r'url\("/usr/share/onemind/icons/bar/([\w-]+\.svg)"\)', styles))
        self.assertEqual(styles.count(".svg"), len(re.findall(r'url\("/usr/share/onemind/icons/bar/[\w-]+\.svg"\)', styles)))
        self.assertEqual({path.name for path in (icons / "bar").iterdir()}, named)
        self.assertEqual({path.name for path in icons.glob("*.svg")}, {"dashboard.svg"})
        for path in icons.rglob("*.svg"):
            svg = path.read_text()
            self.assertTrue(svg.startswith('<svg xmlns="http://www.w3.org/2000/svg"'), path)
            self.assertNotRegex(svg, r"(?i)https?://(?!www\.w3\.org/2000/svg)|<script|<image|xlink:href")
        for owner in ("MIT License", "Phosphor", "Lucide"):
            self.assertIn(owner, (icons / "LICENSE").read_text())
        # Every app tile the hub lets through has its picture here, and none more.
        relay = (ROOT / "core/onemind_core/routers/screen_bar.py").read_text()
        self.assertEqual(set(re.search(r"Picture = Literal\[(.*?)\]", relay, re.S).group(1).replace('"', "").replace(",", " ").split()),
                         {name[4:-4] for name in named if name.startswith("app-")})
        # The dashboard is also an entry in the launcher (fuzzel), with its own icon.
        entry = configparser.ConfigParser(interpolation=None)
        entry.read(LAYER / "usr/local/share/applications/onemind-dashboard.desktop")
        self.assertEqual(entry["Desktop Entry"]["Exec"], "/usr/lib/onemind/onemind-desktop dashboard")
        self.assertTrue((icons / Path(entry["Desktop Entry"]["Icon"]).name).is_file())

    def test_the_window_manager_puts_a_panel_under_its_item(self):
        """labwc 0.8.3 has no "move to x, y": the page writes the distance in twelve bits, and each bit has one rule."""
        import fnmatch
        rules = ElementTree.parse(LAYER / "etc/xdg/onemind-labwc/rc.xml").getroot().find("windowRules")

        def placed(title, app_id="chrome-localhost__-Default"):
            x = y = 0
            seen = []
            for rule in rules:
                if (fnmatch.fnmatchcase(app_id, rule.get("identifier", "*")) and fnmatch.fnmatchcase(title, rule.get("title", "*"))):
                    for action in rule.findall("action"):
                        seen.append(action.get("name"))
                        if action.get("name") == "MoveRelative":
                            x, y = x + int(action.get("x")), y + int(action.get("y"))
            return x, y, seen
        for side, sign in (("L", 1), ("R", -1)):
            for distance in (0, 1, 8, 300, 1366, 4095):
                x, y, seen = placed(f"about:blank#onemind-panel-{side}-{distance:012b}")
                self.assertEqual((x, y), (sign * distance, 6))
                self.assertNotIn("Maximize", seen)
                self.assertIn("ToggleAlwaysOnTop", seen)
        self.assertEqual(placed("OneMind"), (0, 0, ["Maximize"]))      # the page itself still fills the screen
        self.assertEqual(placed("OneMind panel"), (0, 0, ["Maximize"]))  # rules look once, when a window opens with its address

    def test_the_terminal_shell_shows_the_cli_sign_in_until_signed_in(self):
        shell = LAYER / "usr/lib/onemind/onemind-shell"
        self.assertTrue(os.access(shell, os.X_OK))
        with tempfile.TemporaryDirectory() as home:
            env = {"HOME": home, "PATH": "/usr/bin:/bin"}
            out = subprocess.run([str(shell)], env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
            self.assertIn("onemind login --hub http://127.0.0.1:8080", out.stdout)
            creds = Path(home) / ".config/onemind/credentials.yaml"
            creds.parent.mkdir(parents=True)
            creds.write_text("schema: x\n")
            out = subprocess.run([str(shell)], env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
            self.assertNotIn("onemind login", out.stdout)
        # The password-free screen account keeps its CLI credential only for the session.
        text = shell.read_text()
        self.assertIn('ONEMIND_CONFIG=$XDG_RUNTIME_DIR/onemind/config.yaml', text)


class OpensFiles(unittest.TestCase):
    """WO-119: a double-click opens the file in a program of the box, and never runs a text. The image build asks GIO
    itself about every type (post-install.sh), and F87 asks it on a booted desktop."""
    APPS = LAYER / "usr/local/share/applications"
    PICTURES, BROWSER, MEDIA = "org.xfce.ristretto.desktop", "chromium.desktop", "mpv.desktop"
    EDITOR, NO_OFFICE = "org.xfce.mousepad.desktop", "onemind-no-office.desktop"
    WRITER, CALC, IMPRESS = (f"org.libreoffice.LibreOffice.{part}.desktop" for part in ("writer", "calc", "impress"))
    OOXML, ODF = "application/vnd.openxmlformats-officedocument.", "application/vnd.oasis.opendocument."
    # Every kind of the order, under the name Debian 13's shared-mime-info gives it.
    WANT = {
        PICTURES: ("image/png", "image/jpeg", "image/gif", "image/webp", "image/bmp", "image/tiff", "image/heif",
                   "image/avif", "image/svg+xml"),
        BROWSER: ("application/pdf", "text/html", "application/xhtml+xml"),
        MEDIA: ("audio/mpeg", "audio/mp4", "audio/ogg", "audio/x-vorbis+ogg", "audio/x-opus+ogg", "audio/flac",
                "audio/vnd.wave", "video/mp4", "video/quicktime", "video/x-matroska", "video/webm", "video/vnd.avi"),
        EDITOR: ("text/plain", "text/csv", "text/markdown", "text/x-log", "application/json", "application/xml",
                 "application/yaml", "application/x-shellscript", "text/x-python", "text/x-python3", "application/x-desktop"),
        WRITER: ("application/msword", OOXML + "wordprocessingml.document", ODF + "text"),
        CALC: ("application/vnd.ms-excel", OOXML + "spreadsheetml.sheet", ODF + "spreadsheet"),
        IMPRESS: ("application/vnd.ms-powerpoint", OOXML + "presentationml.presentation", ODF + "presentation"),
    }

    def entry(self, name):
        parser = configparser.ConfigParser(interpolation=None)
        parser.optionxform = str
        self.assertEqual(parser.read(self.APPS / name), [str(self.APPS / name)], f"{name} is not on the image")
        return parser["Desktop Entry"]

    def claims(self, name):
        return [t for t in self.entry(name).get("MimeType", "").split(";") if t]

    def defaults(self):
        parser = configparser.ConfigParser(interpolation=None, delimiters=("=",))
        parser.read(LAYER / "etc/xdg/mimeapps.list")
        return dict(parser["Default Applications"])

    def packages(self, board="x86_64-efi"):
        lines = (ROOT / f"os/boards/{board}/packages-debian.txt").read_text().splitlines()
        return {word for line in lines for word in line.split("#", 1)[0].split()}

    def test_every_kind_of_file_has_a_program_whose_entry_exists(self):
        defaults = self.defaults()
        for name, types in self.WANT.items():
            for mime in types:
                with self.subTest(type=mime):
                    self.assertEqual(defaults.get(mime), name)
                    if name.startswith("org.libreoffice."):     # not on the image: the message answers until it is
                        self.assertIn(mime, self.claims(self.NO_OFFICE))
        # And the other way round: no type is given to a program the image does not have.
        packaged = {"thunar.desktop": "thunar"}
        for mime, name in defaults.items():
            with self.subTest(type=mime):
                if name in packaged:
                    self.assertIn(packaged[name], self.packages())
                elif not name.startswith("org.libreoffice."):
                    self.assertNotEqual(self.entry(name).get("Hidden"), "true")

    def test_f87_asks_the_booted_desktop_about_the_same_types(self):
        fb = runpy.run_path(str(ROOT / "test/qemu/firstboot.py"))
        defaults = self.defaults()
        for name, types in fb["F87_TYPES"].items():
            for mime in types:
                if name == "xarchiver.desktop":     # archives stay with the package's own entry
                    self.assertNotIn(mime, defaults)
                elif name == self.NO_OFFICE:
                    self.assertTrue(defaults[mime].startswith("org.libreoffice."), mime)
                else:
                    self.assertEqual(defaults[mime], name)

    def test_names_a_person_knows_and_one_editor_in_the_list(self):
        for name, shown in ((self.PICTURES, "Picture Viewer"), (self.EDITOR, "Text Editor"),
                            (self.MEDIA, "Media Player"), (self.BROWSER, "Web Browser")):
            entry = self.entry(name)
            self.assertEqual(entry["Name"], shown)
            self.assertNotIn("NoDisplay", entry)
        # The box's downloads are governed by the browser policy; the comment no longer names one folder.
        self.assertEqual(self.entry(self.BROWSER)["Comment"], "Browse the web and read PDF files")
        settings = self.entry("org.xfce.mousepad-settings.desktop")
        self.assertEqual((settings["Hidden"], settings["NoDisplay"]), ("true", "true"))
        self.assertEqual(self.entry(self.NO_OFFICE)["NoDisplay"], "true")

    def test_every_program_starts_through_the_launcher_that_is_shut_before_the_unlock(self):
        for name, program in ((self.PICTURES, "/usr/bin/ristretto %U"), (self.EDITOR, "/usr/bin/mousepad %U"),
                              (self.MEDIA, "/usr/bin/mpv --player-operation-mode=pseudo-gui -- %U")):
            self.assertEqual(self.entry(name)["Exec"], f"/usr/lib/onemind/onemind-desktop run {program}")
            self.assertEqual(self.entry(name)["Terminal"], "false")

    def test_a_text_opens_in_the_editor_and_never_runs(self):
        self.assertIn("text/plain", self.claims(self.EDITOR))
        # A playlist is a text that can point anywhere on the internet: the player does not claim one.
        self.assertFalse([t for t in self.claims(self.MEDIA) if "mpegurl" in t or "scpls" in t or "playlist" in t])
        self.assertTrue(all(t.startswith(("audio/", "video/")) or t == "application/ogg" for t in self.claims(self.MEDIA)))
        # Thunar runs a script on a double-click only when this setting says so; no one at the screen can change it.
        self.locked("thunar", ["misc-exec-shell-scripts-by-default"], "THUNAR_EXECUTE_SHELL_SCRIPT_NEVER")

    def test_the_picture_viewer_cannot_set_a_wallpaper(self):
        self.locked("ristretto", ["desktop", "type"], "none")

    def locked(self, channel, path, value):
        import xml.etree.ElementTree as ET
        node = ET.parse(LAYER / f"etc/xdg/xfce4/xfconf/xfce-perchannel-xml/{channel}.xml").getroot()
        self.assertEqual(node.get("name"), channel)
        for part in path:
            node = next(p for p in node.findall("property") if p.get("name") == part)
        self.assertEqual((node.get("type"), node.get("value")), ("string", value))
        # xfconf knows user names and @groups only; naming root refuses every other account.
        self.assertEqual(node.get("unlocked"), "root")

    def test_an_office_file_without_an_office_program_gives_one_message(self):
        script = LAYER / "usr/lib/onemind/onemind-no-office"
        self.assertTrue(os.access(script, os.X_OK))
        self.assertEqual(self.entry(self.NO_OFFICE)["Exec"], "/usr/lib/onemind/onemind-no-office %F")
        with tempfile.TemporaryDirectory() as tmp:
            said = Path(tmp) / "said"
            notify = Path(tmp) / "notify-send"
            notify.write_text(f'#!/bin/sh\nprintf "%s\\n" "$@" "--" >> "{said}"\n')
            notify.chmod(0o755)
            stand_in = Path(tmp) / "no-office"
            text = script.read_text()
            self.assertEqual(text.count("/usr/bin/notify-send"), 1)
            stand_in.write_text(text.replace("/usr/bin/notify-send", str(notify)))
            for files, kind in ((["/h/a letter.docx"], "Word"), (["/h/OLD.DOC"], "Word"), (["/h/sums.xlsx"], "Excel"),
                                (["/h/talk.ppt"], "PowerPoint"), (["/h/talk.odp"], "OpenDocument"),
                                (["/h/no ending"], "office"), ([], "office"),
                                (["/h/$(touch x).docx", "/h/b.xlsx"], "Word")):
                with self.subTest(files=files):
                    said.unlink(missing_ok=True)
                    self.assertEqual(subprocess.run(["/bin/sh", str(stand_in), *files], cwd=tmp).returncode, 0)
                    self.assertEqual(said.read_text().splitlines(), [
                        "--app-name=OneMind", "--expire-time=10000", f"This box has no program for {kind} files yet.",
                        "LibreOffice opens them. An owner can add it under Desktop apps.", "--"])
            self.assertFalse((Path(tmp) / "x").exists())

    def test_a_song_shows_its_name_and_controls(self):
        conf = configparser.ConfigParser(interpolation=None, delimiters=("=",))
        conf.read(LAYER / "etc/mpv/mpv.conf")
        song = conf["song"]
        self.assertEqual(song["script-opts-append"], "osc-visibility=always")
        self.assertEqual(song["profile-restore"], "copy")       # a film after a song gets its own look back
        self.assertIn("albumart", song["profile-cond"])

    def test_the_programs_are_on_the_pc_only_and_the_build_checks_them(self):
        added = {"ristretto", "heif-gdk-pixbuf", "webp-pixbuf-loader", "mousepad", "mpv", "libnotify-bin"}
        self.assertLessEqual(added, self.packages())
        for board in (p.parent.name for p in (ROOT / "os/boards").glob("*/packages-debian.txt")):
            if board != "x86_64-efi":
                self.assertFalse(added & self.packages(board), board)
        self.assertLessEqual(added, set((ROOT / "os/update/licence-watch.txt").read_text().split()))
        post = (ROOT / "os/boards/x86_64-efi/post-install.sh").read_text()
        for name in (self.PICTURES, self.EDITOR, self.MEDIA, self.NO_OFFICE, "org.xfce.mousepad-settings.desktop"):
            self.assertIn(f"$own/{name}", post)
        for part in ("for type in heic avif webp tiff; do grep -q \"image/$type\"", "update-desktop-database $own",
                     "opens application/zip xarchiver.desktop", "/usr/share/mime/subclasses",
                     "mpv --show-profile=song"):
            self.assertIn(part, post)
        # The cache is made before anything asks GIO: without it GIO sees none of the MimeType lines above.
        self.assertLess(post.index("update-desktop-database $own"), post.index("opens \"$type\" \"$entry\""))


class NativeApps(unittest.TestCase):
    """Flatpak apps on the box's own screen (founder, 2026-12-06: "Flatpak should be working too")."""

    def setUp(self):
        with patch.object(sys, "path", [str(KIOSK), *sys.path]):
            self.launcher = runpy.run_path(str(LAUNCHER))

    def test_the_session_puts_the_flatpak_launchers_first_on_xdg_data_dirs(self):
        dirs = self.launcher["data_dirs"]
        self.assertEqual(dirs(None), "/data/onemind/flatpak/exports/share:/usr/local/share:/usr/share")
        self.assertEqual(dirs("/opt/x:/data/onemind/flatpak/exports/share:/usr/share"),
                         "/data/onemind/flatpak/exports/share:/opt/x:/usr/share")
        conf = (LAYERS / "onemind/etc/flatpak/installations.d/onemind.conf").read_text()
        self.assertIn("Path=/data/onemind/flatpak", conf)   # the exports folder is that installation's
        main = self.launcher["main"]
        with tempfile.TemporaryDirectory() as runtime:
            seen = {}

            def launch(argv, *, env, check):
                seen.update(env)
                return type("ProcessResult", (), {"returncode": 0})()

            with (patch.object(sys, "argv", [str(LAUNCHER)]),
                  patch.dict(os.environ, XDG_RUNTIME_DIR=runtime, HOME="/nonexistent"),
                  patch("os.geteuid", return_value=965),
                  patch("subprocess.run", side_effect=launch)):
                self.assertEqual(main(), 0)
        self.assertTrue(seen["XDG_DATA_DIRS"].startswith("/data/onemind/flatpak/exports/share:"))
        self.assertIn("/usr/share", seen["XDG_DATA_DIRS"].split(":"))

    def test_launcher_apps_start_from_the_user_manager_with_the_approved_sandbox(self):
        fuzzel = (LAYER / "etc/xdg/fuzzel/fuzzel.ini").read_text().splitlines()
        self.assertIn("launch-prefix=/usr/lib/onemind/onemind-desktop run", fuzzel)
        seen = []

        def run(argv, *, env, check, timeout):
            seen.append(argv)
            return type("ProcessResult", (), {"returncode": 0})()

        exported = ["/usr/bin/flatpak", "run", "--branch=stable", "--arch=x86_64", "--command=obsidian", "md.obsidian.Obsidian"]
        with tempfile.TemporaryDirectory(prefix="onemind-desktop-") as tmp:
            ready = Path(tmp) / "screen-ready"   # an owner unlocked the screen (issue #2330)
            ready.write_text("locked\n")
            with (patch.object(sys, "argv", [str(LAUNCHER), "run", *exported]),
                  patch.dict(os.environ, WAYLAND_DISPLAY="wayland-0", ONEMIND_SCREEN_READY=str(ready),
                             XDG_DATA_DIRS="/data/onemind/flatpak/exports/share:/usr/share"),
                  patch("os.geteuid", return_value=965), patch("subprocess.run", side_effect=run),
                  patch.dict(self.launcher["main"].__globals__, launch_seat=Mock(return_value=LIVE_SEAT))):
                self.assertEqual(self.launcher["main"](), 0)
        argv = seen[0]
        self.assertEqual(argv[:2], ["/usr/bin/systemd-run", "--user"])
        self.assertEqual(argv[argv.index("--") + 1:], exported)
        # Per-user overrides cannot widen the owner-approved sandbox: they would live in this read-only empty folder.
        self.assertIn("--setenv=FLATPAK_USER_DIR=/usr/share/onemind-flatpak-user", argv)
        self.assertTrue((LAYER / "usr/share/onemind-flatpak-user").is_dir())
        self.assertIn("--setenv=WAYLAND_DISPLAY=wayland-0", argv)

    def test_an_app_is_opened_by_its_flatpak_id_only(self):
        cmd = self.launcher["flatpak_command"]
        self.assertEqual(cmd("md.obsidian.Obsidian"), ["/usr/bin/flatpak", "run", "md.obsidian.Obsidian"])
        for bad in ("", "--user", "a.b", "md.obsidian.Obsidian --command=sh", "../x.y.z"):
            with self.assertRaises(SystemExit):
                cmd(bad)

    def test_an_approved_launch_request_opens_once_and_only_while_fresh(self):
        read = self.launcher["read_launch_request"]
        with tempfile.TemporaryDirectory() as tmp:
            req, state = Path(tmp) / "screen-launch", Path(tmp) / "last"
            req.write_text(f"md.obsidian.Obsidian\t1700000000000000042\t{GENERATION}\n")
            now = req.stat().st_mtime
            owned_by_root = os.stat_result((*req.stat()[:4], 0, *req.stat()[5:]))
            with patch.object(Path, "stat", return_value=owned_by_root):
                self.assertEqual(read(req, state, now + 5), ("md.obsidian.Obsidian", "1700000000000000042", GENERATION))
                self.assertIsNone(read(req, state, now + 6))                    # the same nonce opens once
                req.write_text(f"md.obsidian.Obsidian\t1700000000000000043\t{GENERATION}\n")
                self.assertIsNone(read(req, state, now + 500))                  # an old request opens nothing
                for bad in (f"--user\t1700000000000000044\t{GENERATION}\n", "md.obsidian.Obsidian\n", f"a b.c.D\t1700000000000000045\t{GENERATION}\n",
                            f"md.obsidian.Obsidian\t-1\t{GENERATION}\n"):
                    req.write_text(bad)
                    self.assertIsNone(read(req, state, now + 5), bad)
                req.write_text(f"org.gimp.GIMP\t1700000000000000050\t{GENERATION}\n")
                self.assertEqual(read(req, state, now + 5), ("org.gimp.GIMP", "1700000000000000050", GENERATION))
            # A request the session itself could have written (not owned by root) is ignored.
            req.write_text(f"org.gimp.GIMP\t1700000000000000060\t{GENERATION}\n")
            if os.geteuid() != 0:
                self.assertIsNone(read(req, state, req.stat().st_mtime + 1))
            self.assertIsNone(read(Path(tmp) / "missing", state, now))

    def test_the_path_unit_watches_the_request_and_the_session_starts_it(self):
        path = configparser.ConfigParser()
        path.read(LAYER / "usr/lib/systemd/user/onemind-desktop-launch.path")
        self.assertEqual(path["Path"]["PathChanged"], "/data/onemind/desktop-session/screen-launch")
        self.assertEqual(path["Unit"]["ConditionUser"], "onemind-kiosk")
        service = configparser.ConfigParser()
        service.read(LAYER / "usr/lib/systemd/user/onemind-desktop-launch.service")
        self.assertEqual(service["Service"]["ExecStart"], "/usr/lib/onemind/onemind-desktop launch-request")
        self.assertEqual(service["Service"]["Type"], "oneshot")
        autostart = (LAYER / "etc/xdg/onemind-labwc/autostart").read_text()
        self.assertIn("systemctl --user start onemind-desktop-launch.path", autostart)
        self.assertIn("XDG_DATA_DIRS", autostart.split("dbus-update-activation-environment", 1)[1].splitlines()[0])
        tmpfiles = (LAYERS / "onemind/usr/lib/tmpfiles.d/onemind-flatpak.conf").read_text()
        self.assertIn("d /data/onemind/desktop-session 0755 root root -", tmpfiles.splitlines())   # readable, not writable
        go = (ROOT / "internal/flatpak/flatpak.go").read_text()
        self.assertIn('ScreenLaunch = "screen-launch"', go)



class BoxMenus(unittest.TestCase):
    """WO-87: the two menus labwc draws itself, on a program's title bar and on the bare desktop, are OneMind's own.
    labwc 0.8.3 puts its built-in menu, with Reconfigure and Exit, wherever menu.xml is missing, broken or empty."""

    FOLDER = LAYER / "etc/xdg/onemind-labwc"
    DESKTOP = "/usr/lib/onemind/onemind-desktop "

    def menus(self):
        # labwc joins the file's lines without a space before it parses them (menu.c parse_stream), so do the same.
        root = ElementTree.fromstring((self.FOLDER / "menu.xml").read_text().replace("\n", ""))
        self.assertEqual(root.tag, "openbox_menu")
        self.assertEqual([(e.tag, e.attrib) for e in root], [("menu", {"id": "client-menu"}), ("menu", {"id": "root-menu"})])
        return root

    def test_both_menus_hold_exactly_the_plain_entries(self):
        # The whole tree is compared: one more entry, action, submenu or attribute fails here.
        def tree(e):
            # labwc reads an action's attributes in the order they are written: its name has to come first.
            return e.tag, list(e.attrib.items()), [tree(c) for c in e]

        def item(label, name, **more):
            return "item", [("label", label)], [("action", [("name", name), *more.items()], [])]

        title_bar, desktop = self.menus()
        self.assertEqual([tree(e) for e in title_bar], [
            item("Maximise or restore", "ToggleMaximize"),
            item("Minimise", "Iconify"),
            item("Left half", "SnapToEdge", direction="left"),
            item("Right half", "SnapToEdge", direction="right"),
            item("Close window", "Close"),
        ])
        self.assertEqual([tree(e) for e in desktop], [
            item("Open OneMind", "Execute", command=self.DESKTOP + "dashboard"),
            item("Programs", "Execute", command=self.DESKTOP + "launcher"),
            # labwc fills this one itself. Without a label it would leave the entry out (labwc-menu(5)).
            ("menu", [("id", "client-list-combined-menu"), ("label", "Open windows")], []),
        ])

    def test_nothing_in_them_ends_the_session_or_goes_past_the_launcher(self):
        elements = list(self.menus().iter())
        actions = {e.get("name") for e in elements if e.tag == "action"}
        self.assertEqual(actions & {"Exit", "Reconfigure", "Kill", "Debug", "ToggleDecorations"}, set())
        for e in elements:
            self.assertNotIn("execute", {e.tag.lower(), *(k.lower() for k in e.attrib)})   # no menu made by a program
            if "command" in e.attrib:
                self.assertTrue(e.get("command").startswith(self.DESKTOP), e.get("command"))

    def test_the_programs_entry_opens_nothing_until_the_screen_is_unlocked(self):
        with patch.object(sys, "path", [str(KIOSK), *sys.path]):
            launcher = runpy.run_path(str(LAUNCHER))
        command = next(e[0].get("command") for e in self.menus().iter("item") if e.get("label") == "Programs")
        with tempfile.TemporaryDirectory(prefix="onemind-desktop-") as tmp:
            ready = Path(tmp) / "screen-ready"
            with (patch.object(sys, "argv", command.split()), patch("os.geteuid", return_value=965),
                  patch.dict(os.environ, ONEMIND_SCREEN_READY=str(ready)),
                  patch("os.execv", side_effect=SystemExit(0)) as execv,
                  patch("subprocess.run", return_value=Mock(returncode=0)) as run,
                  patch.dict(launcher["main"].__globals__, launch_seat=Mock(return_value=LIVE_SEAT))):
                with self.assertRaises(SystemExit) as refused:
                    launcher["main"]()
                self.assertEqual(refused.exception.code, launcher["NOT_READY"])
                execv.assert_not_called()
                ready.write_text("locked\n")
                self.assertEqual(launcher["main"](), 0)
                self.assertEqual(run.call_args_list[0].args[0][-2:], ["--", "/usr/bin/fuzzel"])

    def test_they_have_their_own_fixed_colours(self):
        lines = [line for line in (self.FOLDER / "themerc-override").read_text().splitlines()
                 if line and not line.startswith("#")]
        theme = dict(line.split(": ") for line in lines)
        self.assertEqual(len(theme), len(lines))
        self.assertTrue(all(key.startswith("menu.") and key.endswith(".color") for key in theme), theme)
        self.assertEqual(theme, {"menu.border.color": "#2d464f", "menu.items.bg.color": "#132229", "menu.items.text.color": "#eaf5f3",
                                 "menu.items.active.bg.color": "#27434c", "menu.items.active.text.color": "#eaf5f3",
                                 "menu.separator.color": "#2d464f", "menu.title.bg.color": "#1d333b", "menu.title.text.color": "#eaf5f3"})


class OwnPrograms(unittest.TestCase):
    """WO-75: OneMind's page on this screen asks for the box's browser, terminal or files. The gateway leaves a note;
    this side opens something only for a note that is the gateway's own, fresh, new and one of three words."""

    NOW = 1_700_000_000

    def setUp(self):
        with patch.object(sys, "path", [str(KIOSK), *sys.path]):
            self.launcher = runpy.run_path(str(LAUNCHER))
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.request, self.state, self.answer = (self.dir / n for n in ("program-request", "seen", "answer"))
        self.hub_uid = os.getuid()   # the account "onemind" is, in these tests, whoever runs them
        lookup = patch("pwd.getpwnam", side_effect=lambda name: self.assertEqual(name, "onemind") or type(
            "Entry", (), {"pw_uid": self.hub_uid})())
        lookup.start()
        self.addCleanup(lookup.stop)

    def note(self, name="browser", age=0, number="1000000000000000001", text=None):
        self.request.write_text(f"{name}\t{self.NOW - age}\t{number}\t{GENERATION}\n" if text is None else text)

    def read(self):
        return self.launcher["read_program_request"](self.request, self.state, self.NOW + 0.5)

    def test_each_name_is_taken_once(self):
        for i, name in enumerate(("browser", "terminal", "files")):
            self.note(name, number=str(10**18 + i))
            self.assertEqual(self.read(), (name, str(10**18 + i), GENERATION))
            self.assertIsNone(self.read(), "the same number twice")
        self.note("browser", number=str(10**18))
        self.assertIsNone(self.read(), "an earlier number again")

    def test_a_file_of_another_account_opens_nothing(self):
        self.note()
        self.hub_uid += 1
        self.assertIsNone(self.read())
        self.hub_uid -= 1
        self.assertIsNotNone(self.read())   # the same file, once it is the gateway's

    def test_a_box_without_the_gateways_account_opens_nothing(self):
        self.note()
        with patch("pwd.getpwnam", side_effect=KeyError("onemind")):
            self.assertIsNone(self.read())

    def test_an_old_note_and_one_from_the_future_open_nothing(self):
        for age in (11, 3600, -60):
            self.note(age=age)
            self.assertIsNone(self.read(), age)
        self.note(age=9)
        self.assertIsNotNone(self.read())

    def test_a_link_a_pipe_and_a_missing_note_open_nothing(self):
        self.assertIsNone(self.read())
        real = self.dir / "real"
        real.write_text(f"browser\t{self.NOW}\t5\t{GENERATION}\n")
        self.request.symlink_to(real)
        self.assertIsNone(self.read())
        self.request.unlink()
        os.mkfifo(self.request)
        self.assertIsNone(self.read())      # and it does not wait for a writer

    def test_anything_but_one_of_the_three_words_opens_nothing(self):
        t, n = self.NOW, 10**18
        for text in (f"shell\t{t}\t{n}\t{GENERATION}\n", f"browser files\t{t}\t{n}\t{GENERATION}\n",
                     f"../terminal\t{t}\t{n}\t{GENERATION}\n", f"files/etc\t{t}\t{n}\t{GENERATION}\n",
                     f"Browser\t{t}\t{n}\t{GENERATION}\n", f"--version\t{t}\t{n}\t{GENERATION}\n",
                     f"\t{t}\t{n}\t{GENERATION}\n", f"browser\t{t}\n", f"browser\t{t}\t{n}",
                     f"browser\t{t}\t{n}\n", f"browser\t{t}\t{n}\t{GENERATION}\nterminal\t{t}\t{n + 1}\t{GENERATION}\n",
                     f"browser\t{t}\t{n}\thttps://example.org\n", f"browser\t{t}\t-1\t{GENERATION}\n",
                     f"browser\tnow\t{n}\t{GENERATION}\n", f"browser\t{t}\t\u0661\t{GENERATION}\n", "browser" * 40, ""):
            self.note(text=text)
            self.assertIsNone(self.read(), text)
        self.assertFalse(self.state.exists())

    def test_nothing_opens_when_the_number_cannot_be_kept(self):
        self.note()
        self.state.mkdir()
        self.assertIsNone(self.read())

    def test_nothing_opens_when_the_number_can_be_read_but_not_written(self):
        self.note()
        self.state.write_text("7\n")
        with patch.object(Path, "write_text", side_effect=PermissionError):
            self.assertIsNone(self.read())
        self.assertIsNotNone(self.read())

    def test_only_the_last_numbers_are_kept(self):
        self.state.write_text("".join(f"{i}\n" for i in range(200)))
        self.note()
        self.assertIsNotNone(self.read())
        self.assertEqual(len(self.state.read_text().split()), self.launcher["NUMBERS_KEPT"])

    # ---- opening ------------------------------------------------------------------------------------------------

    def press(self, name="browser", window=(), alive=True, start=0, number="1000000000000000001", seats=None):
        """Run one note. Each window result covers one focus/find operation across the app's IDs."""
        ran, window = [], list(window)
        code = self.launcher["program_request"].__globals__
        ids = (code["WINDOWS"] | code["NATIVE_WINDOWS"])[name]
        found = False

        def run(argv, *, env, check, timeout=None, stdout=None, stderr=None):
            nonlocal found
            ran.append(argv)
            if argv[0] == "/usr/bin/wlrctl":
                if argv[-1] == f"app_id:{ids[0]}":
                    found = bool(window and window.pop(0))
                result = 0 if found else 1
            else:
                result = start if argv[0] == "/usr/bin/systemd-run" else 0 if alive else 3
            return type("ProcessResult", (), {"returncode": result})()

        self.note(name, number=number)
        directory = self.dir / "onemind-desktop-fixture"
        directory.mkdir(mode=0o700, exist_ok=True)
        ready = directory / "screen-ready"
        ready.write_text("locked\n")
        seat = Mock(return_value=LIVE_SEAT, side_effect=seats)
        with (patch("subprocess.run", side_effect=run), patch("time.time", return_value=self.NOW),
              patch.dict(code, PROGRAM_WINDOW_S=0.15, launch_seat=seat)):
            self.assertEqual(self.launcher["program_request"]({"HOME": "/srv/x", "XDG_RUNTIME_DIR": str(self.dir),
                                                               "ONEMIND_SCREEN_READY": str(ready)},
                                                              self.request, str(self.answer)), 0)
        return ran, self.answer.read_text() if self.answer.exists() else None

    def test_held_notes_cannot_cross_a_seat_change_or_unreachable_second_check(self):
        for i, checks in enumerate((
            [dict(LIVE_SEAT, launch_generation="b" * 32)],
            [dict(LIVE_SEAT, launch_generation="c" * 32)],  # same person, new cookie
            [LIVE_SEAT, None],
            [{"state": "locked"}],
            [{"state": "waiting"}],
        )):
            number = str(10**18 + i)
            executed, answer = self.press(number=number, seats=checks)
            self.assertEqual(executed, [])
            self.assertEqual(answer, f"{number} failed\n")

    def test_same_session_after_unlock_can_open_a_still_fresh_note(self):
        number = str(10**18 + 7)
        executed, answer = self.press(number=number, window=[True], seats=[LIVE_SEAT, LIVE_SEAT])
        self.assertEqual(executed, [["/usr/bin/wlrctl", "toplevel", "focus", "app_id:chromium"]])
        self.assertEqual(answer, f"{number} front\n")

    def test_an_open_program_comes_to_the_front_and_is_not_started_again(self):
        ran, said = self.press("terminal", window=[True])
        self.assertEqual(ran, [["/usr/bin/wlrctl", "toplevel", "focus", "app_id:foot"]])
        self.assertEqual(said, "1000000000000000001 front\n")
        self.assertEqual(self.answer.stat().st_mode & 0o777, 0o644)   # the gateway is another account

    def test_a_program_that_is_not_open_is_started_with_its_fixed_command(self):
        for i, (name, last) in enumerate((("browser", "--"), ("terminal", "--config=/etc/xdg/onemind-foot/foot.ini"), ("files", "--"))):
            number = str(10**18 + i)
            ran, said = self.press(name, window=[False, True], number=number)
            self.assertEqual(said, f"{number} opened\n")
            start = self.starts(ran)[0]
            self.assertEqual(start[0], "/usr/bin/systemd-run")
            self.assertEqual(start[-1], last)
            fixed = self.launcher["app_command"](name, [], Path("/srv/x"))
            self.assertEqual(start[-len(fixed):], fixed)
            self.assertFalse(any(number in part or str(self.NOW) in part for argv in ran for part in argv))   # nothing of the note

    def test_it_says_when_the_program_did_not_open(self):
        self.assertEqual(self.press(start=1)[1], "1000000000000000001 failed\n")                     # the user manager refused
        self.assertEqual(self.press(alive=False, number="2")[1], "2 failed\n")                        # it ended with no window
        self.assertEqual(self.press(alive=True, number="3")[1], "3 opened\n")                         # a slow first start

    def test_a_debian_entry_needs_an_image_approved_id_and_launches_without_arguments(self):
        self.note("desktop:unapproved")
        self.assertIsNone(self.read())
        ran, said = self.press("desktop:xarchiver", window=[False, True])
        start = self.starts(ran)[0]
        self.assertIn("--property=ExitType=cgroup", start)
        self.assertEqual(start[-3:], ["/usr/lib/onemind/onemind-native-apps", "open", "xarchiver"])
        self.assertEqual(said, "1000000000000000001 opened\n")

    def starts(self, ran):
        return [argv for argv in ran if argv[0] == "/usr/bin/systemd-run"]

    def test_a_second_press_while_it_is_still_starting_starts_nothing(self):
        # A slow first start: no window for longer than one press waits (four presses gave three browser windows).
        ran, said = self.press(number="1")
        self.assertEqual((len(self.starts(ran)), said), (1, "1 opened\n"))
        unit = next(a for a in self.starts(ran)[0] if a.startswith("--unit=")).removeprefix("--unit=")
        for number in ("2", "3"):
            ran, said = self.press(number=number)
            self.assertEqual((self.starts(ran), said), ([], f"{number} opened\n"))
            self.assertIn(["/usr/bin/systemctl", "--user", "--quiet", "is-active", unit], ran)   # the one it started
        ran, said = self.press(window=[False, False, True], number="4")                            # its window arrives
        self.assertEqual((self.starts(ran), said), ([], "4 opened\n"))
        self.assertEqual(self.press(window=[True], number="5")[1], "5 front\n")

    def test_a_press_after_that_start_has_ended_starts_it(self):
        self.press(number="1")
        ran, _ = self.press(alive=False, number="2")
        self.assertEqual(len(self.starts(ran)), 1)

    def test_a_program_that_is_starting_does_not_hold_up_another(self):
        self.press("browser", number="1")
        self.assertEqual(len(self.starts(self.press("terminal", number="2")[0])), 1)

    def test_a_program_that_showed_its_window_and_was_closed_starts_again_at_once(self):
        # Also when its process stays in the background without a window.
        self.press("files", window=[False, True], number="1")
        self.assertEqual(len(self.starts(self.press("files", number="2")[0])), 1)
        self.press("files", window=[True], number="3")       # in front after a slow start, then closed
        self.assertEqual(len(self.starts(self.press("files", number="4")[0])), 1)

    def test_a_start_is_waited_for_only_a_short_while(self):
        self.press(number="1")
        code = self.launcher["program_request"].__globals__
        with patch.dict(code, PROGRAM_START_S=0):
            self.assertEqual(len(self.starts(self.press(number="2")[0])), 1)

    def test_a_broken_note_of_a_start_is_not_used(self):
        for number, text in enumerate(("", "\n", "greetd.service\t0\n", "--all\t0\n", "onemind-program-files-0123456789abcdef.service\t0\n",
                                       "onemind-program-browser-0123456789abcdef.service\tsoon\n"), 1):
            (self.dir / "onemind-program-browser.start").write_text(text)
            ran, said = self.press(window=[False, True], number=str(number))
            self.assertEqual((len(self.starts(ran)), said), (1, f"{number} opened\n"), text)
            unit = next(arg.removeprefix("--unit=") for arg in self.starts(ran)[0] if arg.startswith("--unit="))
            checks = [argv for argv in ran if argv[0] == "/usr/bin/systemctl"]
            self.assertEqual(checks, [["/usr/bin/systemctl", "--user", "--quiet", "is-active", unit]], text)

    def test_the_gateway_can_read_the_answer_whatever_the_sessions_umask(self):
        before = os.umask(0o077)
        try:
            self.press(window=[True])
        finally:
            os.umask(before)
        self.assertEqual(self.answer.stat().st_mode & 0o777, 0o644)

    def test_onemind_itself_is_never_taken_for_the_browser(self):
        # On Wayland --class does not name an --app window: Chromium makes the name from the address and the profile
        # (seen on a real box: chrome-<host>__-Default). wlrctl compares whole names.
        # Every address the code opens the dashboard's window with, in the order of the list.
        opened = (self.launcher["start_url"](True), self.launcher["start_url"](False),
                  self.launcher["handoff"].FORM.as_uri() + "#private")     # what private_launch() returns
        windows = tuple(window_name(self.launcher["browser_args"](Path("/p"), kiosk=False, url=url)) for url in opened)
        self.assertEqual(windows, self.launcher["DASHBOARD_WINDOWS"])
        for url in (self.launcher["KIOSK_URL"], self.launcher["FALLBACK_URL"]):
            self.assertEqual(window_name(self.launcher["browser_args"](Path("/p"), kiosk=False, url=url)), windows[0])
        for window in windows:
            self.assertNotIn(window, [w for names in self.launcher["WINDOWS"].values() for w in names])
        desktop = (LAYER / "usr/local/share/applications/chromium.desktop").read_text()
        self.assertIn("StartupWMClass=chromium", desktop.splitlines())

    # ---- what the session offers --------------------------------------------------------------------------------

    def test_the_session_offers_only_what_is_installed(self):
        offer = self.dir / "programs"
        with patch("os.access", side_effect=lambda path, mode: path != "/usr/bin/thunar"):
            self.launcher["offer_programs"](str(offer))
        self.assertEqual(offer.read_text(), "browser\nterminal\n")
        self.assertEqual(offer.stat().st_mode & 0o777, 0o644)

    def test_the_offer_is_gone_before_and_after_every_desktop(self):
        offer, seen = self.dir / "programs", []
        offer.write_text("browser\n")

        def run(argv, *, env, check):
            seen.append(offer.exists())
            offer.write_text("browser\n")
            return type("ProcessResult", (), {"returncode": 0})()

        keep = self.launcher["keep_screen"]
        with patch.dict(keep.__globals__, PROGRAMS_OFFERED=str(offer), NATIVE_OFFERED=str(self.dir / "native-apps")):
            keep(["/usr/bin/labwc"], {}, run=run, clock=lambda: 0.0, ended=str(self.dir / "ended"))
        self.assertEqual((seen, offer.exists()), ([False], False))

    # ---- the two units and the two sides ------------------------------------------------------------------------

    def test_the_units_copy_the_approved_apps_pair_but_not_its_file(self):
        folder = LAYER / "usr/lib/systemd/user"
        path, service, approved = (configparser.ConfigParser() for _ in range(3))
        path.read(folder / "onemind-desktop-program.path")
        service.read(folder / "onemind-desktop-program.service")
        approved.read(folder / "onemind-desktop-launch.service")
        self.assertEqual(dict(path["Path"]), {"pathchanged": self.launcher["PROGRAM_REQUEST"], "unit": "onemind-desktop-program.service"})
        self.assertNotEqual(self.launcher["PROGRAM_REQUEST"], self.launcher["SCREEN_LAUNCH"])
        self.assertEqual({**service["Service"], "execstart": ""}, {**approved["Service"], "execstart": ""})   # the same sandbox
        self.assertEqual(service["Service"]["ExecStart"], "/usr/lib/onemind/onemind-desktop program-request")
        self.assertEqual(service["Unit"]["StartLimitIntervalSec"], "0")   # quick presses never shut the path unit
        for unit in (path, service):
            self.assertEqual(unit["Unit"]["ConditionUser"], "onemind-kiosk")

    def test_the_gateway_and_the_session_mean_the_same_files_and_words(self):
        hub = (ROOT / "core/onemind_core/screenprograms.py").read_text()
        for name, where in (("REQUEST", "PROGRAM_REQUEST"), ("OFFERED", "PROGRAMS_OFFERED"), ("ANSWER", "PROGRAM_ANSWER")):
            self.assertRegex(hub, rf'(?m)^{name} = "{Path(self.launcher[where]).name}"')
        self.assertIn(f"ProgramName = Literal[{', '.join(json.dumps(n) for n in self.launcher['WINDOWS'])}]", hub)
        apparmor = (LAYERS / "onemind/etc/apparmor.d/onemind-gateway").read_text()
        self.assertIn("/run/onemind-session/{programs,program-answer} r,", apparmor)   # read, never write
        self.assertIn("/run/onemind-session/native-apps r,", apparmor)
        display = (ROOT / "core/onemind_core/display.py").read_text()
        for folder in (Path(self.launcher["PROGRAM_REQUEST"]).parent, Path(self.launcher["PROGRAM_ANSWER"]).parent):
            self.assertIn(f'Path("{folder}")', display)

    def test_the_image_has_the_tool_that_brings_a_window_forward(self):
        words = re.sub(r"#.*", "", (ROOT / "os/boards/x86_64-efi/packages-debian.txt").read_text()).split()
        self.assertIn("wlrctl", words)
        self.assertIn("test -x /usr/bin/wlrctl", (ROOT / "os/boards/x86_64-efi/post-install.sh").read_text())
        self.assertIn("wlrctl", (ROOT / "os/update/licence-watch.txt").read_text().splitlines())


class StartsLocked(unittest.TestCase):
    """Issue #2330: before anyone signs in, nothing on the box's screen opens Files, a terminal, a browser or the
    launcher. The session starts locked (onemind-display boot-lock, swaylock) before the bar, the dashboard or any
    app, and the launchers stay shut until that lock is up."""

    def setUp(self):
        with patch.object(sys, "path", [str(KIOSK), *sys.path]):
            self.launcher = runpy.run_path(str(LAUNCHER))

    def main(self, argv, env):
        ran = []

        def run(cmd, *, env, check, timeout=None):
            ran.append(cmd)
            return type("ProcessResult", (), {"returncode": 0})()

        with (patch.object(sys, "argv", [str(LAUNCHER), *argv]), patch.dict(os.environ, env, clear=True),
              patch("os.geteuid", return_value=965), patch("subprocess.run", side_effect=run),
              patch("os.execv", side_effect=lambda path, args: ran.append(args)),
              patch("os.execve", side_effect=lambda path, args, env: ran.append(args))):
            try:
                code = self.launcher["main"]()
            except SystemExit as exc:
                code = exc.code
        return code, ran

    def test_no_launcher_opens_anything_until_the_screen_is_unlocked(self):
        with tempfile.TemporaryDirectory(prefix="onemind-desktop-") as tmp:
            ready = Path(tmp) / "screen-ready"
            env = {"WAYLAND_DISPLAY": "wayland-0", "HOME": tmp, "ONEMIND_SCREEN_READY": str(ready)}
            asks = (["files"], ["terminal"], ["browser"], ["browser", "https://example.org"], ["launcher"],
                    ["run", "/usr/bin/foot"], ["app", "md.obsidian.Obsidian"], ["launch-request"])
            for argv in asks:
                code, ran = self.main(argv, env)
                self.assertEqual((code, ran), (self.launcher["NOT_READY"], []), argv)
                # A session without the mark's address (not started by onemind-desktop) is shut too.
                code, ran = self.main(argv, {k: v for k, v in env.items() if k != "ONEMIND_SCREEN_READY"})
                self.assertEqual((code, ran), (self.launcher["NOT_READY"], []), argv)
            ready.write_text("locked\n")   # boot-lock wrote it: the lock is up (or nobody has a password yet)
            with patch.dict(self.launcher["main"].__globals__, launch_seat=Mock(return_value=LIVE_SEAT)):
                code, ran = self.main(["terminal"], env)
                self.assertEqual(code, 0)
                self.assertEqual(ran[0][0], "/usr/bin/systemd-run")
                code, ran = self.main(["launcher"], env)
                self.assertEqual(ran[0][-2:], ["--", "/usr/bin/fuzzel"])

    def test_every_compositor_start_begins_locked(self):
        with tempfile.TemporaryDirectory() as tmp:
            ready = Path(tmp) / "screen-ready"
            ready.write_text("locked\n")
            seen = []

            def run(argv, *, env, check):
                seen.append(ready.exists())
                ready.write_text("locked\n")   # this run's boot-lock
                return type("ProcessResult", (), {"returncode": 1})()

            with patch("sys.stderr"):
                self.launcher["keep_screen"](["/usr/bin/labwc"], {"ONEMIND_SCREEN_READY": str(ready)}, run=run,
                                             sleep=lambda s: None, clock=lambda: 0.0, rounds=2)
            self.assertEqual(seen, [False, False])   # a restarted labwc never inherits the last run's unlock

    def test_the_session_names_its_own_ready_mark(self):
        with tempfile.TemporaryDirectory() as runtime:
            seen = {}

            def run(argv, *, env, check):
                seen.update(env)
                return type("ProcessResult", (), {"returncode": 0})()

            with (patch.object(sys, "argv", [str(LAUNCHER)]),
                  patch.dict(os.environ, XDG_RUNTIME_DIR=runtime, HOME="/nonexistent"),
                  patch("os.geteuid", return_value=965), patch("subprocess.run", side_effect=run)):
                self.assertEqual(self.launcher["main"](), 0)
        mark = Path(seen["ONEMIND_SCREEN_READY"])
        self.assertEqual(mark.name, "screen-ready")
        self.assertTrue(mark.parent.name.startswith("onemind-desktop-"))
        self.assertEqual(mark.parent.parent, Path(runtime))   # the session's own folder, removed when it ends

    def test_autostart_locks_before_the_bar_the_dashboard_and_any_app(self):
        lines = [line for line in (LAYER / "etc/xdg/onemind-labwc/autostart").read_text().splitlines()
                 if line.strip() and not line.startswith("#")]
        # The lock is the very first thing the session runs: it does not wait for the gateway.
        self.assertEqual(lines[0], "/usr/lib/onemind/onemind-display boot-lock || { /usr/bin/labwc --exit; exit 0; }")
        self.assertEqual(lines[1], "/usr/lib/onemind/onemind-display boot-open &")
        for later in ("/usr/lib/onemind/onemind-panel", "/usr/bin/mako", "onemind-desktop dashboard", "onemind-lisgd",
                      "onemind-desktop-launch.path"):
            self.assertTrue(any(later in line for line in lines[2:]), later)
        # Approved launches (the user manager) see the ready mark too.
        self.assertIn("ONEMIND_SCREEN_READY", next(line for line in lines if "dbus-update-activation-environment" in line))
        # Every key binding goes through the gated launcher, and none of those works at the lock. One opens the window manager's
        # own menu of the window in front (the bar's item for a program). The only two others are
        # the brightness keys (WO-71): one fixed command each, and the only ones that work at the lock. The whole keyboard
        # part is compared, so another binding, a second or nested command, or another attribute fails here.
        rc = ElementTree.parse(LAYER / "etc/xdg/onemind-labwc/rc.xml").getroot()
        bindings = [({"key": key}, "/usr/lib/onemind/onemind-desktop " + a) for key, a in (
            ("W-space", "launcher"), ("W-e", "files"), ("W-Return", "terminal"), ("W-b", "browser"))]
        bindings += [({"key": key, "allowWhenLocked": "yes"}, "/usr/lib/onemind/onemind-display " + a) for key, a in (
            ("XF86MonBrightnessUp", "brightness-up"), ("XF86MonBrightnessDown", "brightness-down"))]

        def tree(e):
            return e.tag, e.attrib, (e.text or "").strip(), [tree(c) for c in e]
        self.assertEqual([tree(k) for k in rc.iter() if k.tag.lower() == "keyboard"], [("keyboard", {}, "", [
            ("default", {}, "", []),
            *(("keybind", at, "", [("action", {"name": "Execute", "command": c}, "", [])]) for at, c in bindings[:4]),
            ("keybind", {"key": "C-A-space"}, "", [("action", {"name": "ShowMenu", "menu": "client-menu", "atCursor": "yes"}, "", [])]),
            *(("keybind", at, "", [("action", {"name": "Execute", "command": c}, "", [])]) for at, c in bindings[4:])])])
        everything = [w.lower() for e in rc.iter() for w in (e.tag, *e.attrib, *e.attrib.values())]
        self.assertEqual([everything.count(w) for w in ("keybind", "execute", "command", "allowwhenlocked")], [7, 6, 6, 2])


class DesktopPanel(unittest.TestCase):
    PAD = "N: input/event1\nE: ID_INPUT=1\nE: ID_INPUT_TOUCHPAD=1\n"
    TOUCH = "N: input/event2\nE: ID_INPUT=1\nE: ID_INPUT_TOUCHSCREEN=1\n"

    def setUp(self):
        self.panel = runpy.run_path(str(LAYER / "usr/lib/onemind/onemind-panel"))

    def test_only_a_device_named_a_touch_screen_keeps_the_bar(self):
        touchscreen = self.panel["touchscreen"]
        self.assertFalse(touchscreen(self.PAD))
        self.assertTrue(touchscreen(self.TOUCH))
        self.assertTrue(touchscreen(self.PAD + "\n" + self.TOUCH))
        self.assertFalse(touchscreen("N: input/event1\nE: ID_INPUT=1\n"))
        self.assertFalse(touchscreen(""))

    @staticmethod
    def unknown(ev, kind=""):
        """A device without a kind, as `udevadm info --export-db` prints it: the parent input record, then its event node."""
        at = "/devices/platform/pcspkr/input/input9"
        parent = "" if ev is None else f'P: {at}\nM: input9\nE: PRODUCT=10/1f/1/100\nE: NAME="PC Speaker"\n{ev}E: ID_INPUT=1\n\n'
        return f"{parent}P: {at}/event9\nM: event9\nN: input/event9\nE: DEVNAME=/dev/input/event9\nE: ID_INPUT=1\n{kind}\n"

    def test_a_device_without_a_kind_never_brings_the_bar_back(self):
        touchscreen = self.panel["touchscreen"]
        for ev in ("E: EV=40001\n", "E: EV=b\n", "E: EV=1b\n", "E: EV=8\n", "", "E: EV=\n", "E: EV=what\n", None):
            self.assertFalse(touchscreen(self.unknown(ev) + self.PAD), ev)
        # A touch screen always keeps it, whatever its parent says.
        self.assertTrue(touchscreen(self.unknown("E: EV=40001\n", "E: ID_INPUT_TOUCHSCREEN=1\n")))
        self.assertTrue(touchscreen(self.unknown("E: EV=40001\n") + self.TOUCH))

    @staticmethod
    def matches(command, app_id, title, active, minimized=False):
        """wlrctl 0.2.2's is_matched(): whole names; one of the app_id:, one of the title:, and every state:. It never sees
        that a window is maximized (the protocol's number for it is 0), so unmaximized is true of every window."""
        asked = {"app_id": [], "title": [], "state": []}
        for word in command[3:]:
            key, _, value = word.partition(":")
            asked[key].append(value)
        real = {"active": active, "inactive": not active, "minimized": minimized, "unminimized": not minimized,
                "maximized": False, "unmaximized": True}
        return app_id in asked["app_id"] and title in asked["title"] and all(real[state] for state in asked["state"])

    def test_the_bar_goes_only_when_the_dashboard_itself_is_there(self):
        commands, names = self.panel["watch_commands"], self.panel["dashboard_window"]()
        lists = self.launcher_names()
        self.assertEqual(names, ["app_id:" + name for name in lists])
        [shown], hidden = commands(names, False), commands(names, True)
        self.assertEqual([command[2] for command in (shown, *hidden)], ["waitfor", "waitfor", "waitfor", "wait"])
        starting = re.search("<title>(.*)</title>", (LAYERS / "onemind/usr/share/onemind/screen/starting.html").read_text())[1]
        form = re.search("<title>(.*)</title>", (LAYER / "usr/lib/onemind/onemind_screen_handoff.py").read_text())[1]
        board = re.search("<title>(.*)</title>", (ROOT / "dashboard/index.html").read_text())[1]
        for name in lists:
            for before in (starting, form):
                self.assertFalse(self.matches(shown, name, before, True), (name, before))      # the bar stays
                self.assertTrue(any(self.matches(c, name, before, True) for c in hidden))      # and comes back
            self.assertTrue(self.matches(shown, name, board, True), name)     # the page moved on: only the title changed
            self.assertFalse(any(self.matches(c, name, board, True) for c in hidden[:2]), name)     # it waits, without a spin
            self.assertTrue(self.matches(shown, name, board, False), name)    # another program in front changes nothing
            self.assertFalse(any(self.matches(c, name, board, False) for c in hidden[:2]), name)
            self.assertFalse(self.matches(shown, name, board, False, minimized=True))
            self.assertTrue(any(self.matches(c, name, board, False, minimized=True) for c in hidden[:2]), name)
        for other in ("chrome-localhost__app-Default", "chrome-example.org__-Default", "chromium"):    # an installed web app
            self.assertFalse(any(self.matches(c, other, board, True) for c in (shown, *hidden)), other)

    def follow(self, find, change, touch=lambda: False, popen=None):
        """follow_desktop() itself with stand-ins for its helpers; the session ends when change() returns None. What
        happened, in order: "shown" and "away" for each start of Waybar, and each pause in seconds."""
        happened, over, listening = [], [False], self.panel["follow_desktop"]
        shown, away = self.panel["BAR_SHOWN"], self.panel["BAR_AWAY"]
        self.children = []

        def start(argv, **_):
            if popen:
                popen(argv)
            if argv in (shown, away):
                happened.append("shown" if argv == shown else "away")
            child = Mock(argv=argv)
            child.poll.return_value = None
            self.children.append(child)
            return child

        def watch(_session, bar, monitor, commands, longest=None):
            result = change(bar, monitor, commands, longest)
            over[0] = result is None
            return result or "fault"

        def rest(_session, wait=0):
            if wait and not over[0]:
                happened.append(wait)
            return over[0]

        with (patch.dict(listening.__globals__, {"watch_change": watch, "has_touchscreen": touch, "session_over": rest}),
              patch("subprocess.Popen", side_effect=start), patch("subprocess.run", side_effect=find)):
            listening(Mock())
        return happened

    @staticmethod
    def answer(found):
        return Mock(returncode=0 if found else 1, stderr=b"")

    def test_the_bar_hides_and_comes_back_for_each_name(self):
        """follow_desktop() itself, with every wlrctl command answered as the real program would answer it."""
        for name in self.launcher_names():
            steps, asked = [False, True, False], []     # there, then minimized, then there again; then the session ends

            def find(argv, **_):
                asked.append(argv)
                return self.answer(self.matches(argv, name, "OneMind", not steps[0], steps[0]))

            def change(_bar, _monitor, commands, _longest):
                asked.extend(commands)
                self.assertFalse(any(self.matches(c, name, "OneMind", not steps[0], steps[0]) for c in commands if c[2] == "waitfor"))
                steps.pop(0)
                if not steps:
                    return None
                self.assertTrue(any(self.matches(c, name, "OneMind", not steps[0], steps[0]) for c in commands if c[2] == "waitfor"))
                return "windows"

            self.assertEqual(self.follow(find, change), ["away", "shown", "away"], name)
            self.assertEqual(steps, [])
            self.assertFalse([word for argv in asked for word in argv if "maximized" in word])

    def test_two_dashboard_windows_cost_one_look_a_second(self):
        name, order = self.launcher_names()[0], []
        windows, looks = [False, True], 5     # one there, one minimized; only the first look changes the bar

        def find(argv, **_):
            if "title:OneMind" in argv:     # a look may ask a second question: is a page before the dashboard in front?
                order.append("look")
            return self.answer(any(self.matches(argv, name, "OneMind", not down, down) for down in windows))

        def change(_bar, _monitor, commands, _longest):
            # The minimized window matches a command of the hidden bar as soon as it starts.
            self.assertTrue(any(self.matches(c, name, "OneMind", not down, down) for down in windows for c in commands[:2]))
            order.append("watch")
            return "windows" if order.count("look") < looks else None

        self.assertEqual(self.follow(find, change), ["away"] + [1] * (looks - 1))
        self.assertEqual(order, ["look", "watch"] * looks)

    def bar_after(self, *looks, still=True):
        """follow_desktop() through one picture of the desktop after another, windows as (name, title, active, minimized).
        Every command is answered as wlrctl 0.2.2 does. How Waybar was started after each picture; None: no watch ended,
        so the panel did not even look. still=False: a second window makes it look once a second."""
        starts, at = [[]], [0]

        def match(argv):
            return [window[0] for window in looks[at[0]] if self.matches(argv, *window)]

        def ends(command):
            return bool(match(command)) if command[2] == "waitfor" else not match(command)

        def popen(argv):
            if argv[0] == "/usr/bin/waybar":
                starts[-1].append("shown" if argv == self.panel["BAR_SHOWN"] else "away")

        def change(_bar, _monitor, commands, _longest):
            if still:
                self.assertFalse(any(ends(command) for command in commands), (looks[at[0]], commands))     # no spin
            while at[0] + 1 < len(looks):
                at[0] += 1
                starts.append([])
                if any(ends(command) for command in commands):
                    return "windows"
                starts[-1] = None
            return None

        self.follow(lambda argv, **_: self.answer(match(argv)), change, popen=popen)
        return starts

    def test_a_program_in_front_leaves_the_bar_away_without_a_signal(self):
        for name in self.launcher_names():
            alone, behind = (name, "OneMind", True, False), (name, "OneMind", False, False)
            for title in ("foot", "OneMind", "Opening OneMind"):      # also a program that gives itself our title
                terminal = ("foot", title, True, False)
                self.assertEqual(self.bar_after([alone], [behind, terminal], [alone], [behind, terminal], [alone]),
                                 [["away"], None, None, None, None])
            # The page finished loading behind a program: the bar goes then too.
            self.assertEqual(self.bar_after([(name, "OneMind is starting", False, False), terminal], [behind, terminal]),
                             [["shown"], ["away"]])

    def test_the_bar_is_back_when_the_dashboard_is_minimized_or_closed(self):
        for name in self.launcher_names():
            there, terminal = (name, "OneMind", False, False), ("foot", "foot", True, False)
            for gone in ([(name, "OneMind", False, True)], [(name, "OneMind", False, True), terminal], [], [terminal]):
                self.assertEqual(self.bar_after([there, terminal], gone, [there]), [["away"], ["shown"], ["away"]], gone)

    def test_the_pages_before_the_dashboard_keep_the_bar(self):
        for title in ("OneMind is starting", "Opening OneMind"):
            for name in self.launcher_names():
                for active in (True, False):
                    self.assertEqual(self.bar_after([(name, title, active, False)]), [["shown"]])
                    self.assertEqual(self.bar_after([(name, "OneMind", active, False)], [(name, title, active, False)],
                                                    [(name, "OneMind", active, False)]), [["away"], ["shown"], ["away"]])

    def test_with_two_dashboard_windows_one_that_is_there_is_enough(self):
        one, two, _ = self.launcher_names()
        there, down = (one, "OneMind", True, False), (two, "OneMind", False, True)
        self.assertEqual(self.bar_after([there, (two, "OneMind", False, False)], [(two, "OneMind", True, False)]),
                         [["away"], None])                     # two there, one closes
        self.assertEqual(self.bar_after([down], [there]), [["shown"], ["away"]])
        for title in ("OneMind is starting", "Opening OneMind"):   # a page before it, in front of a dashboard
            behind, before = (one, "OneMind", False, False), (two, title, True, False)
            for after in ([behind], [behind, (two, "OneMind", True, False)]):
                self.assertEqual(self.bar_after([behind, before], after), [["shown"], ["away"]], after)
            self.assertEqual(self.bar_after([behind, before], [there, (two, title, False, False)], still=False), [["shown"], ["away"]])
            self.assertEqual(self.bar_after([there], [behind, before]), [["away"], ["shown"]])

    @staticmethod
    def launcher_names():
        return runpy.run_path(str(LAYER / "usr/lib/onemind/onemind_desktop_lifecycle.py"))["DASHBOARD_WINDOWS"]

    def test_the_find_that_hides_the_bar_asks_for_the_dashboards_title(self):
        asked = []
        self.assertEqual(self.follow(lambda argv, **_: asked.append(argv) or self.answer(False), lambda *_: None), ["shown"])
        [shown] = self.panel["watch_commands"](self.panel["dashboard_window"](), False)
        self.assertEqual(asked, [[*shown[:2], "find", *shown[3:]]])

    def test_labwc_has_one_rule_for_each_name_of_the_dashboards_window(self):
        lists = self.launcher_names()
        rules = ElementTree.parse(LAYER / "etc/xdg/onemind-labwc/rc.xml").getroot().find("windowRules")
        panel_names = ["chrome-localhost__desktop-panel-Default", "chrome-localhost__desktop-stop-Default"]
        # A panel of the page is a window of the same name. It opens with its address as its title ("about:blank#onemind-panel-…",
        # test_the_window_manager_puts_a_panel_under_its_item), so the rule for the page passes over a title that begins with an "a".
        ours = [rule for rule in rules if rule.get("identifier") not in [None, "onemind-dashboard", *panel_names]]
        self.assertEqual([rule.attrib for rule in ours],
                         [{"identifier": name, "title": "[!a]*", "type": "normal", "serverDecoration": "no"} for name in lists])
        self.assertTrue(all(rule.get("title", "").startswith("about:blank#onemind-panel-") for rule in rules if not rule.get("identifier")))
        self.assertEqual([[action.attrib for action in rule] for rule in ours], [[{"name": "Maximize"}]] * len(lists))
        self.assertFalse([name for name in lists if set(name) & set("*?[\\")])    # labwc reads the name as a shell pattern
        panels = [rule for rule in rules if rule.get("identifier") in panel_names]
        self.assertEqual([rule.attrib for rule in panels],
                         [{"identifier": name, "serverDecoration": "no", "fixedPosition": "yes"} for name in panel_names])
        for rule in panels:
            self.assertEqual([action.attrib for action in rule], [
                {"name": "AutoPlace", "policy": "cursor"}, {"name": "SnapToRegion", "region": "onemind-control-centre"},
            ])

    def in_front(self, argv, **_):
        return self.answer(self.matches(argv, self.launcher_names()[0], "OneMind", True))

    def rounds(self, *ends):
        """The watch ends with each of these in turn, then the session is over. Keeps how long each may last at most."""
        left, self.longest = list(ends), []

        def change(_bar, _monitor, _commands, longest):
            self.longest.append(longest)
            return left.pop(0) if left else None
        return change

    def test_a_real_touch_screen_keeps_the_bar_as_long_as_it_is_plugged_in(self):
        answers = [self.PAD, self.PAD + "\n" + self.TOUCH, self.PAD]
        self.assertEqual(self.follow(self.in_front, self.rounds("devices", "devices"),
                                     touch=lambda: self.panel["touchscreen"](answers.pop(0))), ["away", "shown", "away"])
        self.assertEqual(answers, [])

    def test_a_composite_device_plugged_in_and_out_leaves_the_bar_away(self):
        nodes = "\n".join(f"P: /devices/usb/input/input{n}/event{n}\nN: input/event{n}\nE: ID_INPUT=1\n" for n in (20, 21, 22))
        parents = "\n".join(f"P: /devices/usb/input/input{n}\nE: EV=1f\n" for n in (20, 21, 22))
        named = nodes.replace("ID_INPUT=1", "ID_INPUT=1\nE: ID_INPUT_MOUSE=1")
        answers = [self.PAD, self.PAD + "\n" + parents, self.PAD + "\n" + nodes, self.PAD + "\n" + parents + "\n" + nodes,
                   self.PAD + "\n" + named, self.PAD]
        self.assertEqual(self.follow(self.in_front, self.rounds(*["devices"] * 5),
                                     touch=lambda: self.panel["touchscreen"](answers.pop(0))), ["away"])
        self.assertEqual(answers, [])

    def test_a_question_without_an_answer_keeps_the_bar_and_is_asked_again(self):
        late = subprocess.TimeoutExpired("wlrctl", 2)
        for failure in (late, OSError(), Mock(returncode=-9, stderr=b""), Mock(returncode=1, stderr=b"no interface")):
            for times in (1, 10):
                with self.subTest(failure=failure, times=times):
                    looks = [None, *[failure] * times, None, "gone"]

                    def find(argv, **_):
                        if "title:OneMind" not in argv:
                            return self.answer(False)
                        now = looks.pop(0)
                        if isinstance(now, Exception):
                            raise now
                        return now or self.in_front(argv) if now != "gone" else self.answer(False)

                    # The bar follows the window again after it, and nothing in between touches it.
                    self.assertEqual(self.follow(find, self.rounds("windows", *["time"] * times, "windows")), ["away", 1, "shown"])
                    pauses = [1, 2, 4, 8, 10, 10, 10, 10, 10, 10][:times]
                    self.assertEqual(self.longest, [None, *pauses, None, None])

    def test_udev_without_an_answer_keeps_the_bar_and_is_asked_again(self):
        for times in (1, 10):
            answers = [False, *[subprocess.TimeoutExpired("udevadm", 2)] * times, True]
            self.assertEqual(self.follow(self.in_front, self.rounds("devices", *["time"] * times),
                                         touch=Mock(side_effect=answers)), ["away", "shown"])
        # Never an answer: the window alone decides.
        self.assertEqual(self.follow(self.in_front, self.rounds("time", "time"), touch=Mock(side_effect=OSError)), ["away"])

    def test_a_lost_helper_is_started_again_with_a_growing_pause(self):
        self.assertEqual(self.follow(self.in_front, self.rounds(*["fault"] * 6, "devices", "fault")),
                         ["away", 1, 2, 4, 8, 10, 10, 1])     # a good round begins the pauses anew
        # udevadm monitor ended: a new one, and the devices are asked for again. The bar is not touched.
        touch = Mock(return_value=False)

        def change(_bar, monitor, _commands, _longest):
            if monitor.poll() is not None or len([c for c in self.children if c.argv[0] == "/usr/bin/udevadm"]) == 2:
                return None
            monitor.poll.return_value = 1
            return "fault"
        self.assertEqual(self.follow(self.in_front, change, touch=touch), ["away", 1])
        self.assertEqual(touch.call_count, 2)

        def no_udevadm(argv):
            if argv[0] == "/usr/bin/udevadm":
                raise FileNotFoundError
        self.assertEqual(self.follow(self.in_front, self.rounds("time", "windows"), popen=no_udevadm), ["away", 1])
        self.assertEqual(self.longest, [1, 2, 4])

    def test_waybar_that_ends_is_started_again_in_the_same_state(self):
        for find, state in ((self.in_front, "away"), (lambda *_, **__: self.answer(False), "shown")):
            left = [1, 2, 3]

            def change(bar, _monitor, _commands, _longest):
                if not left:
                    return None
                left.pop()
                bar.poll.return_value = 139
                return "fault"
            self.assertEqual(self.follow(find, change), [state, 1, state, 2, state, 4, state])

    def test_screens_are_not_asked_for_and_the_bar_that_is_away_is_away_on_each(self):
        asked = []
        self.assertEqual(self.follow(lambda argv, **_: asked.append(argv) or self.in_front(argv), self.rounds("devices"),
                                     popen=asked.append), ["away"])
        self.assertFalse([argv for argv in asked if "output" in argv or any("drm" in word for word in argv)])
        away = (LAYER / "etc/xdg/waybar/onemind.conf.away").read_text()
        self.assertEqual(json.loads("\n".join(line for line in away.splitlines() if not line.startswith("//"))),
                         {"include": [self.panel["BAR_SHOWN"][2]], "start_hidden": True})
        self.assertEqual(self.panel["BAR_AWAY"][2], "/etc/xdg/waybar/onemind.conf.away")

    @unittest.skipUnless(hasattr(os, "pidfd_open"), "Linux only")
    def test_the_watch_itself(self):
        """watch_change() and session_over() with real processes, pipes and a real socket."""
        watch, over = self.panel["watch_change"], self.panel["session_over"]
        ours, theirs = socket.socketpair()
        quiet, bar = ["/usr/bin/env", "sleep", "30"], subprocess.Popen(["/bin/sleep", "30"])
        monitor = subprocess.Popen(["/bin/cat"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.addCleanup(lambda: [(c.kill(), c.wait()) for c in (bar, monitor)] + [ours.close(), theirs.close(), monitor.stdout.close()])
        self.assertEqual(watch(ours, bar, monitor, [quiet], 0.05), "time")
        self.assertEqual(watch(ours, bar, None, [quiet, ["/bin/sh", "-c", "exit 0"]]), "windows")
        self.assertEqual(watch(ours, bar, None, [["/usr/bin/env", "false", "waitfor"]]), "fault")
        os.write(monitor.stdin.fileno(), b"UDEV add")
        self.assertEqual(watch(ours, bar, monitor, [quiet]), "devices")
        monitor.stdin.close()
        self.assertEqual(watch(ours, bar, monitor, [quiet]), "fault")
        bar.kill()
        self.assertEqual(watch(ours, bar, None, [quiet]), "fault")
        self.assertFalse(over(ours))
        theirs.close()
        self.assertTrue(over(ours))
        self.assertEqual(watch(ours, None, None, [quiet]), "fault")


if __name__ == "__main__":
    unittest.main()
