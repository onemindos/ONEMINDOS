# SPDX-License-Identifier: Apache-2.0
"""The PC desktop keeps the kiosk's local sign-in and isolates browser state."""
import configparser
import os
from pathlib import Path
import runpy
import subprocess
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
        self.assertIn("--app=http://localhost:8080/?kiosk=1", desktop)
        self.assertIn("--start-maximized", desktop)
        self.assertIn("--class=onemind-dashboard", desktop)
        kiosk = args(profile, kiosk=True)
        self.assertEqual(kiosk[-2:], ["--kiosk", "http://localhost:8080/?kiosk=1"])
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

        def run(argv, *, env, check):
            seen.append(argv)
            return type("ProcessResult", (), {"returncode": 0})()

        with patch("subprocess.run", side_effect=run), patch("os.execve") as execve:
            self.assertEqual(self.launcher["launch"]("browser", ["https://example.org"], env), 0)
        execve.assert_not_called()
        argv = seen[0]
        self.assertEqual(argv[:3], ["/usr/bin/systemd-run", "--user", "--collect"])
        self.assertIn("--property=UMask=0027", argv)  # worklist 60: the gateway can read what it saves for quarantine
        self.assertIn("--setenv=WAYLAND_DISPLAY=wayland-0", argv)
        self.assertIn("--setenv=HOME=/home/onemind-kiosk", argv)
        self.assertFalse(any("ONEMIND_DESKTOP_PROFILE" in a for a in argv))    # the dashboard's private profile stays its own
        self.assertEqual(argv[argv.index("--") + 1], "/usr/bin/chromium")

    def test_without_a_user_manager_the_app_still_opens(self):
        def run(argv, *, env, check):
            return type("ProcessResult", (), {"returncode": 1})()

        with patch("subprocess.run", side_effect=run), patch("os.execve") as execve:
            self.launcher["launch"]("terminal", [], {"HOME": "/home/onemind-kiosk"})
        execve.assert_called_once()
        self.assertEqual(execve.call_args.args[0], "/usr/bin/foot")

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
        bar = (LAYER / "etc/xdg/waybar/onemind.conf").read_text()
        rc = (LAYER / "etc/xdg/onemind-labwc/rc.xml").read_text()
        for app in ("files", "terminal", "browser"):
            self.assertIn(f'"on-click": "/usr/lib/onemind/onemind-desktop {app}"', bar)
            self.assertIn(f'command="/usr/lib/onemind/onemind-desktop {app}"', rc)
        foot = (LAYER / "etc/xdg/onemind-foot/foot.ini").read_text()
        self.assertIn("shell=/usr/lib/onemind/onemind-shell", foot.splitlines())
        gtk = configparser.ConfigParser()
        gtk.read(LAYER / "etc/xdg/gtk-3.0/settings.ini")
        self.assertEqual(gtk["Settings"]["gtk-theme-name"], "OneMind")
        self.assertTrue((LAYER / "usr/share/themes/OneMind/gtk-3.0/gtk.css").is_file())

    def test_the_bar_is_decluttered_and_launches_the_everyday_apps_with_vendored_icons(self):
        """Founder 2026-12-06: a decluttered top bar and a dock of Files, Terminal, Browser and the dashboard."""
        import json
        text = (LAYER / "etc/xdg/waybar/onemind.conf").read_text()
        bar = json.loads("\n".join(line for line in text.splitlines() if not line.lstrip().startswith("//")))
        shown = []
        for key in ("modules-left", "modules-center", "modules-right"):
            for module in bar[key]:
                shown += bar[module]["modules"] if module.startswith("group/") else [module]
        # Only what matters: launchers, running windows, network, alerts, time, sign out. No battery, sound, "Local".
        self.assertEqual(shown, ["image#dashboard", "wlr/taskbar", "image#apps", "image#files", "image#terminal",
                                 "image#browser", "network", "image#alerts", "clock", "image#session"])
        for gone in ("battery", "wireplumber", "custom/local", "custom/onemind"):
            self.assertNotIn(gone, shown)
            self.assertNotIn(f'"{gone}"', text)
        self.assertLessEqual(len(shown), 10)
        commands = {name: bar[name]["on-click"] for name in shown if name.startswith("image#")}
        self.assertEqual(commands["image#dashboard"], "/usr/lib/onemind/onemind-desktop dashboard")
        self.assertEqual(commands["image#apps"], "/usr/bin/fuzzel")
        self.assertEqual(commands["image#alerts"], "/usr/bin/makoctl restore")
        # Debian-native tools only: every command runs a packaged binary or OneMind's own launcher.
        packages = (ROOT / "os/boards/x86_64-efi/packages-debian.txt").read_text()
        for exe in ("fuzzel", "makoctl"):
            self.assertTrue(exe in packages or "mako-notifier" in packages)
        # Every icon the bar names is a vendored SVG on the image, none is fetched, and none sits unused.
        icons = LAYER / "usr/share/onemind/icons"
        paths = {name: bar[name]["path"] for name in shown if name.startswith("image#")}
        for path in paths.values():
            self.assertTrue(path.startswith("/usr/share/onemind/icons/") and path.endswith(".svg"), path)
            svg = (icons / Path(path).name).read_text()
            self.assertTrue(svg.startswith('<svg xmlns="http://www.w3.org/2000/svg"'))
            self.assertNotRegex(svg, r"(?i)https?://(?!www\.w3\.org/2000/svg)|<script|<image|xlink:href")
        self.assertEqual({p.name for p in icons.glob("*.svg")}, {Path(p).name for p in paths.values()})
        self.assertIn("MIT License", (icons / "LICENSE").read_text())
        self.assertIn("Phosphor", (icons / "LICENSE").read_text())
        # The same style sheet sizes the buttons for touch.
        self.assertIn("min-width: 48px", (LAYER / "etc/xdg/waybar/onemind.css").read_text())
        # The dashboard is also an entry in the launcher (fuzzel), with the same icon.
        entry = configparser.ConfigParser(interpolation=None)
        entry.read(LAYER / "usr/local/share/applications/onemind-dashboard.desktop")
        self.assertEqual(entry["Desktop Entry"]["Exec"], "/usr/lib/onemind/onemind-desktop dashboard")
        self.assertTrue((icons / Path(entry["Desktop Entry"]["Icon"]).name).is_file())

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


if __name__ == "__main__":
    unittest.main()
