# SPDX-License-Identifier: Apache-2.0
"""The PC desktop keeps the kiosk's local sign-in and isolates browser state."""
import configparser
import os
from pathlib import Path
import runpy
import sys
import tempfile
import tomllib
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
LAYERS = ROOT / "os/rootfs/layers"
LAYER = LAYERS / "desktop-pc"
LAUNCHER = LAYER / "usr/lib/onemind/onemind-desktop"
KIOSK = LAYERS / "onemind/usr/lib/onemind"


class Desktop(unittest.TestCase):
    def setUp(self):
        with patch.object(sys, "path", [str(KIOSK), *sys.path]):
            self.launcher = runpy.run_path(str(LAUNCHER))

    def test_browser_modes_keep_the_loopback_and_idle_lock(self):
        args = self.launcher["browser_args"]
        profile = Path("/run/user/965/session/browser")
        desktop = args(profile, kiosk=False)
        self.assertIn("--app=http://127.0.0.1:8080/?kiosk=1", desktop)
        self.assertIn("--start-maximized", desktop)
        self.assertIn("--class=onemind-dashboard", desktop)
        kiosk = args(profile, kiosk=True)
        self.assertEqual(kiosk[-2:], ["--kiosk", "http://127.0.0.1:8080/?kiosk=1"])
        for command in (desktop, kiosk):
            self.assertIn(f"--user-data-dir={profile}", command)
            self.assertIn("--incognito", command)
            self.assertIn("--ozone-platform=wayland", command)
            self.assertIn("--disable-background-networking", command)
            self.assertNotIn("--no-sandbox", command)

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
        self.assertIn("COPY os/rootfs/layers/desktop-pc/ /tmp/onemind/desktop-pc/", rootfs)
        scripts = list((ROOT / "os/boards").glob("*/post-install.sh"))
        installers = [p.parent.name for p in scripts if "cp -a /tmp/onemind/desktop-pc/. /" in p.read_text()]
        self.assertEqual(installers, ["x86_64-efi"])
        desktop_pkgs = {"labwc", "greetd", "waybar", "fuzzel", "mako-notifier",
                        "xdg-desktop-portal", "xdg-desktop-portal-wlr", "wayvnc", "squeekboard",
                        "pipewire", "wireplumber"}
        pc_pkgs = (ROOT / "os/boards/x86_64-efi/packages-debian.txt").read_text()
        self.assertLessEqual(desktop_pkgs, set(pc_pkgs.split()))


if __name__ == "__main__":
    unittest.main()
