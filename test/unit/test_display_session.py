# SPDX-License-Identifier: Apache-2.0
"""I17: the screen session (onemind_display.py) and the files that put the screen tools on the image. Stdlib only.

The gateway side (settings, generated swayidle and kanshi files) is core/tests/test_display.py. Here: the exact argument
lists the session runs, how it follows a settings change, and static checks of the unit, the udev rule and the package
list. The booted proof (blank and wake, brightness, kanshi on the real panel) is on the Dell; no hardware path ran yet."""
import importlib.util, json, os, re, select, signal, socket, subprocess, sys, tempfile, threading, time, unittest, unittest.mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LIB = os.path.join(ROOT, "os", "rootfs", "layers", "onemind", "usr", "lib")
spec = importlib.util.spec_from_file_location("onemind_display", os.path.join(LIB, "onemind", "onemind_display.py"))
disp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(disp)


def rd(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return f.read()


class FakeProc:
    def __init__(self, argv):
        self.argv, self.alive, self.killed = argv, True, False

    def poll(self):
        return None if self.alive else 1

    def terminate(self):
        self.alive = False

    def wait(self, timeout=None):
        return 0

    def kill(self):
        self.killed = True


class Commands(unittest.TestCase):
    def conf(self, swayidle, kanshi, brightness):
        d = tempfile.mkdtemp()
        for name, text in (("swayidle.conf", swayidle), ("kanshi.conf", kanshi), ("brightness", brightness)):
            with open(os.path.join(d, name), "w") as f:
                f.write(text)
        return d

    def test_argv_for_a_full_setting(self):
        d = self.conf("# x\ntimeout 900 'wlopm --off \"*\"' resume 'wlopm --on \"*\"'\n", "# x\nprofile onemind-0 {\n}\n", "60\n")
        running, once = disp.commands(d)
        self.assertEqual(running, [["/usr/bin/swayidle", "-w", "-C", d + "/swayidle.conf"], ["/usr/bin/kanshi", "-c", d + "/kanshi.conf"]])
        self.assertEqual(once, [["/usr/bin/brightnessctl", "--quiet", "set", "60%"]])

    def test_comment_only_files_and_a_bad_brightness_run_nothing(self):
        for level in ("\n", "0\n", "101\n", "x\n", "60; reboot\n"):
            d = self.conf("# never\n", "# none\n", level)
            self.assertEqual(disp.commands(d), ([], []), level)

    def test_a_missing_folder_runs_nothing(self):
        self.assertEqual(disp.commands("/nonexistent/onemind-display"), ([], []))


class Following(unittest.TestCase):
    def run_loop(self, steps):
        """steps: per round, a (compositor socket or None, settings signature) pair; returns the spawn log."""
        spawned, ran, published = [], [], []
        rounds = iter(steps)
        state = {}

        def find():
            state["sock"], state["sig"] = next(rounds)
            return state["sock"]

        orig = (disp.signature, disp.publish, disp.commands)
        disp.signature = lambda conf: state["sig"]
        disp.publish = lambda env: published.append(env["WAYLAND_DISPLAY"]) or True
        disp.commands = lambda conf: ([["swayidle", "-w"]], [["brightnessctl", "set", "50%"]])
        try:
            disp.serve("/c", sleep=lambda s: None, spawn=lambda argv, env: spawned.append(FakeProc(argv)) or spawned[-1],
                       run=lambda argv, env, check, timeout: ran.append(argv), find=find, rounds=len(steps),
                       screens=lambda env: None)
        finally:
            disp.signature, disp.publish, disp.commands = orig
        return spawned, ran, published

    def test_starts_once_and_restarts_only_when_the_settings_change(self):
        sock = ("/run/onemind-kiosk", "wayland-0")
        spawned, ran, published = self.run_loop([(sock, 1), (sock, 1), (sock, 2)])
        self.assertEqual(len(spawned), 2)            # started, then restarted for the new settings
        self.assertEqual(len(ran), 2)                # brightness applied each time
        self.assertEqual(published, ["wayland-0", "wayland-0"])
        self.assertFalse(spawned[0].alive)

    def test_waits_for_the_compositor_and_starts_over_when_it_returns(self):
        sock = ("/run/onemind-kiosk", "wayland-0")
        spawned, _, _ = self.run_loop([(None, None), (sock, 1), (None, 1), (sock, 1)])
        self.assertEqual(len(spawned), 2)

    def test_finds_the_socket_and_ignores_lock_files(self):
        listing = lambda pat: ["/run/onemind-kiosk/wayland-0.lock", "/run/onemind-kiosk/wayland-0"] if "kiosk" in pat else []
        self.assertEqual(disp.wayland(("/run/user/965", "/run/onemind-kiosk"), listing), ("/run/onemind-kiosk", "wayland-0"))
        self.assertIsNone(disp.wayland(("/run/user/965",), lambda p: []))

    def test_screenshot_and_monitor_publish_argv(self):
        calls = []
        run = lambda argv, **kw: calls.append(argv) or subprocess.CompletedProcess(argv, 0, stdout="[]", stderr="")
        disp.screenshot("/tmp/s.png", {}, run=run)
        with tempfile.TemporaryDirectory() as d:
            self.assertTrue(disp.publish({}, out=d + "/outputs.json", run=run))
            self.assertEqual(disp._read(d + "/outputs.json"), "[]")
            bad = lambda argv, **kw: subprocess.CompletedProcess(argv, 1, stdout="not json", stderr="")
            self.assertFalse(disp.publish({}, out=d + "/outputs.json", run=bad))
            self.assertEqual(disp._read(d + "/outputs.json"), "[]")      # the old file stays
        self.assertEqual(calls, [["/usr/bin/grim", "/tmp/s.png"], ["/usr/bin/wlr-randr", "--json"]])


class LidClosed(unittest.TestCase):
    """Issue #1952 (tested on the Latitude 5540, lid closed, HDMI monitor): labwc kept eDP-1 on at 0,0, so the dashboard
    and its setup code opened on the dark panel. The session turns the built-in panel off while the lid is closed."""
    PANEL_ON = {"name": "eDP-1", "enabled": True, "position": {"x": 0, "y": 0}}
    PANEL_OFF = {"name": "eDP-1", "enabled": False}
    HDMI = {"name": "HDMI-A-1", "enabled": True, "position": {"x": 1920, "y": 0}}

    def plan(self, closed, outputs, ours, kiosk=False):
        return disp.screen_plan(outputs, disp.main_screen(outputs, closed, None, ours), closed, ours, kiosk)

    def test_closed_lid_with_a_monitor_turns_the_panel_off(self):
        args, off = self.plan(True, [self.HDMI, self.PANEL_ON], set())
        self.assertEqual(args, ["--output", "HDMI-A-1", "--pos", "0,0", "--output", "eDP-1", "--off"])
        self.assertEqual(off, {"eDP-1"})
        for name in ("LVDS-1", "DSI-1"):
            args, off = self.plan(True, [self.HDMI, {"name": name, "enabled": True}], set())
            self.assertIn(["--output", name, "--off"], [args[i:i + 3] for i in range(len(args))])
            self.assertEqual(off, {name})

    def test_the_only_screen_is_never_turned_off(self):
        self.assertEqual(self.plan(True, [self.PANEL_ON], set()), ([], set()))
        # A monitor the owner turned off is not a screen to switch to: the panel stays on, nothing changes.
        self.assertEqual(self.plan(True, [self.PANEL_ON, {"name": "HDMI-A-1", "enabled": False}], set()), ([], set()))
        # No built-in panel: a closed lid turns nothing off.
        args, off = self.plan(True, [self.HDMI, {"name": "DP-1", "enabled": True, "position": {"x": 0, "y": 0}}], set())
        self.assertNotIn("--off", args)
        self.assertEqual(off, set())

    def test_opening_the_lid_or_losing_the_monitor_brings_back_only_our_panel(self):
        args, off = self.plan(False, [self.HDMI, self.PANEL_OFF], {"eDP-1"})
        self.assertEqual(args, ["--output", "eDP-1", "--on", "--pos", "0,0"])
        self.assertEqual(off, set())
        args, off = self.plan(True, [self.PANEL_OFF], {"eDP-1"})
        self.assertEqual(args, ["--output", "eDP-1", "--on", "--pos", "0,0"])
        # The owner turned the panel off (not this program): with the lid open it stays off, the monitor is main.
        args, off = self.plan(False, [{**self.HDMI, "position": {"x": 0, "y": 0}}, self.PANEL_OFF], set())
        self.assertEqual(args, [])
        self.assertEqual(off, set())

    def test_lid_state_from_logind(self):
        answers = {"b true\n": True, "b false\n": False, "": None, "s x\n": None}
        for out, want in answers.items():
            run = lambda argv, **kw: subprocess.CompletedProcess(argv, 0, stdout=out, stderr="")
            self.assertEqual(disp.lid_closed(run), want, out)
        fail = lambda argv, **kw: subprocess.CompletedProcess(argv, 1, stdout="b true\n", stderr="")
        self.assertIsNone(disp.lid_closed(fail))

        def missing(argv, **kw):
            raise FileNotFoundError(argv[0])
        self.assertIsNone(disp.lid_closed(missing))
        self.assertEqual(disp.LID_CLOSED[:2], ["/usr/bin/busctl", "get-property"])
        self.assertEqual(disp.LID_CLOSED[-2:], ["org.freedesktop.login1.Manager", "LidClosed"])


class DesktopLidPower(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.ready = os.path.join(folder.name, "screen-ready")
        self.env = {"ONEMIND_SCREEN_READY": self.ready}
        self.panel = {"name": "eDP-1", "enabled": True, "position": {"x": 0, "y": 0}}
        self.external = {"name": "HDMI-A-1", "enabled": True}
        self.actions = []

    def run_display(self, argv, **_kwargs):
        self.actions.append(argv)
        return subprocess.CompletedProcess(argv, 0, stdout="b false\n" if argv == disp.LID_CLOSED else "", stderr="")

    def cover(self, _env):
        self.actions.append("covered")
        return True

    def test_lone_panel_locks_before_dark_and_stays_dark_until_open(self):
        lid = disp.DesktopLid(self.ready)
        for closed in (True, True, False, False, True, False):
            self.assertTrue(lid.prepare(self.env, [self.panel], closed, self.cover))
            lid.power(self.env, [self.panel], closed, self.run_display)
        off = ["/usr/bin/wlopm", "--off", "eDP-1"]
        on = ["/usr/bin/wlopm", "--on", "eDP-1"]
        self.assertEqual(self.actions, ["covered", off, off, disp.LID_CLOSED, on,
                                        "covered", off, disp.LID_CLOSED, on])

    def test_rapid_reopen_still_covers_before_the_poll_can_see_the_closed_lid(self):
        events = disp.LidEvents.__new__(disp.LidEvents)
        events.loop, events.closed_edge, events.stop_requested = unittest.mock.Mock(), False, False
        events.loop.get_context.return_value.iteration.return_value = False
        for closed in (True, False):
            signal = unittest.mock.Mock()
            signal.unpack.return_value = ("org.freedesktop.login1.Manager", {"LidClosed": closed}, [])
            events.changed(None, None, None, None, None, signal)
        lid = disp.DesktopLid(self.ready, events)
        self.assertTrue(lid.prepare(self.env, [self.panel], False, self.cover))
        lid.power(self.env, [self.panel], False, self.run_display)
        self.assertEqual(self.actions, ["covered"])

    def test_external_screen_keeps_its_normal_layout_without_a_new_lock(self):
        lid = disp.DesktopLid(self.ready)
        outputs = [self.panel, self.external]
        self.assertTrue(lid.prepare(self.env, outputs, True, self.cover))
        lid.power(self.env, outputs, True, self.run_display)
        self.assertEqual(self.actions, [])
        layout, _ = disp.screen_plan(outputs, "HDMI-A-1", True, set(), False)
        self.assertIn(["--output", "eDP-1", "--off"], [layout[i:i + 3] for i in range(len(layout))])
        disabled = [self.panel, {**self.external, "enabled": False}]
        self.assertTrue(lid.prepare(self.env, disabled, True, self.cover))
        lid.power(self.env, disabled, True, self.run_display)
        self.assertEqual(self.actions, ["covered", ["/usr/bin/wlopm", "--off", "eDP-1"]])

    def test_unplugging_the_only_external_screen_while_closed_requires_a_cover(self):
        lid = disp.DesktopLid(self.ready)
        for outputs in ([self.panel], [self.panel, self.external], [self.panel]):
            self.assertTrue(lid.prepare(self.env, outputs, True, self.cover))
        self.assertEqual(self.actions, ["covered", "covered"])

    def test_an_unknown_lid_read_changes_neither_the_lock_nor_the_outputs(self):
        lid = disp.DesktopLid(self.ready)
        self.assertTrue(lid.prepare(self.env, [self.panel], True, self.cover))
        lid.power(self.env, [self.panel], True, self.run_display)
        self.actions.clear()

        def screen(argv, **kwargs):
            self.actions.append(argv)
            output = json.dumps([self.panel]) if argv[0] == "/usr/bin/wlr-randr" else ""
            return subprocess.CompletedProcess(argv, 0, stdout=output, stderr="")

        with unittest.mock.patch.object(lid, "prepare") as cover:
            disp.follow_screens(self.env, run=screen, state=os.path.dirname(self.ready), desktop_lid=lid)
        cover.assert_not_called()
        self.assertEqual(self.actions, [["/usr/bin/wlr-randr", "--json"], disp.LID_CLOSED])
        self.assertTrue(os.path.isfile(disp.dark_panel_file(self.ready)))

    def test_rejected_cover_leaves_panel_power_alone(self):
        lid = disp.DesktopLid(self.ready)

        def screen(argv, **_kwargs):
            self.actions.append(argv)
            out = "b true\n" if argv == disp.LID_CLOSED else json.dumps([self.panel])
            return subprocess.CompletedProcess(argv, 0, stdout=out, stderr="")

        with unittest.mock.patch.object(disp, "cover_lid", return_value=False) as cover:
            disp.follow_screens(self.env, run=screen, state=os.path.dirname(self.ready), desktop_lid=lid)
        cover.assert_called_once_with(self.env)
        self.assertEqual(self.actions, [["/usr/bin/wlr-randr", "--json"], disp.LID_CLOSED])
        self.assertFalse(os.path.exists(disp.dark_panel_file(self.ready)))

    def test_first_setup_is_still_accessible_and_lock_failure_ends_the_desktop(self):
        def setup(env, **options):
            return disp.lock(env, is_configured=lambda: False, ask=lambda: (200, {"lock_screen": False}),
                             run=lambda *_args, **_kw: self.fail("first setup started a lock"), **options)

        end = unittest.mock.Mock()
        self.assertTrue(disp.cover_lid(self.env, request=setup, end=end))
        end.assert_not_called()
        self.assertTrue(disp.cover_lid(self.env, request=lambda *_a, **_kw: disp.LOCK_HELD, end=end))
        end.assert_not_called()
        self.assertFalse(disp.cover_lid(self.env, request=lambda *_a, **_kw: 1, end=end))
        end.assert_called_once_with(self.env)

    def test_a_native_lock_already_covering_the_panel_is_not_started_again(self):
        def locked(env, **options):
            return disp.lock(env, is_configured=lambda: True, later=lambda *_: None,
                             run=lambda *_args, **_kw: self.fail("lid started a second lock"), **options)

        end = unittest.mock.Mock()
        self.assertTrue(disp.cover_lid(self.env, request=locked, covered=lambda _: True, end=end))
        end.assert_not_called()

    def test_idle_wake_while_closed_targets_the_external_screen_only(self):
        def screen(argv, **_kwargs):
            self.actions.append(argv)
            if argv == disp.LID_CLOSED:
                out = "b true\n"
            elif argv[0] == "/usr/bin/wlr-randr":
                out = json.dumps([self.panel, self.external])
            else:
                out = ""
            return subprocess.CompletedProcess(argv, 0, stdout=out, stderr="")

        self.assertEqual(disp.wake_outputs(self.env, screen), 0)
        self.assertEqual(self.actions[-1], ["/usr/bin/wlopm", "--on", "HDMI-A-1"])
        self.assertNotIn(["/usr/bin/wlopm", "--on", "*"], self.actions)

    def test_idle_wake_lights_every_output_immediately_when_lid_is_open_or_unknown(self):
        for reading in ("b false\n", ""):
            with self.subTest(reading=reading):
                self.actions.clear()

                def screen(argv, **_kwargs):
                    self.actions.append(argv)
                    out = reading if argv == disp.LID_CLOSED else ""
                    return subprocess.CompletedProcess(argv, 0, stdout=out, stderr="")

                self.assertEqual(disp.wake_outputs(self.env, screen), 0)
                self.assertEqual(self.actions, [disp.LID_CLOSED, ["/usr/bin/wlopm", "--on", "*"]])

    def test_closed_lid_leaves_a_disabled_external_off_and_darkens_the_locked_panel(self):
        lid = disp.DesktopLid(self.ready)
        disabled = {**self.external, "enabled": False}

        def screen(argv, **_kwargs):
            self.actions.append(argv)
            out = ("b true\n" if argv == disp.LID_CLOSED
                   else json.dumps([self.panel, disabled]))
            return subprocess.CompletedProcess(argv, 0, stdout=out, stderr="")

        with unittest.mock.patch.object(disp, "cover_lid", side_effect=self.cover):
            main = disp.follow_screens(self.env, conf=os.path.dirname(self.ready),
                                       state=os.path.dirname(self.ready), run=screen, desktop_lid=lid)
        self.assertEqual(main, "eDP-1")
        self.assertEqual(self.actions, [["/usr/bin/wlr-randr", "--json"], disp.LID_CLOSED,
                                        "covered", ["/usr/bin/wlopm", "--off", "eDP-1"]])

    def test_desktop_idle_resume_is_guarded_even_when_idle_lock_is_disabled(self):
        original = """timeout 120 'wlopm --off "*"' resume 'wlopm --on "*"'\n"""
        argv, verified = disp.desktop_idle_config(["swayidle", "-C", "original"], self.ready, 0,
                                                 read=lambda _: original, lid_guard=True)
        self.assertFalse(verified)
        with open(argv[-1]) as copy:
            self.assertEqual(copy.read(), """timeout 120 'wlopm --off "*"' resume '/usr/lib/onemind/onemind-display wake-outputs'\n""")


class LidEventDeployment(unittest.TestCase):
    def test_image_checks_gi_under_the_same_isolated_python_that_runs_the_session(self):
        command = "/usr/bin/python3 -I"
        wrapper = rd("os", "rootfs", "layers", "onemind", "usr", "lib", "onemind", "onemind-display")
        install = rd("os", "boards", "x86_64-efi", "post-install.sh")
        self.assertIn(f'session) exec {command} /usr/lib/onemind/onemind_display.py "$@" ;;', wrapper)
        self.assertIn(f"""{command} -c 'from gi.repository import Gio, GLib""", install)
        self.assertIn("GLib.unix_signal_add", install)

    def test_missing_gi_logs_the_poll_fallback(self):
        with unittest.mock.patch.dict(sys.modules, {"gi": None}), unittest.mock.patch.object(disp, "log") as log:
            self.assertIsNone(disp.native_lid_events())
        log.assert_called_once()
        self.assertIn("polling", log.call_args.args[0])

    def test_stop_is_observed_only_after_the_native_wait_returns(self):
        # Model delivery from inside GLib, without having the bindings installed on the test host.
        gio, glib = unittest.mock.Mock(), unittest.mock.Mock()
        with unittest.mock.patch.dict(sys.modules, {"gi": unittest.mock.Mock(),
                                                    "gi.repository": unittest.mock.Mock(Gio=gio, GLib=glib)}):
            events = disp.LidEvents()
        term, hup = glib.unix_signal_add.call_args_list
        self.assertEqual(term.args, (glib.PRIORITY_HIGH, signal.SIGTERM, events.request_stop, None))
        self.assertEqual(hup.args, (glib.PRIORITY_HIGH, signal.SIGHUP, events.request_stop, None))
        order = []

        def callback():
            handler, data = term.args[2:]
            self.assertTrue(handler(data))
            order.append("returned from callback")

        events.loop.run.side_effect = callback
        with self.assertRaises(SystemExit) as stopped:
            events.wait(3)
        self.assertEqual(stopped.exception.code, 0)
        self.assertEqual(order, ["returned from callback"])
        events.loop.quit.assert_called_once()
        events.glib.timeout_source_new.return_value.destroy.assert_called_once()

    def test_a_word_from_the_gateway_wakes_the_loop_also_when_it_was_not_asleep(self):
        gio, glib = unittest.mock.Mock(), unittest.mock.Mock()
        with unittest.mock.patch.dict(sys.modules, {"gi": unittest.mock.Mock(),
                                                    "gi.repository": unittest.mock.Mock(Gio=gio, GLib=glib)}):
            events = disp.LidEvents("/the/folder")
        gio.File.new_for_path.assert_called_once_with("/the/folder")
        name, told = events.folder.connect.call_args.args
        self.assertEqual(name, "changed")
        file = lambda name: unittest.mock.Mock(**{"get_basename.return_value": name})
        told(events.folder, file("idle.json"), None, None)
        events.loop.quit.assert_not_called()    # a setting is read at the next look, as before
        for word in ("seat-ended", "lock-request"):
            told(events.folder, file(word), None, None)
            events.wait(3)                      # at once
            events.loop.run.assert_not_called()
        events.wait(3)
        events.loop.run.assert_called_once()    # then it sleeps again

    def test_the_real_folder_monitor_ends_the_wait_when_the_gateway_writes(self):
        if importlib.util.find_spec("gi") is None:
            self.skipTest("PyGObject is not installed for the test interpreter")
        code = """
import importlib.util, os, sys, threading, time
from unittest.mock import Mock, patch
from gi.repository import Gio
spec = importlib.util.spec_from_file_location("display", sys.argv[1])
disp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(disp)
with patch.object(Gio, "bus_get_sync", return_value=Mock()):
    events = disp.LidEvents(sys.argv[2])
def write():
    time.sleep(1)
    tmp = os.path.join(sys.argv[2], ".seat-ended.tmp")
    open(tmp, "w").close()
    os.replace(tmp, os.path.join(sys.argv[2], "seat-ended"))
for _ in range(2):      # new, then written over
    threading.Thread(target=write).start()
    began = time.monotonic()
    events.wait(8)
    print(time.monotonic() - began)
    events.wait(0.5)    # the rest of what one write says
"""
        with tempfile.TemporaryDirectory() as conf:
            done = subprocess.run([sys.executable, "-I", "-c", code, spec.origin, conf], capture_output=True, text=True, timeout=30)
        self.assertEqual(done.returncode, 0, done.stderr)
        waits = [float(line) for line in done.stdout.split()]
        self.assertEqual(len(waits), 2)
        self.assertLess(max(waits), 4, waits)

    def test_real_sigterm_unwinds_native_wait_and_stops_display_helpers(self):
        if importlib.util.find_spec("gi") is None:
            self.skipTest("PyGObject is not installed for the test interpreter")
        from gi.repository import GLib
        self.assertTrue(callable(GLib.unix_signal_add))
        # No real bus or compositor. Only the disposable child's GLib loop, POSIX signal and serve() are real.
        code = """
import importlib.util, os, sys
from unittest.mock import Mock, patch
from gi.repository import Gio, GLib
spec = importlib.util.spec_from_file_location("display", sys.argv[1])
disp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(disp)
def ready():
    print(os.getpid(), flush=True)
    return False

def spawn(argv, **_):
    child = Mock()
    child.poll.return_value = None
    child.terminate.side_effect = lambda: print(argv[0], flush=True)
    return child

def session(_):
    with patch.object(Gio, "bus_get_sync", return_value=Mock()):
        events = disp.LidEvents()
    GLib.idle_add(ready)
    disp.serve(find=lambda: ("unused", "wayland-0"), desktop_lid=Mock(events=events),
               screens=lambda _env: None, spawn=spawn, rounds=1)
    return 3  # No signal was honoured.

with patch.object(disp, "commands", return_value=([["swayidle"], ["kanshi"]], [])), \
     patch.object(disp, "signature"), patch.object(disp, "publish"), patch.object(disp, "lock_requested"), \
     patch.object(disp, "session", side_effect=session):
    sys.exit(disp.main(["session"]))
"""
        with subprocess.Popen([sys.executable, "-I", "-c", code, spec.origin],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as probe:
            self.assertTrue(select.select([probe.stdout], [], [], 10)[0], "child never entered GLib")
            self.assertEqual(probe.stdout.readline().strip(), str(probe.pid))
            self.assertIsNone(probe.poll())
            os.kill(probe.pid, signal.SIGTERM)
            cleaned, errors = probe.communicate(timeout=10)
        self.assertEqual(probe.returncode, 0, errors)
        self.assertCountEqual(cleaned.splitlines(), ["swayidle", "kanshi"])


class SlowAgeLock(unittest.TestCase):
    def test_a_slow_keeper_is_left_running_until_its_next_observation(self):
        kept = unittest.mock.Mock()
        kept.poll.return_value = None
        start = unittest.mock.Mock(return_value=kept)
        elapsed = [0]
        cover = disp.AgedSeatCover(start, lambda _env: elapsed[0] >= 8.5)
        self.assertFalse(cover({}))
        elapsed[0] = 4
        self.assertFalse(cover({}))
        elapsed[0] = 8.5
        self.assertTrue(cover({}))
        start.assert_called_once_with(disp.SWAYLOCK, env={})

    def test_lock_held_covers_an_aged_seat(self):
        kept = unittest.mock.Mock()
        kept.poll.return_value = disp.LOCK_HELD
        aged = disp.AgedSeatCover(unittest.mock.Mock(return_value=kept), lambda _env: False)
        self.assertFalse(aged({}))
        self.assertTrue(aged({}))


class EndedSeat(unittest.TestCase):
    """F100: within 10 seconds of the end of a seat its screen is locked, or its session is over."""
    LIVE, ENDED = {"state": "live"}, {"state": "ended", "end": "a" * 32}

    def setUp(self):
        self.now, self.ended_at, self.locked_at = 100.0, None, None
        self.keepers, self.ends = [], []

    def cover(self, takes=None, ends_after=(), code=1):
        """takes: seconds a lock needs, None for never. ends_after: how long the first keepers live, each ending with `code`."""
        def start(argv, env):
            self.assertIs(argv, disp.SWAYLOCK)
            began, n, keeper = self.now, len(self.keepers), unittest.mock.Mock()
            if n < len(ends_after):
                keeper.poll.side_effect = lambda: code if self.now >= began + ends_after[n] else None
            else:
                keeper.poll.return_value = None
                if takes is not None and self.locked_at is None:
                    self.locked_at = began + takes
            self.keepers.append(keeper)
            return keeper

        def pause(seconds):
            self.assertLessEqual(seconds, 0.25)
            self.now += seconds

        return disp.EndedSeatCover(start, lambda _env: self.locked_at is not None and self.now >= self.locked_at,
                                   lambda _env: self.ends.append(self.now), pause, lambda: self.now,
                                   lambda: None if self.ended_at is None else self.now - self.ended_at)

    def test_a_lock_that_needs_six_seconds_or_eight_and_a_half_keeps_the_session(self):
        for takes in (6, 8.5):
            with self.subTest(takes=takes):
                self.setUp()
                cover = self.cover(takes)
                cover.look(self.LIVE)
                self.now += 2.9                 # the last look was long ago: the note says when the end was
                self.ended_at = self.now - 0.1
                self.assertTrue(cover({}))
                self.assertEqual((len(self.keepers), self.ends), (1, []))
                self.assertLess(self.now - self.ended_at, 10)

    def test_no_lock_ends_the_session_inside_the_ten_seconds_counted_from_the_end(self):
        for ago in (0.1, 2.5):
            with self.subTest(ago=ago):
                self.setUp()
                cover = self.cover()
                cover.look(self.LIVE)
                self.now += 3
                self.ended_at = self.now - ago
                self.assertFalse(cover({}))
                self.assertEqual(len(self.ends), 1)
                self.assertGreaterEqual(self.ends[0] - self.ended_at, disp.SEAT_SHUT - 0.01)
                self.assertLess(self.ends[0] - self.ended_at, 9.5)
                self.assertFalse(cover({}))     # the session did not end: asked again at once, not after nine more seconds
                self.assertLess(self.ends[1] - self.ended_at, 9.5)

    def test_without_a_note_of_this_end_it_counts_from_the_last_look_that_was_fine(self):
        for wrong in (None, 50, -20):           # no note, the note of an earlier end, a clock that was set back
            with self.subTest(wrong=wrong):
                self.setUp()
                cover = self.cover()
                cover.look(self.LIVE)
                looked = self.now
                self.now += 3
                self.ended_at = None if wrong is None else self.now - wrong
                cover.look(None)                # no answer from the gateway proves nothing
                cover.look(self.ENDED)
                self.assertFalse(cover({}))
                self.assertLess(self.ends[0] - looked, 9.5)

    def test_a_keeper_that_ends_without_a_lock_is_followed_by_another(self):
        for code in (0, 1, -9):
            with self.subTest(code=code):
                self.setUp()
                cover = self.cover(takes=3, ends_after=(1, 0.5), code=code)
                self.assertTrue(cover({}))
                self.assertEqual((len(self.keepers), self.ends), (3, []))

    def test_a_lock_that_cannot_be_started_is_tried_until_the_time_is_up(self):
        cover = self.cover()
        cover.start = unittest.mock.Mock(side_effect=OSError)
        with unittest.mock.patch.object(disp, "log"):
            self.assertFalse(cover({}))
        self.assertGreater(cover.start.call_count, 10)
        self.assertEqual(len(self.ends), 1)

    def test_swaylocks_word_that_the_screen_is_locked_already_is_cover(self):
        self.assertTrue(self.cover(ends_after=(0.5,), code=disp.LOCK_HELD)({}))
        self.assertEqual((len(self.keepers), self.ends), (1, []))

    def test_two_looks_at_one_end_start_one_lock_and_an_old_keeper_is_no_cover_for_the_next_end(self):
        cover = self.cover(takes=6)
        self.assertTrue(cover({}))
        self.assertTrue(cover({}))
        self.assertEqual(len(self.keepers), 1)
        self.locked_at = None                   # opened again; its keeper still runs
        cover.look(self.LIVE)
        self.now += 1
        self.assertTrue(cover({}))
        self.assertEqual((len(self.keepers), self.ends), (2, []))

    def test_an_old_lock_that_breaks_long_after_the_end_gets_the_whole_time_for_a_new_one(self):
        self.ended_at = self.now
        cover = self.cover(takes=5)
        for _ in range(3):                      # the lock is up at each look, minutes after the end
            self.assertTrue(cover({}))
            self.now += 300
        self.assertTrue(cover({}))
        self.now, self.locked_at = self.now + 3, None
        self.assertTrue(cover({}))
        self.assertEqual((len(self.keepers), self.ends), (2, []))

    def test_the_lifecycle_keeps_work_shut_behind_the_lock_and_closes_it_once(self):
        sys.path.insert(0, os.path.join(ROOT, "os/rootfs/layers/desktop-pc/usr/lib/onemind"))
        try:
            import onemind_desktop_lifecycle as life
        finally:
            sys.path.pop(0)
        with tempfile.TemporaryDirectory(prefix="onemind-desktop-") as parent:
            env = {"ONEMIND_SCREEN_READY": os.path.join(parent, "screen-ready")}
            os.chmod(parent, 0o700)
            cleanup = unittest.mock.Mock(side_effect=lambda *_: self.assertGreaterEqual(self.now, self.locked_at) or True)
            for takes, closed in ((None, 0), (6, 1)):
                self.setUp()
                seat, cover = life.SeatEnd(env, now=lambda: self.now), self.cover(takes)
                for _ in range(2):
                    seat.observe(self.ENDED, cover, cleanup)
                self.assertEqual(cleanup.call_count, closed)
                self.assertEqual(os.path.exists(os.path.join(parent, "desktop-ending")), not closed)
            self.assertEqual(len(self.keepers), 1)

    def test_the_note_of_the_gateway_is_read_by_its_time(self):
        with tempfile.TemporaryDirectory() as conf:
            self.assertIsNone(disp.seat_ended_ago(conf))
            path = os.path.join(conf, "seat-ended")
            open(path, "w").close()
            os.utime(path, (1000, 1000))
            self.assertEqual(disp.seat_ended_ago(conf, clock=lambda: 1002.5), 2.5)


class MainScreen(unittest.TestCase):
    """Issue #2347: the dashboard always opens on one main screen. First match wins: the owner's choice when connected,
    an external monitor while the lid is closed, the built-in panel, the first output in connector order."""
    PANEL = {"name": "eDP-1", "make": "BOE", "model": "0x0BCA", "enabled": True, "position": {"x": 0, "y": 0},
             "modes": [{"width": 1920, "height": 1080, "current": True}]}
    HDMI = {"name": "HDMI-A-1", "make": "Dell Inc.", "model": "P2422H", "serial": "7XK0T93", "enabled": True,
            "position": {"x": 1920, "y": 0}, "modes": [{"width": 2560, "height": 1440, "current": True}]}
    DP = {"name": "DP-2", "make": "LG", "model": "27UL500", "enabled": True, "position": {"x": 4480, "y": 0},
          "modes": [{"width": 3840, "height": 2160, "current": True}], "scale": 2}

    def test_the_rule_in_order(self):
        main = disp.main_screen
        everything = [self.HDMI, self.DP, self.PANEL]
        self.assertEqual(main(everything, False), "eDP-1")                     # a laptop or all-in-one, lid open
        self.assertEqual(main(everything, True), "DP-2")                       # lid closed: the first external
        self.assertEqual(main([self.HDMI, self.DP], False), "DP-2")            # externals only: connector order
        self.assertEqual(main([self.PANEL], True), "eDP-1")                    # the only screen, even with the lid closed
        self.assertIsNone(main([], False))
        self.assertIsNone(main([{"name": "../x"}, "junk", {"enabled": True}], False))

    def test_the_owners_choice_wins_when_connected(self):
        main, everything = disp.main_screen, [self.HDMI, self.DP, self.PANEL]
        self.assertEqual(main(everything, False, "Dell Inc. P2422H 7XK0T93"), "HDMI-A-1")   # by make, model, serial
        self.assertEqual(main(everything, False, "HDMI-A-1"), "HDMI-A-1")                   # or by connector
        self.assertEqual(main(everything, False, "Some Other Monitor"), "eDP-1")            # not here: the rule
        # A chosen panel does not count while its lid is closed and another screen is there (mutter and KWin agree).
        self.assertEqual(main(everything, True, "BOE 0x0BCA"), "DP-2")
        self.assertEqual(main([self.PANEL], True, "BOE 0x0BCA"), "eDP-1")

    def test_monitor_ids_match_what_the_gateway_lists(self):
        self.assertEqual(disp.monitor_id(self.HDMI), "Dell Inc. P2422H 7XK0T93")
        self.assertEqual(disp.monitor_id({"name": "HDMI-A-2"}), "HDMI-A-2")
        self.assertEqual(disp.monitor_id({"name": "DP-1", "make": "A;B", "model": "$(x)"}), "AB (x)")

    def test_connector_numbers_compare_as_numbers(self):
        outs = [{"name": n, "enabled": True} for n in ("HDMI-A-10", "HDMI-A-2", "DP-1")]
        self.assertEqual([o["name"] for o in disp.heads(outs)], ["DP-1", "HDMI-A-2", "HDMI-A-10"])

    def test_the_main_screen_goes_to_0_0_and_the_others_to_its_right(self):
        everything = [self.HDMI, self.DP, self.PANEL]
        args, off = disp.screen_plan(everything, "HDMI-A-1", False, set(), kiosk=False)
        # HDMI is 2560 wide, so DP-2 follows at 2560; DP-2 is 3840 at scale 2, so 1920 wide, and the panel follows it.
        self.assertEqual(args, ["--output", "HDMI-A-1", "--pos", "0,0", "--output", "DP-2", "--pos", "2560,0",
                                "--output", "eDP-1", "--pos", "4480,0"])
        self.assertEqual(off, set())
        rotated = {**self.HDMI, "transform": "90", "position": {"x": 0, "y": 0}}
        args, _ = disp.screen_plan([rotated, {**self.PANEL, "position": {"x": 0, "y": 0}}], "HDMI-A-1", False, set(), False)
        self.assertEqual(args, ["--output", "eDP-1", "--pos", "1440,0"])      # a turned monitor is 1440 wide

    def test_an_arranged_screen_needs_no_change(self):
        placed = [{**self.PANEL, "position": {"x": 0, "y": 0}}, {**self.HDMI, "position": {"x": 1920, "y": 0}}]
        self.assertEqual(disp.screen_plan(placed, "eDP-1", False, set(), False), ([], set()))

    def test_the_kiosk_shows_only_the_main_screen(self):
        everything = [self.HDMI, self.DP, self.PANEL]
        args, off = disp.screen_plan(everything, "eDP-1", False, set(), kiosk=True)
        self.assertEqual(args, ["--output", "DP-2", "--off", "--output", "HDMI-A-1", "--off"])
        self.assertEqual(off, {"DP-2", "HDMI-A-1"})

    def test_hotplug_sequences(self):
        """Unplug the main screen, plug it back, plug a monitor into a closed laptop: the rule applies each time."""
        kiosk_off = {"HDMI-A-1"}
        hdmi_off = {**self.HDMI, "enabled": False}
        # Kiosk: the panel was main and is unplugged... an all-in-one's panel cannot go, so use two monitors.
        two = [{**self.DP, "position": {"x": 0, "y": 0}}, hdmi_off]
        self.assertEqual(disp.main_screen(two, False), "DP-2")
        only_hdmi = [hdmi_off]                                              # DP-2 (main) unplugged
        main = disp.main_screen(only_hdmi, False)
        self.assertEqual(main, "HDMI-A-1")
        args, off = disp.screen_plan(only_hdmi, main, False, kiosk_off, kiosk=True)
        self.assertEqual(args, ["--output", "HDMI-A-1", "--on", "--pos", "0,0"])
        self.assertEqual(off, set())
        # DP-2 plugged back in: it is first in connector order, so it is main again and HDMI goes off in the kiosk.
        back = [{**self.DP, "enabled": True, "position": {"x": 2560, "y": 0}}, {**self.HDMI, "position": {"x": 0, "y": 0}}]
        main = disp.main_screen(back, False)
        self.assertEqual(disp.screen_plan(back, main, False, set(), kiosk=True)[0],
                         ["--output", "DP-2", "--pos", "0,0", "--output", "HDMI-A-1", "--off"])
        # Desktop: a closed laptop with only its panel, then a monitor arrives (labwc turns it on at 1920,0).
        arrived = [self.PANEL, self.HDMI]
        main = disp.main_screen(arrived, True)
        self.assertEqual(main, "HDMI-A-1")
        self.assertEqual(disp.screen_plan(arrived, main, True, set(), kiosk=False),
                         (["--output", "HDMI-A-1", "--pos", "0,0", "--output", "eDP-1", "--off"], {"eDP-1"}))

    def test_a_new_main_screen_takes_the_dashboard_with_it(self):
        """labwc keeps a window on its output; it moves the windows of an output that goes away. The previous main
        screen is off for one poll, in the same call that puts the new one at 0,0, then comes back to its right."""
        placed = [{**self.PANEL, "position": {"x": 0, "y": 0}}, {**self.HDMI, "position": {"x": 1920, "y": 0}}]
        args, off = disp.screen_plan(placed, "HDMI-A-1", False, set(), False, previous="eDP-1")
        self.assertEqual(args, ["--output", "HDMI-A-1", "--pos", "0,0", "--output", "eDP-1", "--off"])
        self.assertEqual(off, {"eDP-1"})
        moved = [{**self.PANEL, "enabled": False}, {**self.HDMI, "position": {"x": 0, "y": 0}}]
        self.assertEqual(disp.screen_plan(moved, "HDMI-A-1", False, off, False, previous="HDMI-A-1"),
                         (["--output", "eDP-1", "--on", "--pos", "2560,0"], set()))
        # No hop: the same main screen, no previous one, a previous one that is gone or off, or the kiosk.
        for previous in (None, "HDMI-A-1", "DP-9"):
            self.assertNotIn("--off", disp.screen_plan(placed, "HDMI-A-1", False, set(), False, previous)[0], previous)
        self.assertNotIn("--off", disp.screen_plan(moved, "HDMI-A-1", False, set(), False, "eDP-1")[0])
        args, _ = disp.screen_plan(placed, "HDMI-A-1", False, set(), True, previous="eDP-1")
        self.assertEqual(args, ["--output", "HDMI-A-1", "--pos", "0,0", "--output", "eDP-1", "--off"])

    def test_the_previous_main_screen_is_read_for_this_compositor_only(self):
        import json
        with tempfile.TemporaryDirectory() as state:
            path = os.path.join(state, "main.json")
            self.assertIsNone(disp.previous_main("k", path))
            with open(path, "w") as f:
                json.dump({"connector": "HDMI-A-1", "compositor": "k"}, f)
            self.assertEqual(disp.previous_main("k", path), "HDMI-A-1")
            self.assertIsNone(disp.previous_main("other", path))
            with open(path, "w") as f:
                json.dump({"connector": "../x", "compositor": "k"}, f)
            self.assertIsNone(disp.previous_main("k", path))

    def test_the_owners_choice_file(self):
        with tempfile.TemporaryDirectory() as conf:
            self.assertIsNone(disp.choice(conf))
            for text, want in (("Dell Inc. P2422H 7XK0T93\n", "Dell Inc. P2422H 7XK0T93"), ("HDMI-A-1", "HDMI-A-1"),
                               ("\n", None), ("$(reboot)\n", None), ("x" * 121, None)):
                with open(os.path.join(conf, "main-screen"), "w") as f:
                    f.write(text)
                self.assertEqual(disp.choice(conf), want, text)

    def fake(self, lid, outputs, ok=True):
        calls = []

        def run(argv, **kw):
            calls.append(argv)
            if argv[0] == "/usr/bin/busctl":
                return subprocess.CompletedProcess(argv, 0, stdout=lid, stderr="")
            if argv[1:] == ["--json"]:
                return subprocess.CompletedProcess(argv, 0, stdout=outputs, stderr="")
            return subprocess.CompletedProcess(argv, 0 if ok else 1, stdout="", stderr="")
        return calls, run

    def test_follow_screens_runs_one_wlr_randr_call_and_remembers_per_compositor(self):
        import json
        panel_on = {"name": "eDP-1", "enabled": True, "position": {"x": 0, "y": 0}}
        hdmi = {"name": "HDMI-A-1", "enabled": True, "position": {"x": 1920, "y": 0}}
        env = {"XDG_RUNTIME_DIR": "/run/user/965", "WAYLAND_DISPLAY": "wayland-0"}
        stat = lambda p: os.stat_result((0, 42, 0, 0, 0, 0, 0, 0, 0, 0))
        with tempfile.TemporaryDirectory() as conf, tempfile.TemporaryDirectory() as state:
            calls, run = self.fake("b true\n", json.dumps([hdmi, panel_on]))
            with unittest.mock.patch("sys.stderr"):
                self.assertEqual(disp.follow_screens(env, conf, run=run, state=state, stat=stat), "HDMI-A-1")
            self.assertEqual(calls[-1], ["/usr/bin/wlr-randr", "--output", "HDMI-A-1", "--pos", "0,0",
                                         "--output", "eDP-1", "--off"])
            with open(os.path.join(state, "main.json")) as f:
                self.assertEqual(json.load(f), {"connector": "HDMI-A-1", "id": "HDMI-A-1", "lid_closed": True,
                                                "kiosk": False, "compositor": "/run/user/965/wayland-0:42"})
            self.assertEqual(disp.load_off("/run/user/965/wayland-0:42", os.path.join(state, "screens-off.json")),
                             {"eDP-1"})
            # The lid opens: the panel this program turned off comes back as the main screen, and the monitor (the
            # main screen until now) is off for one poll, so labwc moves the dashboard onto the panel at 0,0.
            calls, run = self.fake("b false\n", json.dumps([{**hdmi, "position": {"x": 0, "y": 0}},
                                                            {"name": "eDP-1", "enabled": False}]))
            with unittest.mock.patch("sys.stderr"):
                self.assertEqual(disp.follow_screens(env, conf, run=run, state=state, stat=stat), "eDP-1")
            self.assertEqual(calls[-1], ["/usr/bin/wlr-randr", "--output", "eDP-1", "--on", "--pos", "0,0",
                                         "--output", "HDMI-A-1", "--off"])
            self.assertEqual(disp.load_off("/run/user/965/wayland-0:42", os.path.join(state, "screens-off.json")),
                             {"HDMI-A-1"})
            # The next poll turns the monitor back on to the right of the panel and forgets it.
            calls, run = self.fake("b false\n", json.dumps([{**panel_on}, {"name": "HDMI-A-1", "enabled": False}]))
            with unittest.mock.patch("sys.stderr"):
                self.assertEqual(disp.follow_screens(env, conf, run=run, state=state, stat=stat), "eDP-1")
            self.assertEqual(calls[-1], ["/usr/bin/wlr-randr", "--output", "HDMI-A-1", "--on", "--pos", "1920,0"])
            self.assertEqual(disp.load_off("/run/user/965/wayland-0:42", os.path.join(state, "screens-off.json")), set())
            # A new compositor (a new socket inode) starts from nothing: a stale record never turns a screen on.
            calls, run = self.fake("b true\n", json.dumps([hdmi, panel_on]))
            with unittest.mock.patch("sys.stderr"):
                disp.follow_screens(env, conf, run=run, state=state, stat=stat)
            self.assertEqual(disp.load_off("/run/user/965/wayland-0:43", os.path.join(state, "screens-off.json")), set())
            # A failed switch is not remembered; a screen already in place runs no wlr-randr at all.
            os.remove(os.path.join(state, "screens-off.json"))
            calls, run = self.fake("b true\n", json.dumps([hdmi, panel_on]), ok=False)
            disp.follow_screens(env, conf, run=run, state=state, stat=stat)
            self.assertFalse(os.path.exists(os.path.join(state, "screens-off.json")))
            os.remove(os.path.join(state, "main.json"))   # no main screen before: nothing to move
            calls, run = self.fake("b false\n", json.dumps([panel_on, hdmi]))
            disp.follow_screens(env, conf, run=run, state=state, stat=stat)
            self.assertEqual([c for c in calls if c[0] == "/usr/bin/wlr-randr" and c[1:] != ["--json"]], [])
            # Unreadable outputs change nothing.
            calls, run = self.fake("b true\n", "not json")
            self.assertIsNone(disp.follow_screens(env, conf, run=run, state=state, stat=stat))
            self.assertEqual(len(calls), 1)

    def test_saved_monitor_layouts_keep_their_modes_and_the_rule_still_picks_the_main_screen(self):
        """kanshi (the owner's saved modes and rotations) re-applies only when the set of screens changes (kanshi 1.5.1
        match_and_apply keeps the current profile while it matches), so the main-screen rule runs beside it."""
        import json
        with tempfile.TemporaryDirectory() as conf, tempfile.TemporaryDirectory() as state:
            with open(os.path.join(conf, "kanshi.conf"), "w") as f:
                f.write("profile onemind-0 {\n}\n")
            calls, run = self.fake("b true\n", json.dumps([{"name": "HDMI-A-1", "enabled": True},
                                                           {"name": "eDP-1", "enabled": True}]))
            with unittest.mock.patch("sys.stderr"):
                disp.follow_screens({}, conf, run=run, state=state)
            self.assertIn(["/usr/bin/wlr-randr", "--output", "HDMI-A-1", "--pos", "0,0", "--output", "eDP-1", "--off"],
                          calls)
            self.assertFalse(any("--mode" in c or "--transform" in c for c in calls))

    def test_a_saved_layout_for_the_monitor_only_still_follows_the_lid(self):
        """Issue #1952 (611b9eda on #2339): a layout saved only for the external monitor (its resolution, say) never
        matches in kanshi while the closed panel is still connected, so it must not stop the lid rule: the closed
        panel still goes off and the monitor is the main screen at 0,0."""
        import json
        with tempfile.TemporaryDirectory() as conf, tempfile.TemporaryDirectory() as state:
            with open(os.path.join(conf, "kanshi.conf"), "w") as f:
                f.write('profile onemind-0 {\n    output "Dell Inc. DELL P2419H ABC123" enable mode 1920x1080 '
                        'transform normal\n}\n')
            calls, run = self.fake("b true\n", json.dumps([
                {"name": "HDMI-A-1", "enabled": True, "make": "Dell Inc.", "model": "DELL P2419H", "serial": "ABC123"},
                {"name": "eDP-1", "enabled": True}]))
            with unittest.mock.patch("sys.stderr"):
                self.assertEqual(disp.follow_screens({}, conf, run=run, state=state), "HDMI-A-1")
            self.assertIn(["/usr/bin/wlr-randr", "--output", "HDMI-A-1", "--pos", "0,0", "--output", "eDP-1", "--off"],
                          calls)

    def test_arrange_waits_for_an_output_and_never_fails_the_session(self):
        import json
        found = iter([None, None, ("/run/user/965", "wayland-0")])
        calls, run = self.fake("b false\n", json.dumps([{"name": "eDP-1", "enabled": True,
                                                         "position": {"x": 0, "y": 0}}]))
        naps = []
        self.assertEqual(disp.arrange(find=lambda: next(found), run=run, sleep=naps.append, base={}), 0)
        self.assertEqual(len(naps), 2)
        # Inside a session its own display is used; with no output at all it still returns 0.
        calls, run = self.fake("b false\n", "[]")
        with unittest.mock.patch("sys.stderr"):
            self.assertEqual(disp.arrange(find=lambda: None, run=run, sleep=lambda s: None, tries=3,
                                          base={"XDG_RUNTIME_DIR": "/run/user/965", "WAYLAND_DISPLAY": "wayland-1"}), 0)
        self.assertEqual(sum(c == ["/usr/bin/wlr-randr", "--json"] for c in calls), 3)
        self.assertTrue(disp.is_kiosk({"XDG_RUNTIME_DIR": "/run/onemind-kiosk"}, find=lambda: []))
        self.assertFalse(disp.is_kiosk({"XDG_RUNTIME_DIR": "/run/user/965"}, find=lambda: []))
        # The desktop session's kiosk mode runs cage as this user in its own runtime folder: still the kiosk rule.
        self.assertTrue(disp.is_kiosk({"XDG_RUNTIME_DIR": "/run/user/965"}, find=lambda: [4242]))

    def test_cage_is_found_among_this_users_processes_only(self):
        with tempfile.TemporaryDirectory() as proc:
            for pid, comm in (("10", "cage"), ("11", "labwc"), ("self", "cage")):
                os.makedirs(os.path.join(proc, pid))
                with open(os.path.join(proc, pid, "comm"), "w") as f:
                    f.write(comm + "\n")
            self.assertEqual(disp.own_swaylocks(proc, name="cage"), [10])
            self.assertEqual(disp.own_swaylocks(proc, uid=os.getuid() + 1, name="cage"), [])
        self.assertEqual(disp.own_swaylocks("/nonexistent/proc", name="cage"), [])

    def test_serve_follows_the_screens_each_poll_and_republishes_on_a_new_main_screen(self):
        sock = ("/run/user/965", "wayland-0")
        steps = iter([sock, sock, sock, None, sock])
        mains = iter(["eDP-1", "eDP-1", "HDMI-A-1", "HDMI-A-1"])
        seen, published = [], []

        def screens(env):
            seen.append(env["WAYLAND_DISPLAY"])
            return next(mains)
        orig = (disp.signature, disp.publish, disp.commands)
        disp.signature, disp.publish, disp.commands = (lambda conf: 1), (lambda env: published.append(1)), (lambda conf: ([], []))
        try:
            disp.serve("/c", sleep=lambda s: None, spawn=lambda argv, env: FakeProc(argv),
                       run=lambda *a, **k: None, find=lambda: next(steps), rounds=5, screens=screens)
        finally:
            disp.signature, disp.publish, disp.commands = orig
        self.assertEqual(len(seen), 4)          # every poll with a compositor
        # Publish: the first start, the new main screen, the compositor's return.
        self.assertEqual(len(published), 3)

    def test_the_session_arranges_before_the_dashboard(self):
        lines = [line for line in rd("os", "rootfs", "layers", "desktop-pc", "etc", "xdg", "onemind-labwc",
                                     "autostart").splitlines() if line.strip() and not line.startswith("#")]
        at = lines.index("/usr/lib/onemind/onemind-display arrange || true")
        self.assertGreater(at, 1)    # after the lock (issue #2330): the lock stays the first thing on the screen
        for later in ("onemind-desktop dashboard", "/usr/lib/onemind/onemind-panel &"):
            self.assertGreater(next(i for i, line in enumerate(lines) if later in line), at, later)


class Image(unittest.TestCase):
    UNIT = "os/rootfs/layers/onemind/usr/lib/systemd/system/"

    def test_the_seven_tools_are_in_the_x86_list(self):
        words = set(re.sub(r"#.*", "", rd("os/boards/x86_64-efi/packages-debian.txt")).split())
        self.assertTrue({"kanshi", "wlr-randr", "swayidle", "wlopm", "brightnessctl", "wl-clipboard", "grim"} <= words)

    def test_the_unit_needs_a_screen_and_runs_as_the_kiosk_user_without_a_network(self):
        u = rd(self.UNIT + "onemind-display.service")
        for line in ("ConditionPathExists=/data/onemind/kiosk/enabled", "ConditionPathExists=/usr/bin/swayidle",
                     "User=onemind-kiosk", "SupplementaryGroups=video", "RuntimeDirectory=onemind-display",
                     "ExecStart=/usr/lib/onemind/onemind-display", "IPAddressDeny=any", "NoNewPrivileges=yes"):
            self.assertIn(line, u)
        # Worklist 60: the screen lock reaches the gateway on loopback, and nothing else.
        allowed = re.findall(r"(?m)^IPAddressAllow=(.*)$", u)
        self.assertEqual(allowed, ["localhost"])
        self.assertTrue(os.path.islink(os.path.join(ROOT, self.UNIT, "multi-user.target.wants", "onemind-display.service")))
        self.assertTrue(os.access(os.path.join(LIB, "onemind", "onemind-display"), os.X_OK))

    def test_the_gateway_may_write_only_the_display_folder(self):
        g = rd(self.UNIT + "onemind-gateway.service")
        self.assertIn("install -d -o onemind -g onemind -m 0755 /data/onemind/display", g)
        self.assertIn("-/data/onemind/display", g)

    def test_the_backlight_rule_opens_only_the_brightness_file_to_video(self):
        rules = re.sub(r"(?m)^#.*$", "", rd("os/rootfs/layers/onemind/usr/lib/udev/rules.d/72-onemind-backlight.rules"))
        self.assertIn("chgrp video /sys/class/backlight/%k/brightness", rules)
        self.assertIn("chmod g+w /sys/class/backlight/%k/brightness", rules)
        self.assertNotIn("a+w", rules)
        self.assertNotIn("666", rules)


if __name__ == "__main__":
    unittest.main()


class ScreenLock(unittest.TestCase):
    """Worklist 60: swayidle's lock command, swaylock's PAM helper, and the owner's lock from anywhere."""

    # Issue #2384, fail closed (decided 2026-12-14): the idle lock shows swaylock first, whatever the gateway does, and the
    # gateway's side catches up in the background. Before, a gateway that did not answer left the screen open.
    def _lock(self, running=lambda: [], configured=True, code=0, ask=None):
        ran, later = [], []
        got = disp.lock({"WAYLAND_DISPLAY": "wayland-0"}, running=running, is_configured=lambda: configured,
                        run=lambda argv, **kw: ran.append(argv) or subprocess.CompletedProcess(argv, code),
                        later=lambda env, ours: later.append(ours), ask=ask or (lambda: self.fail("no question")))
        return got, ran, later

    def test_a_box_with_an_owner_and_a_lost_role_file_never_idles_open(self):
        # Hardening (2026-12-14): the role file is missing, but the gateway says someone has a password: lock.
        got, ran, later = self._lock(configured=False, ask=lambda: (200, {"lock_screen": True}))
        self.assertEqual((got, ran, later), (0, [disp.SWAYLOCK], []))
        self.assertEqual(self._lock(configured=False, running=lambda: [5],
                                    ask=lambda: (200, {"lock_screen": True})), (0, [], []))   # already locked
        # The question is short: a hung gateway cannot hold swayidle's before-sleep for long.
        self.assertLessEqual(disp.NO_ROLE_ASK, 3.0)
        import inspect
        self.assertIn("timeout=NO_ROLE_ASK", inspect.getsource(disp.lock))
        # A box with a role never asks before it locks (fail closed stays first).
        self.assertEqual(self._lock(), (0, [disp.SWAYLOCK], [True]))

    def test_a_down_gateway_never_keeps_the_idle_lock_off(self):
        # (a) The lock asks nothing of the gateway before it shows: no post at all on its own path.
        import inspect
        self.assertNotIn("post", inspect.signature(disp.lock).parameters)
        got, ran, later = self._lock()
        self.assertEqual((got, ran, later), (0, [disp.SWAYLOCK], [True]))
        self.assertEqual(disp.SWAYLOCK[0], "/usr/bin/swaylock")
        # The catch-up keeps asking a gateway that does not answer, doubling its pause up to the cap, and stops once
        # no swaylock runs (it was unlocked, which took the gateway).
        posted, pauses, alive = [], [], iter([[9]] * 7 + [[]])
        status = disp.catch_up(True, post=lambda p, b: posted.append(p) or (0, {}), sleep=pauses.append,
                               running=lambda: next(alive), kill=lambda *a: self.fail("nothing to lift"), first=1, cap=30)
        self.assertEqual(status, 0)
        self.assertEqual(set(posted), {"/v1/auth/screen/lock"})
        self.assertEqual(pauses, [1, 2, 4, 8, 16, 30, 30, 30])
        for answer in ((500, {}), (503, {})):   # a gateway that answers but fails is retried too
            seq = iter([answer, (200, {"lock_screen": True})])
            self.assertEqual(disp.catch_up(True, post=lambda p, b: next(seq), sleep=lambda s: None,
                                           running=lambda: [9], kill=lambda *a: None), 200)

    def test_a_hung_gateway_never_delays_the_idle_lock(self):
        # (b) A gateway that accepts the connection and never answers: the lock is on at once, and the catch-up's
        # call times out and is retried instead of hanging.
        import socket, threading, time as clock
        srv = socket.socket()
        srv.bind(("127.0.0.1", 0))
        srv.listen(8)
        held = []
        def hold():
            try:
                for _ in range(3):
                    held.append(srv.accept())   # accepted, never answered
            except OSError:
                pass   # closed at the end of the test
        threading.Thread(target=hold, daemon=True).start()
        orig = disp.GATEWAY
        disp.GATEWAY = f"http://127.0.0.1:{srv.getsockname()[1]}"
        try:
            t0 = clock.monotonic()
            got, ran, later = self._lock()
            self.assertLess(clock.monotonic() - t0, 0.5)
            self.assertEqual((got, ran, later), (0, [disp.SWAYLOCK], [True]))
            tries, alive = [], iter([[9], []])
            hung = lambda p, b: tries.append(p) or disp.post(p, b, timeout=0.3)
            t0 = clock.monotonic()
            self.assertEqual(disp.catch_up(True, post=hung, sleep=lambda s: None, running=lambda: next(alive)), 0)
            self.assertEqual(len(tries), 2)
            self.assertLess(clock.monotonic() - t0, 5)
        finally:
            disp.GATEWAY = orig
            srv.close()
            for c, _ in held:
                c.close()

    def test_a_gateway_that_comes_back_takes_the_lock_and_the_owner_unlocks_as_always(self):
        # (c) Server side: test_the_screen_timer_locks_and_only_a_password_at_the_box_unlocks (core/tests). Here: the
        # catch-up stops at the first 200, signals nothing, and the PAM helper unlocks with the owner's password.
        seq = iter([(0, {}), (0, {}), (200, {"lock_screen": True, "locked_sessions": 1})])
        posted = []
        status = disp.catch_up(True, post=lambda p, b: posted.append(p) or next(seq), sleep=lambda s: None,
                               running=lambda: [9], kill=lambda *a: self.fail("an owner exists: the lock stays"))
        self.assertEqual((status, len(posted)), (200, 3))
        import io
        self.assertEqual(disp.unlock(io.BytesIO(b"correct horse\0"), post=lambda p, b: (200, {})), 0)
        # A definite refusal is not retried, and the screen stays locked.
        self.assertEqual(disp.catch_up(True, post=lambda p, b: (401, {}), sleep=lambda s: self.fail("no retry"),
                                       running=lambda: [9], kill=lambda *a: self.fail("stays locked")), 401)

    def test_the_catch_up_never_shows_a_second_swaylock(self):
        # (d) The catch-up only posts and, on "nobody has a password", lifts; it never starts a swaylock. The gateway
        # writes no lock-request for the screen's own lock (core test_the_screen_timers_late_lock_asks_for_no_second_lock),
        # and a lock-request while a swaylock runs starts none (test_a_screen_that_is_already_locked_is_not_locked_twice).
        import inspect
        src = inspect.getsource(disp.catch_up)
        self.assertNotIn("SWAYLOCK", src)
        self.assertNotIn("run(", src.replace("running(", ""))
        # Already locked (the start-up lock, an owner's lock): no second swaylock, and its catch-up is not "ours".
        got, ran, later = self._lock(running=lambda: [77])
        self.assertEqual((got, ran, later), (0, [], [False]))

    def test_only_the_gateways_word_that_nobody_has_a_password_lifts_the_idle_lock(self):
        killed = []
        self.assertEqual(disp.catch_up(True, post=lambda p, b: (200, {"lock_screen": False}), sleep=lambda s: None,
                                       running=lambda: [41], kill=lambda pid, sig: killed.append((pid, sig))), 200)
        self.assertEqual(killed, [(41, disp.signal.SIGUSR1)])
        killed.clear()   # a lock this command did not show (the start-up lock) is boot-open's, never lifted here
        disp.catch_up(False, post=lambda p, b: (200, {"lock_screen": False}), sleep=lambda s: None,
                      running=lambda: [41], kill=lambda pid, sig: killed.append(pid))
        self.assertEqual(killed, [])

    def test_a_box_without_a_role_does_not_idle_lock_and_a_failed_swaylock_is_reported(self):
        for answer in ((0, {}), (404, {}), (200, {"lock_screen": False}), (500, {})):   # no gateway, the wizard, no owner
            self.assertEqual(self._lock(configured=False, ask=lambda a=answer: a), (0, [], []), answer)
        got, ran, later = self._lock(code=1)
        self.assertEqual((got, ran, later), (1, [disp.SWAYLOCK], [False]))

    def test_the_catch_up_runs_detached_so_before_sleep_is_not_held(self):
        spawned = []
        disp.catch_up_later({"WAYLAND_DISPLAY": "w"}, True, spawn=lambda argv, **kw: spawned.append((argv, kw)))
        argv, kw = spawned[0]
        self.assertEqual(argv[-2:], ["lock-catch-up", "ours"])
        self.assertTrue(argv[2].endswith("onemind_display.py") and argv[1] == "-I")
        self.assertTrue(kw["start_new_session"])
        with unittest.mock.patch.object(disp, "catch_up") as cu:
            self.assertEqual(disp.main(["lock-catch-up", "theirs"]), 0)
            cu.assert_called_once_with(False)
        self.assertEqual(disp.main(["lock-catch-up", "maybe"]), 2)

    def test_the_pam_helper_sends_the_typed_password_and_succeeds_only_on_200(self):
        import io
        sent = []
        ok = lambda path, body: sent.append((path, body)) or (200, {})
        self.assertEqual(disp.unlock(io.BytesIO(b"correct horse\0"), post=ok), 0)
        self.assertEqual(sent, [("/v1/auth/screen/unlock", {"password": "correct horse"})])
        for status in (401, 403, 429, 0):
            self.assertEqual(disp.unlock(io.BytesIO(b"pw\0"), post=lambda p, b, s=status: (s, {})), 1)
        self.assertEqual(disp.unlock(io.BytesIO(b"\0"), post=ok), 1)          # nothing typed: never sent
        self.assertEqual(disp.unlock(io.BytesIO(b"x" * 2000), post=ok), 1)    # longer than any password
        self.assertEqual(len(sent), 1)

    def test_an_owners_lock_from_anywhere_shows_the_lock_on_the_screen(self):
        sock = ("/run/onemind-kiosk", "wayland-0")
        spawned, marks = [], iter([None, None, (1, 1), (1, 1), (2, 1)])
        orig = (disp.signature, disp.publish, disp.commands, disp.lock_requested)
        disp.signature, disp.publish = (lambda conf: 1), (lambda env: True)
        disp.commands = lambda conf: ([], [])
        disp.lock_requested = lambda conf: next(marks)
        try:
            disp.serve("/c", sleep=lambda s: None, spawn=lambda argv, env: spawned.append(argv) or FakeProc(argv),
                       run=lambda *a, **k: None, find=lambda: sock, rounds=4)
        finally:
            disp.signature, disp.publish, disp.commands, disp.lock_requested = orig
        self.assertEqual(spawned, [disp.SWAYLOCK, disp.SWAYLOCK])  # each new request once; none at start

    def boot(self, configured=True, swaylock=0):
        """Run boot-lock; (exit code, swaylock runs, ready mark)."""
        ready = os.path.join(tempfile.mkdtemp(), "screen-ready")
        ran = []
        code = disp.boot_lock({"WAYLAND_DISPLAY": "wayland-0", "ONEMIND_SCREEN_READY": ready},
                              run=lambda argv, **kw: ran.append(argv) or subprocess.CompletedProcess(argv, swaylock),
                              is_configured=lambda: configured)
        return code, ran, open(ready).read() if os.path.exists(ready) else None

    def opens(self, answers, configured=True):
        """Run boot-open with the gateway's answers in order; (lifted, posts, signals sent). 41 is the lock's window and
        42 its password helper, both named swaylock (WO-101); the window ends when it is signalled."""
        answers, posted, sent, box = iter(answers), [], [], FakeBox()
        self.addCleanup(box.close)
        box.process(41, "swaylock", 700)
        box.process(42, "swaylock", 701)
        box.process(40, "python3", 699)
        box.note(window=[41, 700], keeper=[40, 699])

        def kill(pid, sig):
            sent.append((pid, sig))
            box.gone(40, 41, 42)
        with unittest.mock.patch("sys.stderr"):
            lifted = disp.boot_open(post=lambda path, body: posted.append(path) or next(answers), sleep=lambda s: None,
                                    is_configured=lambda: configured, find=box.window, kill=kill, tries=3)
        return lifted, posted, sent

    def test_the_screen_starts_locked_at_once_without_asking_the_gateway(self):
        # Issue #2330: the desktop session is locked before the bar or any app starts, the same swaylock as after idle.
        self.assertEqual(self.boot(), (0, [disp.SWAYLOCK], "locked\n"))

    def test_a_box_without_a_role_runs_its_setup_on_an_open_screen(self):
        code, ran, mark = self.boot(configured=False)
        self.assertEqual((code, ran), (0, []))
        self.assertTrue(mark.startswith("open"))
        self.assertEqual(self.opens([], configured=False), (False, [], []))   # and nothing to lift

    def test_fresh_setup_closes_only_after_committed_enrollment_and_compositor_cover(self):
        with tempfile.TemporaryDirectory() as work:
            env = {"ONEMIND_SCREEN_READY": os.path.join(work, "ready"), "ONEMIND_DESKTOP_MODE": "desktop",
                   "WAYLAND_DISPLAY": "wayland-0"}
            enrolled = {"state": "waiting", "enrolled": True, "pending": False}
            cover = unittest.mock.Mock(side_effect=[False, True])
            # An upgraded boot never gets the temporary first-owner setup exception.
            disp.finish_setup_cover(env, enrolled, cover)
            cover.assert_not_called()
            self.assertEqual(disp.boot_lock(env, is_configured=lambda: False), 0)
            marker = disp.setup_marker(env)
            self.assertTrue(marker.is_file())
            for answer in (None, {"state": "waiting"}, {**enrolled, "pending": True}):
                disp.finish_setup_cover(env, answer, cover)
            cover.assert_not_called()
            disp.finish_setup_cover(env, enrolled, cover)
            self.assertTrue(marker.is_file())
            disp.finish_setup_cover(env, enrolled, cover)
            self.assertFalse(marker.exists())
            disp.finish_setup_cover(env, enrolled, cover)
            self.assertEqual(cover.call_count, 2)

    def test_the_lock_lifts_only_on_the_gateways_word_that_nobody_has_a_password(self):
        lifted, posted, sent = self.opens([(200, {"lock_screen": False})])
        self.assertTrue(lifted)
        self.assertEqual(posted, ["/v1/auth/screen/lock"])
        # swaylock: unlock and exit. To the window only (WO-101): this test wanted the signal at the password helper 42
        # too, which killed it; the window then quit without unlocking and the screen stayed black.
        self.assertEqual(sent, [(41, disp.signal.SIGUSR1)])
        lifted, posted, sent = self.opens([(0, {}), (0, {}), (200, {"lock_screen": False})])
        self.assertEqual((lifted, len(posted)), (True, 3))   # it waits for the gateway to start

    def test_a_gateway_that_does_not_answer_or_has_an_owner_keeps_the_lock(self):
        for answers in ([(200, {"lock_screen": True})], [(0, {})] * 3, [(500, {})] * 3, [(404, {})] * 3,
                        [(200, {})], [(401, {"lock_screen": False})] * 3):
            self.assertEqual(self.opens(answers)[::2], (False, []), answers)

    def test_a_lock_that_cannot_be_shown_ends_the_session_and_opens_nothing(self):
        code, _, mark = self.boot(swaylock=2)
        self.assertEqual((code, mark), (2, None))

        def broken(argv, **kw):
            raise FileNotFoundError(argv[0])
        ready = os.path.join(tempfile.mkdtemp(), "screen-ready")
        with unittest.mock.patch("sys.stderr"):
            code = disp.boot_lock({"WAYLAND_DISPLAY": "w", "ONEMIND_SCREEN_READY": ready}, run=broken,
                                  is_configured=lambda: True)
            self.assertEqual((code, os.path.exists(ready)), (1, False))
            self.assertEqual(disp.boot_lock({"WAYLAND_DISPLAY": "w"}), 1)   # not a OneMind desktop session

    def test_only_this_users_swaylock_is_signalled(self):
        proc = tempfile.mkdtemp()
        for pid, comm in (("10", "swaylock"), ("11", "labwc"), ("12", "swaylock"), ("self", "swaylock")):
            os.makedirs(os.path.join(proc, pid))
            with open(os.path.join(proc, pid, "comm"), "w") as f:
                f.write(comm + "\n")
        self.assertEqual(sorted(disp.own_swaylocks(proc)), [10, 12])
        self.assertEqual(disp.own_swaylocks(proc, uid=os.getuid() + 1), [])   # another user's lock is never touched

    def test_only_a_surely_missing_role_file_counts_as_not_set_up(self):
        def stat_raising(exc):
            def stat(path):
                raise exc
            return stat
        self.assertFalse(disp.configured("/x", stat=stat_raising(FileNotFoundError())))
        self.assertTrue(disp.configured("/x", stat=stat_raising(PermissionError())))   # a folder we may not enter
        self.assertTrue(disp.configured("/x", stat=lambda path: None))
        self.assertEqual(disp.CONFIGURED, "/data/onemind/firstboot/state.json")
        self.assertIn("ConditionPathExists=!/data/onemind/firstboot/state.json",
                      rd("os/rootfs/layers/onemind/usr/lib/systemd/system/onemind-setup.service").splitlines())

    def test_the_image_ships_swaylock_with_a_pam_file_that_asks_the_gateway(self):
        words = set(re.sub(r"#.*", "", rd("os/boards/x86_64-efi/packages-debian.txt")).split())
        self.assertIn("swaylock", words)
        self.assertIn("swaylock", rd("os/update/licence-watch.txt").split())
        pam = [line.split() for line in rd("os/rootfs/layers/onemind/etc/pam.d/swaylock").splitlines()
               if line.strip() and not line.startswith("#")]
        self.assertEqual(pam, [["auth", "required", "pam_exec.so", "quiet", "expose_authtok", "/usr/lib/onemind/onemind-screen-unlock"],
                               ["account", "required", "pam_permit.so"]])
        helper = os.path.join(LIB, "onemind", "onemind-screen-unlock")
        self.assertTrue(os.access(helper, os.X_OK))
        self.assertIn("onemind_display.py unlock", rd("os/rootfs/layers/onemind/usr/lib/onemind/onemind-screen-unlock"))

    def test_screen_downloads_go_where_the_gateway_quarantines_them(self):
        import json
        policy = json.loads(rd("os/rootfs/layers/desktop-pc/etc/chromium/policies/managed/onemind-downloads.json"))
        self.assertEqual(policy, {"DownloadDirectory": "/data/onemind/screen-downloads", "PromptForDownloadLocation": False})
        self.assertIn("d /data/onemind/screen-downloads 2770 onemind-kiosk onemind -",
                      rd("os/rootfs/layers/desktop-pc/usr/lib/tmpfiles.d/onemind-desktop.conf").splitlines())
        self.assertIn("-/data/onemind/screen-downloads", rd(Image.UNIT + "onemind-gateway.service"))
        self.assertIn("/data/onemind/screen-downloads/{,**} rw,", rd("os/rootfs/layers/onemind/etc/apparmor.d/onemind-gateway"))


class FakeBox:
    """A session's runtime folder and a /proc with only the processes a test puts there."""

    def __init__(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.proc, self.run = os.path.join(self.tmp.name, "proc"), os.path.join(self.tmp.name, "run")
        os.mkdir(self.proc), os.mkdir(self.run)
        self.env = {"XDG_RUNTIME_DIR": self.run, "WAYLAND_DISPLAY": "wayland-0"}
        self.close = self.tmp.cleanup

    def process(self, pid, name, started, state="S"):
        os.makedirs(os.path.join(self.proc, str(pid)), exist_ok=True)
        with open(os.path.join(self.proc, str(pid), "stat"), "w") as f:
            f.write(f"{pid} ({name}) {state} 1 " + "0 " * 17 + f"{started} 0 0\n")

    def gone(self, *pids):
        for pid in pids:
            if os.path.exists(os.path.join(self.proc, str(pid), "stat")):
                os.remove(os.path.join(self.proc, str(pid), "stat"))

    def note(self, **entries):
        with open(os.path.join(self.run, disp.LOCK_NOTE), "w") as f:
            json.dump(entries, f)

    def window(self, sleep=lambda s: None):
        return disp.lock_window(self.env, self.proc, sleep)


class LockAlwaysHasAWayOut(unittest.TestCase):
    """WO-101: a box nobody has set up yet never stays black or locked, and a box with an owner never opens by itself."""

    def setUp(self):
        self.box = FakeBox()
        self.addCleanup(self.box.close)
        self.logged = []
        for patch in (unittest.mock.patch.object(disp, "log", self.logged.append), unittest.mock.patch("sys.stderr")):
            patch.start()
            self.addCleanup(patch.stop)

    # Who gets the signal.
    def test_only_the_window_the_keeper_wrote_down_is_found(self):
        self.box.process(40, "python3", 699)
        self.box.process(41, "swaylock", 700)
        self.box.process(42, "swaylock", 701)                     # its password helper
        self.assertEqual(self.box.window(), [])                   # nothing written down: nothing to signal
        self.box.note(window=[41, 700], keeper=[1, 1])
        self.assertEqual(self.box.window(), [41])
        self.box.process(41, "swaylock", 900)                     # the number was used again, even for a swaylock
        self.assertEqual(self.box.window(), [])
        self.box.process(41, "foot", 700)                         # another program
        self.assertEqual(self.box.window(), [])
        self.box.process(41, "swaylock", 700, state="Z")          # it ended
        self.assertEqual(self.box.window(), [])
        self.box.process(41, "swaylock", 700)
        with unittest.mock.patch.object(disp.os, "getuid", lambda uid=os.getuid() + 1: uid):
            self.assertEqual(self.box.window(), [])               # another account's
        for bad in ({}, {"window": [41]}, {"window": 41}, {"window": ["x", 700]}, {"window": [None, None]}):
            self.box.note(**bad)
            self.assertEqual(self.box.window(), [], bad)
        with open(os.path.join(self.box.run, disp.LOCK_NOTE), "w") as f:
            f.write('["half')
        self.assertEqual(self.box.window(), [])
        self.assertEqual(disp.lock_window({}, self.box.proc), [])

    def test_the_note_is_for_this_account_only_and_names_window_and_keeper(self):
        self.box.process(41, "swaylock", 700)
        self.box.process(os.getpid(), "python3 (x) y", 699)       # a name may hold brackets and spaces
        disp.note_lock(41, self.box.env, self.box.proc)
        path = os.path.join(self.box.run, disp.LOCK_NOTE)
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
        with open(path) as f:
            self.assertEqual(json.load(f), {"window": [41, 700], "keeper": [os.getpid(), 699]})
        self.assertEqual(self.box.window(), [41])
        self.assertEqual(os.listdir(self.box.run), [disp.LOCK_NOTE])
        disp.note_lock(41, {"XDG_RUNTIME_DIR": "/nonexistent"}, self.box.proc)     # not written: said, and no crash
        self.assertEqual(len(self.logged), 1)

    def test_while_the_keeper_brings_a_new_window_the_question_waits_for_it(self):
        self.box.process(40, "python3", 699)
        self.box.note(window=[41, 700], keeper=[40, 699])
        naps = []

        def nap(seconds):
            naps.append(seconds)
            if len(naps) == 3:
                self.box.process(51, "swaylock", 800)
                self.box.note(window=[51, 800], keeper=[40, 699])
        self.assertEqual(self.box.window(nap), [51])
        self.box.gone(40, 51)
        self.assertEqual(self.box.window(lambda s: self.fail("no lock runs: nothing to wait for")), [])

    # When the signal is sent.
    def opened(self, post, find, sleep=lambda s: None):
        sent = []
        got = disp.boot_open(post=post, sleep=sleep, is_configured=lambda: True, find=find,
                             kill=lambda pid, sig: sent.append((pid, sig)))
        return got, sent

    def test_a_hub_that_answers_after_ten_minutes_still_opens_a_new_box(self):
        clock, windows = [0.0], [41]

        def post(path, body):
            if clock[0] < 600:
                return [(0, {}), (404, {}), (429, {}), (503, {}), (401, {})][int(clock[0]) % 5]
            return 200, {"lock_screen": False}
        pauses = []

        def sleep(seconds):
            pauses.append(seconds)
            clock[0] += seconds
        got, sent = self.opened(post, lambda: list(windows) if not (clock[0] > 600 and len(pauses) > 30) else [], sleep)
        self.assertEqual((got, sent), (True, [(41, disp.signal.SIGUSR1)]))
        self.assertEqual(pauses[:7], [1, 2, 4, 8, 16, 30, 30])
        self.assertLessEqual(max(pauses), 30)

    def test_a_hub_that_never_answers_never_opens_it(self):
        looks = iter([[41]] * 501 + [[]])                         # until the lock itself is gone
        asked = []
        got, sent = self.opened(lambda p, b: asked.append(p) or (0, {}), lambda: next(looks))
        self.assertEqual((got, sent, len(asked)), (False, [], 501))

    def test_only_the_word_false_opens_it(self):
        for body in ({"lock_screen": True}, {"lock_screen": None}, {"lock_screen": 0}, {"lock_screen": ""}, {"lock_screen": "false"},
                     {"locked": False}, {}, [], None, "false", False):
            self.assertEqual(self.opened(lambda p, b, a=body: (200, a), lambda: [41]), (False, []), body)
            sent = []
            disp.catch_up(True, post=lambda p, b, a=body: (200, a), sleep=lambda s: None, running=lambda: [41],
                          kill=lambda *a: sent.append(a))
            self.assertEqual(sent, [], body)
        for status in (0, 201, 204, 401, 403, 404, 429, 500, 503):
            self.assertIsNone(disp.hub_word(status, {"lock_screen": False}), status)

    def test_an_idle_lock_on_a_new_box_outlasts_a_hub_that_is_still_starting(self):
        answers, sent = iter([(0, {}), (404, {}), (429, {}), (503, {}), (200, {"lock_screen": False})]), []
        looks = iter([[41]] * 5 + [[]])
        status = disp.catch_up(True, post=lambda p, b: next(answers), sleep=lambda s: None, running=lambda: next(looks),
                               kill=lambda pid, sig: sent.append(pid))
        self.assertEqual((status, sent), (200, [41]))

    def test_the_idle_locks_question_is_asked_as_long_as_the_lock_stands(self):
        looks, asked = iter([[41]] * 501 + [[]]), []
        status = disp.catch_up(True, post=lambda p, b: asked.append(p) or (0, {}), sleep=lambda s: None,
                               running=lambda: next(looks), kill=lambda *a: self.fail("no answer opens nothing"))
        self.assertEqual((status, len(asked)), (0, 502))

    def test_a_window_that_dies_at_the_signal_is_followed_to_the_next_one(self):
        for answer, want in (((200, {"lock_screen": False}), [41, 51]),
                             ((200, {"lock_screen": True}), [41]), ((0, {}), [41])):   # somebody has a password by now
            looks, sent, asked = iter([[41], [41], [51], [51], []]), [], []
            self.assertTrue(disp.lift_lock(lambda: next(looks), lambda p, b: asked.append(p) or answer, [41],
                                           lambda pid, sig: sent.append(pid), lambda s: None))
            self.assertEqual((sent, asked), (want, ["/v1/auth/screen/lock"]), answer)   # asked again; each window once
        quiet = lambda p, b: self.fail("no second window: no second question")
        self.assertFalse(disp.lift_lock(lambda: [], quiet, [41], lambda *a: self.fail("nothing to signal"), lambda s: None))
        sent = []                                                 # one that hears nothing is not signalled again and again
        disp.lift_lock(lambda: [41], quiet, [41], lambda pid, sig: sent.append(pid), lambda s: None)
        self.assertEqual(sent, [41])

    def test_the_gateways_word_is_only_good_for_the_window_that_was_up_when_it_was_asked(self):
        # The first owner is made from a phone while the lock's window is being replaced: the earlier "nobody" is stale.
        for second, want in ((True, []), (False, [51]), (None, [])):
            looks, answers, sent = iter([[41], [51], [51], []]), iter([False, second]), []
            got = disp.boot_open(post=lambda p, b: (200, {"lock_screen": next(answers)}), sleep=lambda s: None,
                                 is_configured=lambda: True, find=lambda: next(looks), kill=lambda pid, sig: sent.append(pid))
            self.assertEqual((got, sent), (bool(want), want), second)

    def test_the_signal_reaches_the_checked_process_or_nobody(self):
        did = []

        def opened(pid):
            did.append(f"hold {pid}")
            return os.open(os.devnull, os.O_RDONLY)
        with unittest.mock.patch.object(disp.os, "pidfd_open", opened, create=True), \
             unittest.mock.patch.object(disp.signal, "pidfd_send_signal", lambda fd, sig: did.append("send"), create=True):
            self.assertTrue(disp.signal_window(41, 10, find=lambda: did.append("check") or [41]))
            self.assertEqual(did, ["hold 41", "check", "send"])       # held first, checked next, signalled last
            did.clear()
            for now in ([], [51]):                                    # it ended, or a new window is up
                self.assertFalse(disp.signal_window(41, 10, find=lambda n=now: n))
            self.assertNotIn("send", did)
        with unittest.mock.patch.object(disp.os, "pidfd_open", unittest.mock.Mock(side_effect=ProcessLookupError), create=True):
            self.assertFalse(disp.signal_window(41, 10, find=lambda: self.fail("nothing to check")))
        # One that was not signalled is not counted as lifted, and the next look finds the new one.
        looks, tried = iter([[41], [51], []]), []
        self.assertTrue(disp.lift_lock(lambda: next(looks), lambda p, b: (200, {"lock_screen": False}), [41],
                                       lambda pid, sig: tried.append(pid) or pid == 51, lambda s: None))
        self.assertEqual(tried, [41, 51])
        self.assertFalse(disp.lift_lock(lambda: [41], lambda p, b: (0, {}), [41], lambda pid, sig: False, lambda s: None))
        import inspect
        for command in (disp.boot_open, disp.catch_up, disp.lift_lock):
            self.assertIs(inspect.signature(command).parameters["kill"].default, disp.signal_window)

    @unittest.skipUnless(hasattr(os, "pidfd_open") and os.path.exists("/proc/self/stat"), "Linux: pidfd and /proc")
    def test_a_real_process_gets_the_signal_only_while_it_is_the_window(self):
        with subprocess.Popen([sys.executable, "-I", "-c", "import time; time.sleep(60)"]) as child:
            self.assertFalse(disp.signal_window(child.pid, 10, find=lambda: []))
            self.assertIsNone(child.poll())
            self.assertTrue(disp.signal_window(child.pid, 10, find=lambda: [child.pid]))
            self.assertEqual(child.wait(timeout=20), -10)
        self.assertFalse(disp.signal_window(child.pid, 10, find=lambda: [child.pid]))

    def test_the_word_comes_from_loopback_itself_and_no_other_address(self):
        import http.server, threading
        seen = []

        class Answers(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                seen.append((self.server.server_port, self.path))
                self.rfile.read(int(self.headers.get("Content-Length", 0)))
                there = self.server is servers[0]
                self.send_response(302 if there else 200)
                if there:
                    self.send_header("Location", f"http://127.0.0.1:{servers[1].server_port}/elsewhere")
                self.send_header("Content-Length", "0" if there else "22")
                self.end_headers()
                if not there:
                    self.wfile.write(b'{"lock_screen": false}')
            do_GET = do_POST

            def log_message(self, *args):
                pass
        servers = [http.server.HTTPServer(("127.0.0.1", 0), Answers) for _ in range(2)]
        for server in servers:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
        first, second = (server.server_port for server in servers)
        with unittest.mock.patch.object(disp, "GATEWAY", f"http://127.0.0.1:{first}"):
            status, body = disp.post("/v1/auth/screen/lock", {})                # sent on to an address that says "nobody"
        self.assertEqual((status, disp.hub_word(status, body)), (302, None))
        self.assertEqual(seen, [(first, "/v1/auth/screen/lock")])
        seen.clear()
        # A proxy in the environment the program starts with (it is read once, at the start) is not asked either.
        ask = ("import importlib.util as u, sys; s = u.spec_from_file_location('d', sys.argv[1]); d = u.module_from_spec(s); "
               "s.loader.exec_module(d); d.GATEWAY = sys.argv[2]; print(d.post('/v1/auth/screen/lock', {})[0])")
        ran = subprocess.run([sys.executable, "-I", "-B", "-c", ask, disp.__file__, f"http://127.0.0.1:{first}"], timeout=60,
                             env={"http_proxy": f"http://127.0.0.1:{second}"}, capture_output=True, text=True)
        self.assertEqual((ran.stdout.strip(), ran.stderr), ("302", ""))         # the hub's address, not the proxy
        self.assertEqual([port for port, _ in seen], [first])

    # The keeper.
    def keep(self, windows, there=lambda env: True, lived=1.0, other=lambda env: True):
        """Run the keeper over windows [(locked, exit code)]; (its exit code, what happened in order)."""
        did, clock, left = [], [0.0], iter(windows)

        def start(env):
            nth = next(left)
            if isinstance(nth, Exception):
                raise nth
            did.append("window")

            def wait():
                clock[0] += lived
                return nth[1]
            return type("P", (), {"pid": 41, "wait": staticmethod(wait)}), nth[0]

        def sleep(seconds):
            did.append("pause")
            clock[0] += seconds
        code = disp.lock_keeper(self.box.env, lambda: did.append("said"), start=start, note=lambda pid, env: did.append("note"),
                                there=there, end=lambda env: did.append("end"), other=other, sleep=sleep, now=lambda: clock[0])
        return code, did

    def test_an_unlocked_window_ends_the_keeper_and_nothing_comes_back(self):
        self.assertEqual(self.keep([(True, 0)]), (0, ["window", "note", "said"]))

    def test_a_window_that_dies_is_followed_by_a_new_lock(self):
        # 1: its password helper crashed; -9: killed by hand. The compositor keeps the screen shut until the new one is up.
        for code in (1, -9, -10, 3):
            got, did = self.keep([(True, code), (True, 0)])
            self.assertEqual((got, did), (0, ["window", "note", "said", "pause", "window", "note"]), code)
            self.assertNotIn("end", did)

    def test_after_three_new_windows_in_a_row_the_session_ends(self):
        got, did = self.keep([(True, 1)] * 9)
        self.assertEqual((got, did.count("window"), did.count("pause"), did[-1]), (1, 4, 3, "end"))
        got, did = self.keep([(True, 1), (False, 1), (False, -9), OSError("no program")])   # one that cannot lock counts too
        self.assertEqual((got, did.count("window"), did.count("pause"), did[-1]), (1, 3, 3, "end"))
        # Windows that stood for a while start a new row: a lock that is hit now and then never ends the session.
        got, did = self.keep([(True, 1)] * 9 + [(True, 0)], lived=disp.STEADY)
        self.assertEqual((got, did.count("window"), "end" in did), (0, 10, False))

    def test_a_lock_that_never_came_up_is_the_callers_to_answer(self):
        for windows, want in (([(False, 1)], 1), ([(False, 2)], 2), ([OSError("no program")], 1)):
            got, did = self.keep(windows)
            self.assertEqual((got, "said" in did, "end" in did), (want, False, False), windows)
        # One that was shot or stopped while it was locking may have shut the screen already: a new one takes it over.
        self.assertEqual(self.keep([(False, -9), (True, 0)]), (0, ["window", "pause", "window", "note", "said"]))

    def test_another_lock_or_the_end_of_the_session_ends_the_keeper(self):
        self.assertEqual(self.keep([(True, 1), (False, 2)])[0], 0)   # somebody else's lock is on the screen
        # "Already locked", but no other keeper looks after it: this one stays, or nobody would open the shut screen.
        alone = lambda env: False
        self.assertEqual(self.keep([(True, 1), (False, 2), (True, 0)], other=alone)[1].count("window"), 3)
        got, did = self.keep([(True, 1)] + [(False, 2)] * 9, other=alone)
        self.assertEqual((got, did.count("window"), did[-1]), (1, 4, "end"))
        got, did = self.keep([(True, 1)], there=lambda env: False)
        self.assertEqual((got, did), (0, ["window", "note", "said"]))
        states = iter([True, False])
        got, did = self.keep([(True, 1)], there=lambda env: next(states))
        self.assertEqual((got, did[-1]), (0, "pause"))               # it went during the pause

    def test_another_keeper_is_one_that_runs_and_is_not_this_one(self):
        self.assertFalse(disp.another_keeper(self.box.env, self.box.proc))     # nothing written down
        self.box.process(40, "python3", 699)
        self.box.process(os.getpid(), "python3", 650)
        for keeper, want in (([40, 699], True), ([40, 1], False), ([43, 699], False), ([os.getpid(), 650], False), (None, False)):
            self.box.note(window=[41, 700], keeper=keeper)
            self.assertEqual(disp.another_keeper(self.box.env, self.box.proc), want, keeper)

    def test_a_restarted_compositor_is_another_one(self):
        with unittest.mock.patch.object(disp, "process", {"77": ("labwc", 5, 965), "78": ("bash", 5, 965)}.get):
            self.assertTrue(disp.compositor_there({"LABWC_PID": "77"}))
            self.assertFalse(disp.compositor_there({"LABWC_PID": "78"}))
            self.assertFalse(disp.compositor_there({"LABWC_PID": "79"}))
        self.assertFalse(disp.compositor_there(self.box.env))        # no labwc: the session's socket answers, or not

    # Starting it, with real processes.
    def program(self, code):
        return lambda argv, **kw: subprocess.Popen([sys.executable, "-I", "-c", code, *argv[1:]], **kw)

    def test_the_window_is_a_child_and_counts_as_locked_once_it_says_so(self):
        self.assertEqual(disp.WINDOW, [word for word in disp.SWAYLOCK if word != "-f"])
        self.assertIn("-f", disp.SWAYLOCK)
        ready = "import os, sys; assert '-f' not in sys.argv; os.write(int(sys.argv[sys.argv.index('--ready-fd') + 1]), b'\\n'); sys.exit(7)"
        with unittest.mock.patch.object(disp, "catches", lambda pid, sig: True):
            child, locked = disp.start_window(dict(os.environ), self.program(ready), seconds=20)
            self.assertEqual((locked, child.wait()), (True, 7))
        child, locked = disp.start_window(dict(os.environ), self.program("import sys; sys.exit(2)"), seconds=20)
        self.assertEqual((locked, child.wait()), (False, 2))
        child, locked = disp.start_window(dict(os.environ), self.program("import time; time.sleep(60)"), seconds=1)
        self.assertEqual((locked, child.wait()), (False, -9))        # it never said so: stopped, not trusted

    def test_a_window_counts_as_locked_only_once_it_handles_the_signal(self):
        # swaylock says ready a moment before it handles "unlock and exit"; a signal in between would kill it.
        asked, answers = [], iter([False, False, True])
        ready = "import os, sys, time; os.write(int(sys.argv[sys.argv.index('--ready-fd') + 1]), b'\\n'); time.sleep(60)"
        with unittest.mock.patch.object(disp, "catches", lambda pid, sig: asked.append((pid, sig)) or next(answers)):
            child, locked = disp.start_window(dict(os.environ), self.program(ready), seconds=20)
        self.addCleanup(child.wait)
        self.addCleanup(child.kill)
        self.assertEqual((locked, child.poll()), (True, None))
        self.assertEqual(asked, [(child.pid, disp.signal.SIGUSR1)] * 3)

    def test_the_command_comes_back_when_the_screen_is_locked_and_the_keeper_stays(self):
        kept = []

        def spawn(argv, **kw):
            self.assertEqual((argv, kw["start_new_session"]), (disp.KEEPER, True))
            kept.append(self.program("import os, time; os.write(1, b'locked\\n'); time.sleep(60)")(argv, **kw))
            return kept[-1]
        got = disp.start_lock(disp.SWAYLOCK, dict(os.environ), timeout=20, spawn=spawn)
        self.assertEqual((got.returncode, kept[0].poll()), (0, None))
        kept[0].kill(), kept[0].wait()
        for code, want in (("raise SystemExit(2)", 2), ("pass", 1)):   # it could not lock; it ended without a word
            self.assertEqual(disp.start_lock(disp.SWAYLOCK, dict(os.environ), timeout=20, spawn=self.program(code)).returncode, want)

        def slow(argv, **kw):
            kept.append(self.program("import time; time.sleep(60)")(argv, **kw))
            return kept[-1]
        with self.assertRaises(subprocess.TimeoutExpired):             # the callers read that as "not locked"
            disp.start_lock(disp.SWAYLOCK, dict(os.environ), timeout=0.5, spawn=slow)
        self.assertIsNone(kept[1].poll())                              # and the keeper goes on trying
        kept[1].kill(), kept[1].wait()

    def test_a_signal_waits_until_the_window_handles_it(self):
        os.makedirs(os.path.join(self.box.proc, "41"))
        for mask, want in (("0000000000000200", True), ("0000000000000000", False), ("fffffffffffffdff", False)):
            with open(os.path.join(self.box.proc, "41", "status"), "w") as f:
                f.write(f"Name:\tswaylock\nSigCgt:\t{mask}\n")
            self.assertEqual(disp.catches(41, 10, self.box.proc), want, mask)   # 10: SIGUSR1 on Linux
        self.assertFalse(disp.catches(43, 10, self.box.proc))

    def test_every_way_to_lock_gets_the_keeper(self):
        import inspect
        for command in (disp.lock, disp.boot_lock):
            self.assertIs(inspect.signature(command).parameters["run"].default, disp.start_lock)
        self.assertIs(inspect.signature(disp.serve).parameters["spawn"].default, disp.start_program)
        with unittest.mock.patch.object(disp.subprocess, "Popen") as popen:
            disp.start_program(disp.SWAYLOCK, {"A": "1"})
            disp.start_program(["/usr/bin/swayidle"], {"A": "1"})
        self.assertEqual([call.args[0] for call in popen.call_args_list], [disp.KEEPER, ["/usr/bin/swayidle"]])
        self.assertEqual(disp.KEEPER[1:], ["-I", os.path.abspath(disp.__file__), "lock-keeper"])
        with unittest.mock.patch.object(disp, "lock_keeper", return_value=2) as keeper:
            self.assertEqual(disp.main(["lock-keeper"]), 2)
            self.assertIs(keeper.call_args.args[1], disp.say_locked)

    def test_the_session_ends_the_way_autostart_ends_it(self):
        ran = []
        disp.end_session({"LABWC_PID": "77"}, run=lambda argv, **kw: ran.append(argv))
        self.assertEqual(ran, [["/usr/bin/labwc", "--exit"]])
        self.assertIn("|| { /usr/bin/labwc --exit; exit 0; }", rd("os/rootfs/layers/desktop-pc/etc/xdg/onemind-labwc/autostart"))
        disp.end_session({}, run=lambda *a, **k: self.fail("no labwc session: nothing to end"))


class SessionLoop(unittest.TestCase):
    """Issue #2384 (found on the Latitude 5540, build 0.1.20261213082627): an owner's remote lock wrote lock-request but
    no swaylock came, and no swayidle ran. onemind-display.service has ProtectHome=yes, which hides /run/user, where the
    greetd desktop's Wayland socket lives, so the service never saw that compositor. The desktop runs the loop itself."""

    UNIT = "os/rootfs/layers/onemind/usr/lib/systemd/system/onemind-display.service"
    AUTOSTART = "os/rootfs/layers/desktop-pc/etc/xdg/onemind-labwc/autostart"
    DEFAULT = "os/rootfs/layers/onemind/usr/share/onemind/display/swayidle.conf"

    def test_the_cause_the_service_cannot_see_the_desktops_socket(self):
        # The sandbox stays as it is; the desktop's socket is under /run/user, which ProtectHome=yes makes inaccessible.
        self.assertIn("ProtectHome=yes", rd(self.UNIT).splitlines())
        self.assertTrue(disp.RUNTIMES[1].startswith("/run/user/"))

    def test_the_desktop_starts_its_own_loop_right_after_the_start_up_lock(self):
        lines = [l for l in rd(self.AUTOSTART).splitlines() if l and not l.startswith("#")]
        first = [i for i, l in enumerate(lines) if l.startswith("/usr/lib/onemind/onemind-display boot-lock ")]
        loop = [i for i, l in enumerate(lines) if l == "/usr/lib/onemind/onemind-display session &"]
        panel = [i for i, l in enumerate(lines)
                 if re.match(r"^(?:exec\s+)?(?:/usr/lib/onemind/)?onemind-panel(?:\s|[;&]|$)", l.lstrip())]
        self.assertEqual((len(first), len(loop), len(panel)), (1, 1, 1))
        self.assertFalse(any(re.match(r"^(?:exec\s+)?(?:/usr/bin/)?waybar(?:\s|[;&]|$)", line.lstrip()) for line in lines))
        self.assertLess(first[0], loop[0])
        self.assertLess(loop[0], panel[0])

    def test_the_session_loop_serves_only_its_own_socket_and_ends_with_it(self):
        with tempfile.TemporaryDirectory() as run:
            env = {"XDG_RUNTIME_DIR": run, "WAYLAND_DISPLAY": "wayland-1"}
            self.assertIsNone(disp.own_session(env))                          # no socket yet
            open(os.path.join(run, "wayland-1"), "w").close()
            self.assertEqual(disp.own_session(env), (run, "wayland-1"))
            self.assertIsNone(disp.own_session({**env, "WAYLAND_DISPLAY": "../x/wayland-1"}))
            self.assertIsNone(disp.own_session({"WAYLAND_DISPLAY": "wayland-1"}))
            got = {}
            code = disp.session(env, serve=lambda **kw: got.update(kw))
            self.assertEqual(code, 0)
            self.assertEqual(got["find"](), (run, "wayland-1"))
            self.assertEqual((got["idle_default"], got["until_gone"]), (disp.DEFAULT_IDLE, True))
        with unittest.mock.patch("sys.stderr"):
            self.assertEqual(disp.session({"WAYLAND_DISPLAY": "wayland-0"}, serve=lambda **kw: self.fail("ran")), 1)

    def test_an_owners_remote_lock_reaches_the_session_and_the_loop_ends_with_the_compositor(self):
        sock = ("/run/user/965", "wayland-0")
        socks = iter([sock, sock, sock, None, sock])
        marks = iter([None, None, (1, 1), (1, 1)])
        spawned, seen = [], []
        orig = (disp.signature, disp.publish, disp.lock_requested)
        disp.signature, disp.publish = (lambda conf: 1), (lambda env: True)
        disp.lock_requested = lambda conf: next(marks)
        try:
            with tempfile.TemporaryDirectory() as conf:
                disp.serve(conf, sleep=lambda s: None,
                           spawn=lambda argv, env: spawned.append((argv, env)) or FakeProc(argv),
                           run=lambda *a, **k: None, find=lambda: seen.append(1) or next(socks), rounds=10,
                           screens=lambda env: None, idle_default=os.path.join(ROOT, self.DEFAULT), until_gone=True,
                           running=lambda: [])
        finally:
            disp.signature, disp.publish, disp.lock_requested = orig
        argvs = [a for a, _ in spawned]
        self.assertEqual(argvs[0], ["/usr/bin/swayidle", "-w", "-C", os.path.join(ROOT, self.DEFAULT)])
        self.assertEqual(argvs[1:], [disp.SWAYLOCK])                       # the owner's lock, once
        self.assertEqual((spawned[1][1]["XDG_RUNTIME_DIR"], spawned[1][1]["WAYLAND_DISPLAY"]), sock)
        self.assertEqual(len(seen), 4)                                     # it ended when the socket went

    def test_the_session_loop_publishes_the_monitor_list_for_the_gateway(self):
        # Live bug 2026-12-13 (Latitude 5540): GET /v1/system/display said outputs [] and monitors_known false, because
        # /run/onemind-display/outputs.json was never written (the service cannot see /run/user). The gateway's
        # display.monitors() reads that file: a JSON list of wlr-randr heads means monitors_known true. The desktop's
        # own loop (`onemind-display session`) must write it.
        heads = [{"name": "eDP-1", "make": "AU Optronics", "model": "0x1E9F", "serial": "", "enabled": True,
                  "modes": [{"width": 1920, "height": 1080, "refresh": 60.0, "preferred": True, "current": True}]}]
        ran = []

        def wlr(argv, **kw):
            ran.append((argv, kw.get("env", {}).get("WAYLAND_DISPLAY")))
            return subprocess.CompletedProcess(argv, 0, stdout=json.dumps(heads), stderr="")

        real = disp.publish
        with tempfile.TemporaryDirectory() as run, tempfile.TemporaryDirectory() as state, \
                tempfile.TemporaryDirectory() as conf:
            open(os.path.join(run, "wayland-0"), "w").close()
            out = os.path.join(state, "outputs.json")
            disp.publish = lambda env: real(env, out=out, run=wlr)
            try:
                code = disp.session({"XDG_RUNTIME_DIR": run, "WAYLAND_DISPLAY": "wayland-0"},
                                    serve=lambda **kw: disp.serve(conf, sleep=lambda s: None, spawn=lambda a, env: FakeProc(a),
                                                                  run=lambda *a, **k: None, rounds=2,
                                                                  screens=lambda env: None, running=lambda: [], **kw))
            finally:
                disp.publish = real
            self.assertEqual(code, 0)
            with open(out) as f:
                self.assertEqual(json.load(f), heads)                     # what display.monitors() turns into monitors
            self.assertEqual(ran[0], (["/usr/bin/wlr-randr", "--json"], "wayland-0"))   # asked this session's compositor

    def test_the_start_up_lock_looks_like_a_lock_screen(self):
        # Live bug 2026-12-13 (Latitude 5540): the start-up lock was the plain dark colour (swaylock shows its ring only
        # after a key), so Zeus and the AMT KVM saw a black, dead-looking screen. The ring stays visible at rest.
        a = disp.SWAYLOCK
        self.assertEqual(a[:5], ["/usr/bin/swaylock", "-f", "-F", "-c", "0b0f14"])
        self.assertIn("--indicator-idle-visible", a)
        opt = {a[i]: a[i + 1] for i in range(5, len(a)) if a[i].startswith("--") and i + 1 < len(a)
               and not a[i + 1].startswith("--")}
        self.assertEqual(opt["--inside-color"][:6], "0b0f14")             # inside and line stay the locked colour
        self.assertEqual(opt["--line-color"][:6], "0b0f14")
        self.assertNotEqual(opt["--ring-color"][:6], "0b0f14")            # the ring itself is seen
        # The QEMU check (test/qemu/firstboot.py LOCKED_SHARE) counts 98 % locked-colour pixels: the whole disc of the
        # indicator stays under 2 % of a 1024x768 screen, the smallest the VM uses.
        r = int(opt["--indicator-radius"]) + int(opt["--indicator-thickness"])
        self.assertLess(3.1416 * r * r / (1024 * 768), 0.02)

    def test_a_screen_that_is_already_locked_is_not_locked_twice(self):
        marks = iter([None, (1, 1)])
        spawned = []
        orig = (disp.signature, disp.publish, disp.commands, disp.lock_requested)
        disp.signature, disp.publish = (lambda conf: 1), (lambda env: True)
        disp.commands, disp.lock_requested = (lambda conf: ([], [])), (lambda conf: next(marks))
        try:
            disp.serve("/c", sleep=lambda s: None, spawn=lambda argv, env: spawned.append(argv), run=None,
                       find=lambda: ("/run/user/965", "wayland-0"), rounds=1, screens=lambda env: None,
                       running=lambda: [77])
        finally:
            disp.signature, disp.publish, disp.commands, disp.lock_requested = orig
        self.assertEqual(spawned, [])
        ran = []
        disp.lock({}, run=lambda argv, **kw: ran.append(argv), running=lambda: [77], is_configured=lambda: True,
                  later=lambda env, ours: None)
        self.assertEqual(ran, [])                                          # idle while locked: no second swaylock


class SavedBrightness(unittest.TestCase):
    """WO-70 (Latitude 5540, 2026-12-25): a brightness saved in Settings never reached the panel of a box that shows the
    desktop. onemind-display.service may write the backlight (group video) but cannot see the desktop's session; the
    session's own loop ran brightnessctl, which may not write there, and the failure was swallowed."""

    SET = ["/usr/bin/busctl", "--quiet", "call", "org.freedesktop.login1", "/org/freedesktop/login1/session/auto",
           "org.freedesktop.login1.Session", "SetBrightness", "ssu", "backlight"]

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.conf, self.runtime, self.sysfs = (os.path.join(folder.name, d) for d in ("conf", "runtime", "backlight"))
        for d in (self.conf, self.runtime, self.sysfs):
            os.mkdir(d)
        open(os.path.join(self.runtime, "wayland-0"), "w").close()
        self.saves, self.level, self.ran, self.logged = 0, None, [], []
        for name, fake in (("BACKLIGHT", self.sysfs), ("log", self.logged.append), ("publish", lambda env: True)):
            patch = unittest.mock.patch.object(disp, name, fake, create=True)
            patch.start()
            self.addCleanup(patch.stop)

    def panel(self, name, top=96000, kind="raw"):
        os.mkdir(os.path.join(self.sysfs, name))
        for f, text in (("max_brightness", top), ("type", kind)):
            with open(os.path.join(self.sysfs, name, f), "w") as out:
                out.write(f"{text}\n")

    def save(self, percent):
        """What the gateway writes (core/onemind_core/display.py save): the level, then settings.json last."""
        self.saves += 1
        with open(os.path.join(self.conf, "brightness"), "w") as f:
            f.write(f"{percent}\n")
        with open(os.path.join(self.conf, "settings.json"), "w") as f:
            f.write(" " * self.saves)      # another size each time, so a coarse file clock cannot hide a save

    def box(self, argv, env, check, timeout):
        """The box's rights: this session's user is not in video, so brightnessctl is refused; logind sets the level."""
        self.ran.append(argv)
        if argv[0] == "/usr/bin/brightnessctl":
            return subprocess.CompletedProcess(argv, 1, stdout="", stderr="Can't modify brightness: Permission denied\n")
        self.assertEqual(argv[:-2], self.SET)
        self.level = int(argv[-1])
        return subprocess.CompletedProcess(argv, 0, stdout="", stderr="")

    def session(self, rounds, run=None, between=lambda n: None, spawn=lambda argv, env: FakeProc(argv)):
        """The desktop's own loop, as labwc's autostart starts it. between(n) runs after poll n."""
        polls = iter(range(1, rounds + 1))
        return disp.session({"XDG_RUNTIME_DIR": self.runtime, "WAYLAND_DISPLAY": "wayland-0"},
                            serve=lambda **kw: disp.serve(self.conf, sleep=lambda s: between(next(polls)), spawn=spawn,
                                                          run=run or self.box, rounds=rounds, screens=lambda env: None,
                                                          running=lambda: [], **kw))

    def test_a_saved_number_reaches_the_panel_when_the_service_sees_no_session(self):
        self.panel("intel_backlight")
        self.save(70)
        disp.serve(self.conf, sleep=lambda s: None, spawn=lambda argv, env: self.fail("no session, nothing to start"),
                   run=lambda *a, **k: self.fail("the service sees no session"), find=lambda: None, rounds=3)
        self.assertEqual(self.session(1), 0)
        self.assertEqual(self.level, 67200)                                # 70 % of 96000, at the session's start
        self.assertEqual(self.logged, [])

    def test_a_new_number_follows_on_the_next_poll_and_is_set_once(self):
        self.panel("intel_backlight")
        self.save(50)
        levels = []
        self.session(4, between=lambda n: (levels.append(self.level), n == 2 and self.save(70)))
        self.assertEqual(levels, [48000, 48000, 67200, 67200])
        self.assertEqual(self.ran, [[*self.SET, "intel_backlight", "48000"], [*self.SET, "intel_backlight", "67200"]])

    def test_a_failure_is_one_log_line_with_the_exit_code_and_no_retry(self):
        self.panel("intel_backlight")
        self.save(70)
        with open(os.path.join(self.conf, "swayidle.conf"), "w") as f:
            f.write("timeout 600 'x'\n")

        def refused(argv, env, check, timeout):
            self.ran.append(argv)
            return subprocess.CompletedProcess(argv, 1, stdout="", stderr="Call failed: Session is not in foreground\nmore\n")

        def dies(argv, env):              # a helper that ends at once is started again on every poll; the level is not
            p = FakeProc(argv)
            p.alive = False
            return p
        self.session(4, run=refused, spawn=dies)
        self.assertEqual(len(self.ran), 1)
        self.assertEqual(self.logged, [f"brightness not set: {' '.join(self.ran[0])}: exit code 1: "
                                       "Call failed: Session is not in foreground"])

    def test_a_tool_that_cannot_run_is_logged_and_the_screen_goes_on(self):
        self.panel("intel_backlight")
        self.save(70)

        def missing(argv, **kw):
            raise FileNotFoundError(2, "No such file or directory", argv[0])
        self.assertEqual(self.session(3, run=missing), 0)
        self.assertEqual(len(self.logged), 1)
        self.assertIn("/usr/bin/busctl", self.logged[0])

    def test_the_kiosk_service_still_uses_brightnessctl_and_says_when_it_fails(self):
        self.panel("intel_backlight")
        self.save(70)
        disp.serve(self.conf, sleep=lambda s: None, spawn=lambda argv, env: FakeProc(argv), run=self.box,
                   find=lambda: ("/run/onemind-kiosk", "wayland-0"), rounds=3, screens=lambda env: None)
        self.assertEqual(self.ran, [["/usr/bin/brightnessctl", "--quiet", "set", "70%"]])
        self.assertEqual(self.logged, ["brightness not set: /usr/bin/brightnessctl --quiet set 70%: exit code 1: "
                                       "Can't modify brightness: Permission denied"])

    def test_no_built_in_panel_or_no_saved_number_runs_and_logs_nothing(self):
        self.save(70)
        self.session(2)                                                    # a number, no panel
        self.panel("intel_backlight")
        self.save("")
        self.session(2)                                                    # a panel, no number
        self.assertEqual((self.ran, self.logged), ([], []))

    def test_the_kernels_preferred_control_is_used(self):
        # sysfs-class-backlight (kernel ABI): firmware before platform before raw. Two of the same kind: both.
        self.panel("intel_backlight")
        self.panel("nvidia_wmi_ec_backlight", 255, "firmware")
        self.assertEqual(disp.logind_level(50), [[*self.SET, "nvidia_wmi_ec_backlight", "128"]])
        self.panel("acpi_video0", 10, "firmware")
        self.assertEqual([a[-2:] for a in disp.logind_level(5)], [["acpi_video0", "1"], ["nvidia_wmi_ec_backlight", "13"]])

    def test_the_log_line_goes_to_the_system_log_not_the_terminal(self):
        # greetd connects the session's stderr to its virtual terminal, so a print there never reaches the journal.
        spec.loader.exec_module(fresh := importlib.util.module_from_spec(spec))
        with unittest.mock.patch.object(fresh.syslog, "syslog") as sent:
            fresh.log("brightness not set: x")
        sent.assert_called_once_with(fresh.syslog.LOG_WARNING, "display: brightness not set: x")
        r = disp.captured(["/bin/sh", "-c", "echo refused >&2; exit 3"], check=False, timeout=10)
        self.assertEqual((r.returncode, r.stderr), (3, "refused\n"))      # what a real command says is kept for the line


class BrightnessKeys(unittest.TestCase):
    """WO-71: the brightness keys on the desktop, locked or not, through the route WO-70 made (logind)."""

    UP, DOWN = True, False

    def presses(self, raw, top, up, n=1):
        out = []
        for _ in range(n):
            raw = disp.next_level(raw, top, up)
            out.append(raw)
        return out

    def test_a_step_is_five_points_from_each_end(self):
        self.assertEqual(self.presses(4800, 96000, self.UP), [9600])                 # 5 % (the Latitude) to 10 %
        self.assertEqual(self.presses(96000, 96000, self.DOWN), [91200])             # 100 % to 95 %
        self.assertEqual(self.presses(67200, 96000, self.UP), [72000])
        self.assertEqual(self.presses(16320, 96000, self.UP), [19200])               # 17 %: to the next multiple of 5
        self.assertEqual(self.presses(16320, 96000, self.DOWN), [14400])

    def test_the_floor_is_five_percent_and_the_ceiling_a_hundred(self):
        for top in (1, 3, 7, 10, 15, 100, 249, 255, 937, 96000):
            up, down = self.presses(0, top, self.UP, 60), self.presses(top, top, self.DOWN, 60)
            self.assertEqual((up[-1], up[-2]), (top, top), top)                      # it gets there and stays there
            self.assertEqual(down[-1], down[-2], top)
            self.assertGreaterEqual(down[-1] * 100, 5 * top)                         # never under 5 %, not by rounding
            self.assertTrue(all(raw * 100 >= 5 * top for raw in up + down), top)
            for way in (up, down):                                                   # each press moves, until the end
                moved = way[:way.index(way[-1]) + 1]
                self.assertEqual(len(set(moved)), len(moved), top)
        # A level under the floor (the hardware kept it): down leaves it alone, up goes to the floor.
        self.assertEqual(self.presses(960, 96000, self.DOWN), [960])
        self.assertEqual(self.presses(960, 96000, self.UP), [4800])

    def press(self, up, panels, code=0, allowed=lambda up, pct: True):
        ran, logged = [], []
        with tempfile.TemporaryDirectory() as sysfs, unittest.mock.patch.object(disp, "BACKLIGHT", sysfs), \
                unittest.mock.patch.object(disp, "log", logged.append):
            for name, raw, top in panels:
                os.mkdir(os.path.join(sysfs, name))
                for f, text in (("brightness", raw), ("max_brightness", top), ("type", "raw")):
                    with open(os.path.join(sysfs, name, f), "w") as out:
                        out.write(f"{text}\n")
            self.assertEqual(disp.brightness_key(up, {}, run=lambda argv, **kw: ran.append(argv)
                                                 or subprocess.CompletedProcess(argv, code, stdout="", stderr="no\n"),
                                                 allowed=allowed), 0)
        return ran, logged

    PANEL = [("intel_backlight", 4800, 96000)]

    def ask(self, answer, up=True, panels=None, is_configured=True, wait=0.2):
        """One press with the real question to a gateway that answers as `answer` does: (levels set, log, questions)."""
        asked = []

        def gateway(body, wait):
            asked.append(body)
            return answer()
        ran, logged = self.press(up, panels or self.PANEL, allowed=lambda up, pct: disp.key_allowed(
            up, pct, ask=gateway, is_configured=lambda: is_configured, wait=wait))
        return [argv[-1] for argv in ran], logged, asked

    def test_a_yes_of_the_gateway_sets_the_level(self):
        self.assertEqual(self.ask(lambda: (200, {"allowed": True})),
                         (["9600"], [], [{"key": "brighter", "level": 10}]))
        self.assertEqual(self.ask(lambda: (200, {"allowed": True}), up=False, panels=[("p", 96000, 96000)]),
                         (["91200"], [], [{"key": "dimmer", "level": 95}]))

    def test_a_no_sets_nothing(self):
        for no in ((404, {}), (403, {}), (422, {}), (429, {}), (500, {}), (200, {}), (200, {"allowed": False}),
                   (200, {"allowed": "yes"}), (200, []), (200, None), (503, {}), (503, {"error": "conflict"}), (-1, None)):
            ran, logged, asked = self.ask(lambda: no)
            self.assertEqual((ran, logged, len(asked)), ([], [], 1), no)

    def test_without_a_gateway_the_key_works_and_leaves_one_log_line(self):
        def late():
            time.sleep(0.6)
            return 404, {}
        for why, answer in (("no answer", lambda: (0, {})), ("late", late), ("starting", lambda: (503, {"error": "unavailable"}))):
            began = time.monotonic()
            ran, logged, asked = self.ask(answer)
            self.assertLess(time.monotonic() - began, 0.55, why)                   # it did not wait for the late answer
            self.assertEqual((ran, len(logged), len(asked)), (["9600"], 1, 1), why)
            self.assertIn("without it", logged[0])
        self.assertLessEqual(disp.KEY_WAIT, 1.0)

    def test_a_box_that_is_not_set_up_yet_is_not_asked(self):
        ran, logged, asked = self.ask(lambda: (404, {}), is_configured=False)
        self.assertEqual((ran, len(logged), asked), (["9600"], 1, []))

    def test_the_question_fits_the_gateways_limits_on_every_panel(self):
        for top in (1, 3, 7, 10, 15, 100, 249, 255, 937, 96000):
            for raw in sorted({0, 1, top // 20, top // 2, top - 1, top} & set(range(top + 1))):
                for up in (True, False):
                    asked = []
                    ran, _ = self.press(up, [("p", raw, top)], allowed=lambda up, pct: asked.append(pct))
                    self.assertEqual(ran, [])                                      # None is not a yes
                    self.assertEqual(len(asked), int(disp.next_level(raw, top, up) != raw))   # nothing to change: no question
                    self.assertTrue(all(5 <= pct <= 100 for pct in asked), (raw, top, up, asked))

    def answer_of(self, raw, close=True):
        """key_allowed with the program's own HTTP client and decoder, against a server that sends `raw`: (it, the log,
        what arrived)."""
        got, logged, over = [], [], threading.Event()
        server = socket.create_server(("127.0.0.1", 0))

        def serve():
            c = server.accept()[0]
            with c:
                seen = b""
                while b"}" not in seen:
                    seen += c.recv(65536)
                got.append(seen)
                c.sendall(raw)
                if not close:
                    over.wait(5)
        t = threading.Thread(target=serve, daemon=True)
        t.start()
        with unittest.mock.patch.object(disp, "GATEWAY", f"http://127.0.0.1:{server.getsockname()[1]}"), \
                unittest.mock.patch.object(disp, "log", logged.append):
            try:
                allowed = disp.key_allowed(True, 10, is_configured=lambda: True, wait=0.5)
            finally:
                over.set()
                t.join(5)
                server.close()
        return allowed, logged, got[0]

    @staticmethod
    def http(status, body, length=None):
        return (f"HTTP/1.1 {status} x\r\nContent-Type: application/json\r\nContent-Length: "
                f"{len(body) if length is None else length}\r\nConnection: close\r\n\r\n").encode() + body

    def test_the_real_client_takes_only_a_genuine_yes(self):
        allowed, logged, sent = self.answer_of(self.http(200, b'{"allowed": true}'))
        self.assertEqual((allowed, logged), (True, []))
        head, _, body = sent.partition(b"\r\n\r\n")
        self.assertTrue(head.startswith(b"POST /v1/system/screen-keys HTTP/1.1"))
        self.assertEqual(json.loads(body), {"key": "brighter", "level": 10})
        self.assertNotRegex(head.lower(), rb"\n(origin|sec-fetch-site|authorization|cookie):")
        refusal = b'{"error": "permission_denied", "message": "no"}'
        for why, raw in {"not JSON": self.http(200, b"<html>hello</html>"), "empty": self.http(200, b""),
                         "not UTF-8": self.http(200, b"\xff\xfe{"), "cut short": self.http(200, b'{"allowed": tr', 900),
                         "allowed false": self.http(200, b'{"allowed": false}'), "a word": self.http(200, b'{"allowed": "true"}'),
                         "a list": self.http(200, b"[true]"), "not HTTP": b"hello\r\n\r\n",
                         "403": self.http(403, refusal), "404": self.http(404, refusal), "422": self.http(422, b"x"),
                         "429": self.http(429, b""), "500": self.http(500, b'{"error": "unavailable"}'),
                         "a 503 that refuses": self.http(503, refusal), "a 503 that says yes": self.http(503, b'{"allowed": true}'),
                         "a 503 that is not JSON": self.http(503, b"busy")}.items():
            self.assertEqual(self.answer_of(raw)[:2], (False, []), why)

    def test_the_real_client_goes_on_without_a_gateway_only_when_none_answers(self):
        busy = self.http(503, b'{"error": "unavailable", "message": "starting"}')
        for why, raw, close in (("unavailable", busy, True), ("closed without a word", b"", True), ("silent", b"", False),
                                ("the text never comes", self.http(200, b"", 17), False)):
            allowed, logged, _ = self.answer_of(raw, close)
            self.assertEqual((allowed, len(logged)), (True, 1), why)
        refusal = self.http(403, b"", 17)                                          # a no counts before its text is there
        self.assertEqual(self.answer_of(refusal, close=False)[:2], (False, []))
        free = socket.create_server(("127.0.0.1", 0))
        port = free.getsockname()[1]
        free.close()
        logged = []
        with unittest.mock.patch.object(disp, "GATEWAY", f"http://127.0.0.1:{port}"), \
                unittest.mock.patch.object(disp, "log", logged.append):
            self.assertTrue(disp.key_allowed(True, 10, is_configured=lambda: True))     # nobody listens
        self.assertEqual(len(logged), 1)

    def test_a_question_that_breaks_is_not_a_missing_gateway(self):
        def breaks():
            raise RuntimeError("made up")
        with unittest.mock.patch.object(threading, "excepthook"):
            self.assertEqual(self.ask(breaks)[:2], ([], []))

    def test_a_key_asks_logind_for_the_next_level(self):
        ran, logged = self.press(self.UP, [("intel_backlight", 4800, 96000)])
        self.assertEqual((ran, logged), ([[*SavedBrightness.SET, "intel_backlight", "9600"]], []))
        self.assertEqual(self.press(self.DOWN, [("intel_backlight", 4800, 96000)]), ([], []))    # at the floor already
        self.assertEqual(self.press(self.UP, [("intel_backlight", 96000, 96000)]), ([], []))

    def test_no_panel_does_nothing_and_logs_nothing(self):
        self.assertEqual(self.press(self.UP, []), ([], []))
        self.assertEqual(self.press(self.DOWN, []), ([], []))

    def test_a_refusal_or_an_unreadable_level_is_one_log_line(self):
        ran, logged = self.press(self.UP, [("intel_backlight", 4800, 96000)], code=1)
        self.assertEqual((len(ran), len(logged)), (1, 1))
        self.assertIn("exit code 1", logged[0])
        ran, logged = self.press(self.UP, [("intel_backlight", "?", 96000)])
        self.assertEqual((len(ran), len(logged)), (0, 1))

    def test_the_program_takes_the_two_fixed_words_and_nothing_after_them(self):
        got = []
        with unittest.mock.patch.object(disp, "brightness_key", lambda up, env: got.append(up) or 0), \
                unittest.mock.patch("sys.stderr"):
            self.assertEqual((disp.main(["brightness-up"]), disp.main(["brightness-down"])), (0, 0))
            self.assertEqual((disp.main(["brightness-up", "100"]), disp.main(["brightness"])), (2, 2))
        self.assertEqual(got, [True, False])

    def test_only_the_two_brightness_keys_work_at_the_lock(self):
        from xml.etree import ElementTree
        rc = ElementTree.fromstring(rd("os/rootfs/layers/desktop-pc/etc/xdg/onemind-labwc/rc.xml").encode())
        locked = {k.get("key"): [dict(a.attrib) for a in k] for k in rc.iter("keybind") if "allowWhenLocked" in k.attrib}
        self.assertEqual(locked, {
            f"XF86MonBrightness{key}": [{"name": "Execute", "command": f"/usr/lib/onemind/onemind-display brightness-{word}"}]
            for key, word in (("Up", "up"), ("Down", "down"))})

    def test_a_held_key_runs_one_step_at_a_time(self):
        # labwc repeats a held key about 25 times a second, also at the lock: flock lets one step run and drops the rest,
        # before Python starts, so holding a key cannot pile up programs.
        lines = [l.strip() for l in rd("os/rootfs/layers/onemind/usr/lib/onemind/onemind-display").splitlines()
                 if l.strip() and not l.startswith("#")]
        run = "/usr/lib/onemind/gateway/venv/bin/python3 -I /usr/lib/onemind/onemind_display.py \"$@\""
        self.assertEqual(lines, ['case "${1:-}" in brightness-up|brightness-down)',
                                 'exec /usr/bin/flock --nonblock "${XDG_RUNTIME_DIR:?}/onemind-brightness.lock" ' + run + " ;;",
                                 'session) exec /usr/bin/python3 -I /usr/lib/onemind/onemind_display.py "$@" ;;',
                                 "esac", "exec " + run])


class IdleDefault(unittest.TestCase):
    """Issue #2384: a box nobody changed locks after 10 minutes without input and before it sleeps."""

    DEFAULT = os.path.join(ROOT, SessionLoop.DEFAULT)

    def test_the_images_file_locks_after_ten_minutes_and_before_sleep_with_the_same_lock(self):
        rules = [l for l in rd(SessionLoop.DEFAULT).splitlines() if l.strip() and not l.startswith("#")]
        self.assertEqual(rules, ["timeout 600 '/usr/lib/onemind/onemind-display lock'",
                                 "before-sleep '/usr/lib/onemind/onemind-display lock'"])
        self.assertEqual(disp.DEFAULT_IDLE, "/usr/share/onemind/display/swayidle.conf")

    def test_the_default_runs_until_the_owner_saves_and_a_saved_never_wins(self):
        with tempfile.TemporaryDirectory() as conf:
            running, _ = disp.commands(conf, idle_default=self.DEFAULT)
            self.assertEqual(running, [["/usr/bin/swayidle", "-w", "-C", self.DEFAULT]])
            self.assertEqual(disp.commands(conf), ([], []))                 # without a default: as before
            with open(os.path.join(conf, "swayidle.conf"), "w") as f:
                f.write("# The owner chose never to lock the screen.\n")
            self.assertEqual(disp.commands(conf, idle_default=self.DEFAULT)[0], [])
            with open(os.path.join(conf, "swayidle.conf"), "w") as f:
                f.write("timeout 180 '/usr/lib/onemind/onemind-display lock'\n")
            self.assertEqual(disp.commands(conf, idle_default=self.DEFAULT)[0],
                             [["/usr/bin/swayidle", "-w", "-C", conf + "/swayidle.conf"]])

    def test_a_missing_state_folder_does_not_stop_the_session(self):
        run = lambda argv, **kw: subprocess.CompletedProcess(argv, 0, stdout="[]", stderr="")
        self.assertFalse(disp.publish({}, out="/nonexistent/onemind-display/outputs.json", run=run))


class DesktopIdle(unittest.TestCase):
    def test_one_swayidle_and_seat_observer_before_output_work(self):
        with tempfile.TemporaryDirectory() as directory:
            ready = os.path.join(directory, "screen-ready")
            conf = os.path.join(directory, "swayidle.conf")
            lock = "'/usr/lib/onemind/onemind-display lock'"
            original = f"timeout 600 {lock}\nbefore-sleep {lock}\ntimeout 900 'wlopm --off *'\n"
            with open(conf, "w") as stream:
                stream.write(original)
            order, children, acknowledgements = [], [], []
            profile = "a" * 32
            active = {"state": "live", "profile": profile, "idle_seconds": 300}
            disabled = {"state": "live", "profile": profile, "idle_seconds": 0}
            seats = iter([active, None, active, disabled, disabled])

            def spawn(argv, env):
                self.assertFalse(any(p.alive for p in children))
                children.append(FakeProc(argv))
                return children[-1]

            with unittest.mock.patch.object(disp, "publish"), unittest.mock.patch.object(disp, "lock_requested"):
                disp.serve(directory, sleep=lambda _: None, spawn=spawn, find=lambda: (directory, "wayland-0"),
                           screens=lambda _: order.append("outputs"), rounds=5, desktop_ready=ready,
                           watch_seat=lambda _: order.append("seat"), read_seat=lambda: next(seats),
                           acknowledge=lambda path, payload, **kw: acknowledgements.append(payload))
            with open(children[0].argv[-1]) as stream:
                self.assertEqual(stream.read(), original.replace("timeout 600", "timeout 300"))
            self.assertEqual(children[1].argv[-1], conf)
            self.assertEqual(acknowledgements, [{"profile": profile, "seconds": 300, "covered": False}])
            self.assertEqual(order, ["seat", "outputs"] * 5)

    def test_kiosk_does_not_query_or_acknowledge_desktop_idle(self):
        abort = lambda *a, **k: self.fail("kiosk requested desktop idle")
        with unittest.mock.patch.object(disp, "publish"):
            disp.serve("/nonexistent", find=lambda: ("/run", "wayland-0"), screens=lambda env: None,
                       rounds=1, sleep=lambda _: None, read_seat=abort, acknowledge=abort)


class PamEndReceipt(unittest.TestCase):
    def test_pam_finds_only_the_verified_seat_after_a_restart(self):
        import io
        from pathlib import Path

        uid = os.getuid()
        with tempfile.TemporaryDirectory() as parent:
            runtime = Path(parent) / str(uid)
            runtime.mkdir(mode=0o700)
            seat = runtime / "onemind-desktop-new"
            seat.mkdir(mode=0o700)
            (seat / "screen-ready").touch(mode=0o600)
            self.assertIsNone(disp.pam_end_receipt(str(runtime), uid))

            receipt = seat / "desktop-end-complete"
            with os.fdopen(os.open(receipt, os.O_WRONLY | os.O_CREAT, 0o600), "w") as file:
                file.write("d" * 32)
            sent = []
            self.assertEqual(disp.unlock(io.BytesIO(b"synthetic password\0"),
                                         post=lambda _path, body: (sent.append(body) or 200, {}),
                                         receipt=lambda: disp.pam_end_receipt(str(runtime), uid)), 0)
            self.assertEqual(sent[0]["completed_end"], "d" * 32)
            (seat / "desktop-ending").touch(mode=0o600)
            self.assertIsNone(disp.pam_end_receipt(str(runtime), uid))
            (seat / "desktop-ending").unlink()
            receipt.chmod(0o644)
            self.assertIsNone(disp.pam_end_receipt(str(runtime), uid))
            receipt.chmod(0o600)
            other = runtime / "onemind-desktop-other"
            other.mkdir(mode=0o700)
            (other / "screen-ready").touch(mode=0o600)
            self.assertIsNone(disp.pam_end_receipt(str(runtime), uid))


class DesktopRestartInterlock(unittest.TestCase):
    def test_switch_keeper_and_restart_do_not_uncover_the_old_compositor(self):
        from pathlib import Path

        native = Path(ROOT) / "os/rootfs/layers/desktop-pc/usr/lib/onemind"
        nonce, grant = "a" * 32, "x" * 43
        with tempfile.TemporaryDirectory() as tmp, unittest.mock.patch.object(sys, "path", [str(native), *sys.path]):
            import onemind_screen_handoff as handoff

            old = Path(tmp) / "onemind-desktop-old"
            fresh = Path(tmp) / "onemind-desktop-new"
            old.mkdir(mode=0o700)
            fresh.mkdir(mode=0o700)
            env = {"ONEMIND_SCREEN_READY": str(old / "screen-ready")}
            new_env = {"ONEMIND_SCREEN_READY": str(fresh / "screen-ready")}
            request = unittest.mock.Mock(return_value=(204, {}))
            with handoff.publication_lock(old / "screen-ready", "desktop-switch-keeper"):
                with self.assertRaises(BlockingIOError):
                    disp.request_desktop_restart(env, nonce, request)
            request.assert_not_called()

            self.assertFalse(disp.request_desktop_restart(env, nonce, lambda *_, **__: (404, {})))
            self.assertTrue(handoff.end_is_clear(old / "screen-ready"))
            self.assertTrue(disp.request_desktop_restart(env, nonce, request))
            self.assertFalse(handoff.end_is_clear(old / "screen-ready"))
            cleanup = unittest.mock.Mock(return_value=True)
            ask = lambda path, _body=None: (200, {"switch": nonce}) if path == handoff.STATE else (204, {})
            self.assertFalse(handoff.prepare_switch(env, nonce, grant, cleanup, ask))
            cleanup.assert_not_called()

            duplicate = lambda *_, **__: (208, {})
            self.assertTrue(disp.request_desktop_restart(env, nonce, duplicate))
            self.assertFalse(handoff.end_is_clear(old / "screen-ready"))
            self.assertTrue(disp.request_desktop_restart(new_env, nonce, duplicate))
            self.assertTrue(handoff.end_is_clear(fresh / "screen-ready"))
            self.assertTrue(handoff.prepare_switch(new_env, nonce, grant, cleanup, ask))
            cleanup.assert_called_once()
