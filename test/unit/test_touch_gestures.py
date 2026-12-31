# SPDX-License-Identifier: Apache-2.0
"""I16: touch gestures. One table in the dashboard, lisgd reads the same rows, and lisgd sees one input node only."""
import os
from pathlib import Path
import re
import runpy
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
LAYER = ROOT / "os/rootfs/layers/desktop-pc"
LISGD = LAYER / "usr/lib/onemind/onemind-lisgd"
DESKTOP = LAYER / "usr/lib/onemind/onemind-desktop"
RULES = LAYER / "usr/lib/udev/rules.d/70-onemind-touchscreen.rules"
GESTURES_TS = ROOT / "dashboard/src/shell/keys/gestures.ts"
KIOSK = ROOT / "os/rootfs/layers/onemind/usr/lib/onemind"
# gestures.ts says which way the finger moves; lisgd names the same swipe by edge and direction.
LIVE_SEAT = {"state": "live", "owner": True, "launch_generation": "a" * 32}
LISGD_CODE = {("left", "right"): ("L", "LR"), ("right", "left"): ("R", "RL"), ("bottom", "up"): ("B", "DU")}


def dashboard_gestures():
    text = GESTURES_TS.read_text()
    rows = re.findall(r"\{ id: '([^']+)', edge: '(\w+)', swipe: '(\w+)', command: '(\w+)'", text)
    assert rows, "no gesture rows found in gestures.ts"
    return rows


class Gestures(unittest.TestCase):
    def setUp(self):
        self.lisgd = runpy.run_path(str(LISGD))

    def test_lisgd_runs_the_same_gestures_as_the_dashboard_table(self):
        expected = {(command, *LISGD_CODE[(edge, swipe)]) for _, edge, swipe, command in dashboard_gestures()}
        self.assertEqual(set(self.lisgd["GESTURES"]), expected)
        self.assertEqual(len(self.lisgd["GESTURES"]), len(dashboard_gestures()))

    def test_no_two_gestures_share_an_edge_and_direction(self):
        pairs = [(edge, swipe) for _, edge, swipe, _ in dashboard_gestures()]
        self.assertEqual(len(set(pairs)), len(pairs))
        codes = [(edge, gesture) for _, edge, gesture in self.lisgd["GESTURES"]]
        self.assertEqual(len(set(codes)), len(codes))

    def test_lisgd_gets_one_input_node_and_only_opens_screens(self):
        argv = self.lisgd["argv"]()
        self.assertEqual(argv[:3], ["/usr/bin/lisgd", "-d", "/dev/input/onemind-touchscreen"])
        self.assertEqual(argv.count("-d"), 1)
        joined = " ".join(argv)
        self.assertNotIn("event", joined)  # never a raw event node, never a glob
        self.assertNotIn("*event", joined)
        commands = [a.split(",", 5)[5] for a in argv if a.startswith("1,")]
        self.assertEqual(len(commands), 3)
        for command in commands:
            self.assertRegex(command, r"^/usr/lib/onemind/onemind-desktop open (launchpad|approvals|spaces)$")
        self.assertNotRegex(joined, r"approve|deny")

    def test_udev_names_and_opens_the_touchscreen_node_only(self):
        rules = [line for line in RULES.read_text().splitlines() if line and not line.startswith("#")]
        action = [line for line in rules if "uaccess" in line]
        self.assertEqual(len(action), 1)
        self.assertIn('SYMLINK+="input/onemind-touchscreen"', action[0])
        text = "\n".join(rules)
        # Every path to the tag first leaves unless this is an input event node that is a touchscreen and not a keyboard.
        self.assertIn('SUBSYSTEM!="input", GOTO=', text)
        self.assertIn('KERNEL!="event[0-9]*", GOTO=', text)
        self.assertIn('ENV{ID_INPUT_TOUCHSCREEN}!="1", GOTO=', text)
        self.assertIn('ENV{ID_INPUT_KEYBOARD}=="1", GOTO=', text)
        self.assertEqual(text.count("uaccess"), 1)
        self.assertNotIn("GROUP=", text)  # no group, no wide mode: only the seat user's ACL
        self.assertNotIn("MODE=", text)
        self.assertTrue(self.lisgd["DEVICE"].endswith(re.search(r'SYMLINK\+="([^"]+)"', action[0]).group(1)))

    def test_lisgd_is_installed_and_started_by_the_labwc_desktop_only(self):
        self.assertIn("lisgd", (ROOT / "os/boards/x86_64-efi/packages-debian.txt").read_text().split())
        self.assertIn("/usr/lib/onemind/onemind-lisgd &", (LAYER / "etc/xdg/onemind-labwc/autostart").read_text())
        self.assertNotIn("lisgd", DESKTOP.read_text())  # the cage kiosk never starts it
        self.assertTrue(os.access(LISGD, os.X_OK))

    def test_without_a_touchscreen_lisgd_leaves_quietly(self):
        with patch.dict(self.lisgd["main"].__globals__, {"DEVICE": "/nonexistent/touch"}), \
                patch("time.sleep"), patch("os.execv") as execv:
            self.assertEqual(self.lisgd["main"](), 0)
            execv.assert_not_called()

    def test_with_a_touchscreen_lisgd_starts(self):
        with tempfile.TemporaryDirectory() as tmp:
            node = Path(tmp) / "touch"
            node.touch()
            with patch.dict(self.lisgd["main"].__globals__, {"DEVICE": str(node)}), patch("os.execv") as execv:
                self.lisgd["main"]()
            self.assertEqual(execv.call_args.args[0], "/usr/bin/lisgd")


class OpenCommand(unittest.TestCase):
    def setUp(self):
        with patch.object(sys, "path", [str(KIOSK), *sys.path]):
            self.desktop = runpy.run_path(str(DESKTOP))

    def seat(self, *, unlocked):
        """The environment of a desktop session whose person is signed in, and its unlocked mark when it has one."""
        folder = tempfile.TemporaryDirectory(prefix="onemind-desktop-")
        self.addCleanup(folder.cleanup)
        ready = Path(folder.name) / "screen-ready"
        if unlocked:
            ready.touch()
        return {"ONEMIND_DESKTOP_MODE": "desktop", "ONEMIND_SCREEN_READY": str(ready)}

    def test_open_hands_a_dashboard_address_to_the_running_browser(self):
        main = self.desktop["main"]

        class Handed(Exception):
            pass

        calls = []

        def hand_over(path, args):
            calls.append(args)
            raise Handed  # a real execv never returns

        env = {"ONEMIND_DESKTOP_PROFILE": "/run/user/965/x/browser", "XDG_RUNTIME_DIR": "/run/user/965"}
        url = "http://localhost:8080/approvals?kiosk=1"
        # The desktop opens it only with the screen unlocked and a live seat; the kiosk has neither.
        for mode, session, seat in (("desktop", self.seat(unlocked=True), LIVE_SEAT),
                                    ("kiosk", {"ONEMIND_DESKTOP_MODE": "kiosk"}, None)):
            with patch.object(sys, "argv", [str(DESKTOP), "open", "approvals"]), \
                    patch.dict(os.environ, {**env, **session}), \
                    patch.dict(main.__globals__, launch_seat=Mock(return_value=seat),
                               profile_browsers=Mock(return_value=[4711])), \
                    patch("os.geteuid", return_value=965), patch("os.execv", side_effect=hand_over):
                with self.assertRaises(Handed):
                    main()
            args = calls[-1]
            self.assertEqual(args[0], "/usr/bin/chromium")
            self.assertIn("--user-data-dir=/run/user/965/x/browser", args)
            self.assertNotIn("--no-sandbox", args)
            if mode == "kiosk":
                self.assertEqual(args[-2:], ["--kiosk", url])
            else:
                self.assertIn(f"--app={url}&waybar=1", args)

    def test_a_locked_desktop_opens_nothing(self):
        main = self.desktop["main"]
        for unlocked, seat in ((False, LIVE_SEAT), (True, None), (True, {**LIVE_SEAT, "state": "locked"})):
            env = {"ONEMIND_DESKTOP_PROFILE": "/run/user/965/x/browser", **self.seat(unlocked=unlocked)}
            for screen in self.desktop["OPEN"]:
                with self.subTest(unlocked=unlocked, seat=seat, screen=screen), \
                        patch.object(sys, "argv", [str(DESKTOP), "open", screen]), patch.dict(os.environ, env), \
                        patch.dict(main.__globals__, launch_seat=Mock(return_value=seat)), \
                        patch("os.geteuid", return_value=965), patch("os.execv") as execv:
                    with self.assertRaises(SystemExit):
                        main()
                    execv.assert_not_called()

    def test_only_the_known_screens_can_be_opened(self):
        url = self.desktop["open_url"]
        self.assertEqual(url("launchpad"), "http://localhost:8080/?kiosk=1&open=launchpad")
        self.assertEqual(url("spaces"), "http://localhost:8080/spaces?kiosk=1")
        self.assertEqual(url("sign-out"), "http://localhost:8080/?kiosk=1&open=sign-out")
        for bad in ("approve", "http://evil.example/", "../x", ""):
            with self.assertRaises(SystemExit) as refused:
                url(bad)
            self.assertEqual(str(refused.exception), "Usage: onemind-desktop open " + "|".join(self.desktop["OPEN"]))
        ids = {command for _, _, _, command in dashboard_gestures()}
        # The gestures' screens, and sign-out, which no finger opens.
        self.assertNotIn("sign-out", ids)
        self.assertEqual(set(self.desktop["OPEN"]), ids | {"sign-out"})
        # The bar opens no screen by itself: a press is one word for OneMind's page, whose own menu has Sign out.
        bar = (LAYER / "etc/xdg/waybar/onemind.conf").read_text()
        self.assertNotIn("onemind-desktop", bar)
        self.assertIn('"on-click": "echo onemind 1<>$XDG_RUNTIME_DIR/onemind-bar/press"', bar)


if __name__ == "__main__":
    unittest.main()
