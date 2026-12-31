# SPDX-License-Identifier: Apache-2.0
"""UX-07 (#242 part 2): kiosk mode. plan() is a pure function of which programs the image has; the units
and the CLI share one flag file, so a test pins them to each other."""
import importlib.util, os, re, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LIB = os.path.join(ROOT, "os", "rootfs", "layers", "onemind", "usr", "lib")
spec = importlib.util.spec_from_file_location("onemind_kiosk", os.path.join(LIB, "onemind", "onemind_kiosk.py"))
k = importlib.util.module_from_spec(spec)
spec.loader.exec_module(k)


def read(*p):
    with open(os.path.join(LIB, *p)) as f:
        return f.read()


def have(*names):
    return lambda n: f"/usr/bin/{n}" if n in names else None


class Plan(unittest.TestCase):
    def test_cage_around_chromium_on_the_local_gateway(self):
        argv = k.plan(have("cage", "chromium"))
        self.assertEqual(argv[:3], ["/usr/bin/cage", "--", "/usr/bin/chromium"])
        self.assertEqual(argv[-1], "http://localhost:8080/?kiosk=1")     # the dashboard's forced-idle-lock marker
        self.assertIn("--kiosk", argv)
        self.assertIn("--incognito", argv)             # nothing saved: no token or cookie survives the session
        self.assertIn("--user-data-dir=/run/onemind-kiosk/profile", argv)   # tmpfs, gone at stop

    def test_firefox_is_the_second_choice(self):
        argv = k.plan(have("cage", "firefox-esr"))
        self.assertEqual(argv[2], "/usr/bin/firefox-esr")
        self.assertIn("--private-window", argv)

    def test_without_cage_or_a_browser_the_text_screen_is_the_fallback(self):
        self.assertIsNone(k.plan(have("chromium")))
        self.assertIsNone(k.plan(have("cage")))
        self.assertIsNone(k.plan(have()))

    def test_flag_file_decides(self):
        import tempfile
        with tempfile.TemporaryDirectory() as root:
            self.assertFalse(k.enabled(root))
            os.makedirs(os.path.join(root, "data", "onemind", "kiosk"))
            open(os.path.join(root, "data", "onemind", "kiosk", "enabled"), "w").close()
            self.assertTrue(k.enabled(root))


class Monitor(unittest.TestCase):
    def sysfs(self, root, statuses):
        for name, status in statuses.items():
            d = os.path.join(root, "sys", "class", "drm", name)
            os.makedirs(d)
            with open(os.path.join(d, "status"), "w") as f:
                f.write(status + "\n")

    def test_a_connected_connector_is_a_monitor(self):
        import tempfile
        with tempfile.TemporaryDirectory() as root:
            self.assertFalse(k.monitor_connected(root))            # no GPU output at all (a server, QEMU -vga none)
            self.sysfs(root, {"card0-HDMI-A-1": "disconnected", "card0-eDP-1": "unknown"})
            self.assertFalse(k.monitor_connected(root))
            self.sysfs(root, {"card1-DP-2": "connected"})
            self.assertTrue(k.monitor_connected(root))

    def test_no_monitor_runs_the_text_screen_until_one_is_plugged_in(self):
        class Child:
            def __init__(self):
                self.stopped = False
            def poll(self):
                return 0 if self.stopped else None
            def terminate(self):
                self.stopped = True
            def wait(self, timeout=None):
                return 0
        child, spawned, answers = Child(), [], iter([False, False, True])
        rc = k.text_screen_until_monitor("/usr/lib/onemind/onemind_screen.py", connected=lambda: next(answers),
                                         spawn=lambda argv: spawned.append(argv) or child, sleep=lambda s: None)
        self.assertEqual(rc, 1)                       # systemd restarts the unit, which now opens the browser
        self.assertTrue(spawned[0][-1].endswith("onemind_screen.py"))
        self.assertTrue(child.stopped)                # the text screen does not outlive the switch

    def test_the_fallback_line_is_the_one_the_battery_reads(self):
        fb = importlib.util.spec_from_file_location("firstboot", os.path.join(ROOT, "test", "qemu", "firstboot.py"))
        src = open(fb.origin).read()
        self.assertIn(k.NO_MONITOR, src)              # F34 (CRITERIA-FIRSTBOOT.md section 27)


class PanelGpu(unittest.TestCase):
    """Live bug #1849: wlroots must use only the GPU that drives a connected panel (WLR_DRM_DEVICES)."""

    def box(self, root, statuses, cards):
        Monitor.sysfs(self, root, statuses)
        os.makedirs(os.path.join(root, "dev", "dri"), exist_ok=True)
        for card in cards:
            open(os.path.join(root, "dev", "dri", card), "w").close()

    def test_the_card_with_the_connected_panel_is_the_only_one(self):
        import tempfile
        with tempfile.TemporaryDirectory() as root:
            # The Dell Inspiron 24 7459: the Intel card drives the eDP panel, the NVIDIA card (nouveau) has nothing on.
            self.box(root, {"card0-HDMI-A-1": "disconnected", "card1-eDP-1": "connected", "card1-HDMI-A-2": "disconnected"},
                     ["card0", "card1"])
            self.assertEqual(k.panel_cards(root), ["/dev/dri/card1"])
            self.assertEqual(k.drm_env({}, root), {"WLR_DRM_DEVICES": "/dev/dri/card1"})

    def test_several_connected_cards_are_listed_in_card_order(self):
        import tempfile
        with tempfile.TemporaryDirectory() as root:
            self.box(root, {"card10-DP-1": "connected", "card2-HDMI-A-1": "connected", "card2-DP-3": "connected"},
                     ["card2", "card10"])
            self.assertEqual(k.drm_env({}, root), {"WLR_DRM_DEVICES": "/dev/dri/card2:/dev/dri/card10"})

    def test_no_connected_card_or_a_set_variable_keeps_todays_behaviour(self):
        import tempfile
        with tempfile.TemporaryDirectory() as root:
            self.assertEqual(k.drm_env({}, root), {})                      # no DRM output at all
            self.box(root, {"card0-eDP-1": "unknown", "card1-DP-1": "disconnected"}, ["card0", "card1"])
            self.assertEqual(k.drm_env({}, root), {})
            self.box(root, {"card3-DP-1": "connected"}, [])                 # no device node: not offered
            self.assertEqual(k.drm_env({}, root), {})
            self.box(root, {"card4-DP-1": "connected"}, ["card4"])
            self.assertEqual(k.drm_env({"WLR_DRM_DEVICES": "/dev/dri/card0"}, root), {})   # the person's choice wins

    def test_the_kiosk_hands_the_choice_to_cage(self):
        src = read("onemind", "onemind_kiosk.py")
        self.assertIn("env.update(drm_env(env))", src)
        self.assertLess(src.index("env.update(drm_env(env))"), src.index("os.execve(argv[0], argv, env)"))


class BrowserPolicy(unittest.TestCase):
    """Chromium's managed policy: only the local gateway, no devtools, downloads, files, printing or saved passwords."""
    # Dashboard units bind the lockdown over the ordinary handoff-file block.
    PATH = os.path.join(ROOT, "os", "rootfs", "layers", "onemind", "usr", "lib", "onemind", "chromium-kiosk", "onemind-kiosk.json")
    MANAGED = os.path.join(ROOT, "os", "rootfs", "layers", "onemind", "etc", "chromium", "policies", "managed")
    BIND = ("BindReadOnlyPaths=/usr/lib/onemind/chromium-kiosk/onemind-kiosk.json:"
            "/etc/chromium/policies/managed/onemind-kiosk.json")

    def test_every_unit_that_shows_the_dashboard_binds_the_lockdown(self):
        # The ordinary browser's only restriction here is the handoff file block.
        import json
        with open(os.path.join(self.MANAGED, "onemind-kiosk.json")) as f:
            self.assertEqual(json.load(f), {"URLBlocklist": ["file:///run/onemind-session/handoff/start.html"]})
        self.assertIn(self.BIND, read("systemd", "system", "onemind-kiosk.service").splitlines())
        greetd = os.path.join(ROOT, "os", "rootfs", "layers", "desktop-pc", "usr", "lib", "systemd", "system", "greetd.service")
        with open(greetd) as f:
            self.assertIn(self.BIND, f.read().splitlines())
        # Only two programs in the layers start Chromium: the kiosk launcher (run by onemind-kiosk.service) and
        # onemind-desktop (run by greetd's sessions; its regular browser goes through the user manager on purpose,
        # test_desktop_pc.py). A new one must be added here together with the bind in its unit.
        starters = set()
        for layer in ("onemind", "desktop-pc"):
            for dirpath, _, names in os.walk(os.path.join(ROOT, "os", "rootfs", "layers", layer)):
                for name in names:
                    try:
                        with open(os.path.join(dirpath, name), encoding="utf-8") as f:
                            text = f.read()
                    except (UnicodeDecodeError, OSError):
                        continue
                    if "/usr/bin/chromium" in text or '("chromium",' in text:
                        starters.add(name)
        self.assertEqual(starters, {"onemind_kiosk.py", "onemind-desktop"})
        self.assertIn("ExecStart=/usr/lib/onemind/onemind-kiosk", read("systemd", "system", "onemind-kiosk.service"))

    def test_the_image_checks_the_exact_ordinary_policy_and_explains_a_mismatch(self):
        import json
        import subprocess
        import sys
        from pathlib import Path
        from tempfile import TemporaryDirectory

        board = Path(ROOT) / "os/boards/x86_64-efi/post-install.sh"
        script = board.read_text(encoding="utf-8").split("<<'PY_CHROMIUM_POLICY'\n", 1)[1].split("\nPY_CHROMIUM_POLICY", 1)[0]
        with open(os.path.join(self.MANAGED, "onemind-kiosk.json"), encoding="utf-8") as policy:
            exact = json.load(policy)
        with TemporaryDirectory() as directory:
            policy = Path(directory) / "ordinary.json"
            for contents, valid in ((exact, True), ({}, False),
                                    ({"URLBlocklist": [*exact["URLBlocklist"], "file://*"]}, False),
                                    ({**exact, "AllowFileSelectionDialogs": False}, False)):
                with self.subTest(valid=valid, contents=contents):
                    policy.write_text(json.dumps(contents, indent=2), encoding="utf-8")
                    result = subprocess.run([sys.executable, "-I", "-c", script, str(policy)],
                                            capture_output=True, text=True, check=False, timeout=10)
                    self.assertEqual(result.returncode, 0 if valid else 1)
                    if not valid:
                        self.assertIn(f"found {contents!r}", result.stderr)

    def test_the_privacy_settings_apply_to_every_chromium(self):
        # The no-call-out half stays image-wide, so the desktop's regular browser makes no background calls either.
        import json
        with open(os.path.join(self.MANAGED, "onemind-privacy.json")) as f:
            pol = json.load(f)
        with open(self.PATH) as f:
            kiosk = json.load(f)
        for key in ("MetricsReportingEnabled", "UrlKeyedAnonymizedDataCollectionEnabled", "SafeBrowsingProtectionLevel",
                    "ComponentUpdatesEnabled", "TranslateEnabled", "SpellcheckEnabled", "SearchSuggestEnabled",
                    "AlternateErrorPagesEnabled", "NetworkPredictionOptions", "BackgroundModeEnabled",
                    "DefaultBrowserSettingEnabled", "PromotionalTabsEnabled", "SyncDisabled", "BrowserSignin", "DnsOverHttpsMode"):
            self.assertEqual(pol[key], kiosk[key], key)
        for key in ("URLBlocklist", "URLAllowlist", "DownloadRestrictions", "AllowFileSelectionDialogs"):
            self.assertNotIn(key, pol)

    def test_the_kiosk_origin_can_hold_a_passkey(self):
        # Founder "Not built" list: passkeys on the Dell's screen. WebAuthn refuses an IP address as the relying
        # party ID, so the kiosk must open a host name that is a secure context without a certificate: localhost.
        from urllib.parse import urlsplit
        host = urlsplit(k.KIOSK_URL).hostname
        self.assertEqual(host, "localhost")
        import ipaddress
        with self.assertRaises(ValueError):
            ipaddress.ip_address(host)

    def test_policy_ships_and_locks_the_browser_down(self):
        import json
        with open(self.PATH) as f:
            pol = json.load(f)
        self.assertEqual(pol["URLBlocklist"], ["*", "chrome://*", "file://*", "javascript://*"])
        # Live bug #1849 (x86 lab, 2026-12-08): Chromium's URL filter has no path wildcard, so the two "/*" entries
        # match nothing and the dashboard showed "This page is blocked". The plain origins match every path under them.
        # Allow exactly two local files: the starting page and the one-time hand-over form. Other files stay blocked.
        self.assertEqual(pol["URLAllowlist"], ["http://localhost:8080/*", "http://127.0.0.1:8080/*",
                                               "http://localhost:8080", "http://127.0.0.1:8080",
                                               "file:///usr/share/onemind/screen/starting.html",
                                               "file:///run/onemind-session/handoff/start.html"])
        from urllib.parse import urlsplit
        origin = "{0.scheme}://{0.netloc}".format(urlsplit(k.KIOSK_URL))
        self.assertIn(origin, [e for e in pol["URLAllowlist"] if "*" not in e])
        self.assertTrue(k.KIOSK_URL.startswith(pol["URLAllowlist"][0].rstrip("*")))
        self.assertEqual({key: pol[key] for key in ("DeveloperToolsAvailability", "AllowFileSelectionDialogs", "DownloadRestrictions",
                                                    "BrowserGuestModeEnabled", "PrintingEnabled", "PasswordManagerEnabled", "BrowserSignin")},
                         {"DeveloperToolsAvailability": 2, "AllowFileSelectionDialogs": False, "DownloadRestrictions": 3,
                          "BrowserGuestModeEnabled": False, "PrintingEnabled": False, "PasswordManagerEnabled": False, "BrowserSignin": 0})

    def test_the_dashboards_window_may_open_an_apps_own_address(self):
        # An installed app opens at http://<id>.localhost:8080 in a pop-up of the dashboard's browser, which runs under
        # this lockdown. Chromium's filter format: a host without a leading dot also matches the names under it, and the
        # port must be the same (components/url_matcher/url_util.cc, FilterToComponents). So the plain entry is enough.
        import json
        with open(self.PATH) as f:
            pol = json.load(f)
        self.assertIn("http://localhost:8080", pol["URLAllowlist"])
        for name in ("onemind-privacy.json", "onemind-kiosk.json"):
            with open(os.path.join(self.MANAGED, name)) as f:
                pol.update(json.load(f))
        # No policy forbids pop-ups, so Chromium's default holds: a pop-up from the person's own click opens. One address may
        # open one without a click in the page, OneMind's own page: the click was in the bar (panelWindow.ts). An entry without
        # "[*.]" is that host alone, so no app under it (http://<id>.localhost:8080) may.
        self.assertEqual({key: pol[key] for key in pol if "Popup" in key}, {"PopupsAllowedForUrls": ["http://localhost:8080"]})

    def test_the_browser_makes_no_background_calls_out(self):
        # C-10 (final review 2), offline first and sovereign ownership: no metrics, no Safe Browsing lookups,
        # no component updates, no translate, spelling or search suggestions, no default-browser check.
        import json
        with open(self.PATH) as f:
            pol = json.load(f)
        want = {"MetricsReportingEnabled": False, "UrlKeyedAnonymizedDataCollectionEnabled": False,
                "SafeBrowsingProtectionLevel": 0, "ComponentUpdatesEnabled": False, "TranslateEnabled": False,
                "SpellcheckEnabled": False, "SearchSuggestEnabled": False, "AlternateErrorPagesEnabled": False,
                "NetworkPredictionOptions": 2, "BackgroundModeEnabled": False, "DefaultBrowserSettingEnabled": False,
                "PromotionalTabsEnabled": False, "SyncDisabled": True, "DnsOverHttpsMode": "off"}
        self.assertEqual({key: pol.get(key) for key in want}, want)
        argv = k.plan(have("cage", "chromium"))
        for flag in ("--disable-background-networking", "--disable-component-update", "--disable-domain-reliability",
                     "--disable-sync", "--no-pings", "--no-default-browser-check", "--no-first-run"):
            self.assertIn(flag, argv)
        features = [a for a in argv if a.startswith("--disable-features=")]
        self.assertEqual(len(features), 1)      # Chromium keeps only the last one, so they must be in one flag
        self.assertIn("Translate", features[0].split("=", 1)[1].split(","))

    def test_the_layer_is_copied_into_the_image(self):
        with open(os.path.join(ROOT, "os", "rootfs", "Containerfile")) as f:
            self.assertIn("COPY --from=image-context /image-context/layers/onemind/ /", f.read())


class Environment(unittest.TestCase):
    def test_the_browser_writes_only_to_the_runtime_dir(self):
        env = k.environment({"PATH": "/usr/bin", "HOME": "/nonexistent"})
        self.assertEqual(env["PATH"], "/usr/bin")
        for key in ("HOME", "XDG_RUNTIME_DIR", "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME"):
            self.assertTrue(env[key].startswith("/run/onemind-kiosk"), key)

    def test_chromium_runs_on_wayland_under_cage(self):
        self.assertIn("--ozone-platform=wayland", k.plan(have("cage", "chromium")))


class DefaultOn(unittest.TestCase):
    """Founder decision 2026-11-28: the screen boards ship cage and Chromium, so first boot switches the kiosk on."""
    SCREEN = ("x86_64-efi", "rpi5")

    def words(self, path):
        import re
        with open(path) as f:
            return re.sub(r"#.*", "", f.read()).split()

    def test_screen_boards_ship_the_compositor_and_the_browser(self):
        for b in self.SCREEN:
            w = self.words(os.path.join(ROOT, "os", "boards", b, "packages-debian.txt"))
            self.assertTrue({"cage", "chromium", "libegl-mesa0", "libgl1-mesa-dri"} <= set(w), b)
            with open(os.path.join(ROOT, "os", "boards", b, "post-install.sh")) as f:
                self.assertIn("test -x /usr/bin/cage && test -x /usr/bin/chromium", f.read())

    def test_no_other_board_ships_them(self):
        import glob
        for path in glob.glob(os.path.join(ROOT, "os", "boards", "*", "packages-*.txt")) + \
                glob.glob(os.path.join(ROOT, "os", "rootfs", "packages", "*.txt")):
            if os.path.basename(os.path.dirname(path)) in self.SCREEN and path.endswith("packages-debian.txt"):
                continue
            self.assertFalse({"cage", "chromium"} & set(self.words(path)), path)

    def test_the_compositor_first_boot_looks_for_is_cage(self):
        src = read("onemind", "onemind_firstboot.py")
        self.assertIn('KIOSK_COMPOSITOR = "/usr/bin/cage"', src)
        self.assertIn('j("data", "onemind", "kiosk", "enabled")', src)       # the same flag as the units
        self.assertEqual(k.FLAG, "/data/onemind/kiosk/enabled")

    def test_both_screen_units_wait_for_first_boot(self):
        for unit in ("onemind-kiosk.service", "onemind-screen.service"):
            after = [l for l in read("systemd", "system", unit).splitlines() if l.startswith("After=")]
            self.assertIn("onemind-firstboot.service", " ".join(after), unit)


class NeverBlank(unittest.TestCase):
    """Issue #2347: the all-in-one showed Chromium's "localhost" error page at first boot (the launcher waited 60 s,
    then opened the gateway once). Now the browser opens the starting page in the image when the gateway is late; the
    page asks /healthz every second and opens the dashboard the moment it answers."""
    PAGE = os.path.join(ROOT, "os", "rootfs", "layers", "onemind", "usr", "share", "onemind", "screen", "starting.html")
    POLICY = os.path.join(ROOT, "os", "rootfs", "layers", "onemind", "usr", "lib", "onemind", "chromium-kiosk",
                          "onemind-kiosk.json")

    def page(self):
        with open(self.PAGE, encoding="utf-8") as f:
            return f.read()

    def test_a_late_gateway_opens_the_starting_page_and_a_ready_one_the_dashboard(self):
        self.assertEqual(k.start_url(True), k.KIOSK_URL)
        self.assertEqual(k.start_url(False), k.STARTING_URL)
        self.assertEqual(k.plan(have("cage", "chromium"), url=k.STARTING_URL)[-1], k.STARTING_URL)
        self.assertEqual(k.plan(have("cage", "firefox-esr"), url=k.STARTING_URL)[-1], k.STARTING_URL)

    def test_the_starting_page_is_in_the_image_and_leads_to_the_kiosk_dashboard(self):
        from urllib.parse import parse_qs, urlsplit
        u = urlsplit(k.STARTING_URL)
        self.assertEqual((u.scheme, u.netloc, u.path), ("file", "", k.STARTING_PAGE))
        self.assertEqual(parse_qs(u.query)["next"], ["/?kiosk=1"])            # the forced-idle-lock marker survives
        self.assertTrue(os.path.isfile(self.PAGE))
        self.assertEqual(k.STARTING_PAGE, "/" + os.path.relpath(self.PAGE, os.path.join(ROOT, "os", "rootfs", "layers",
                                                                                       "onemind")))

    def test_the_policy_allows_only_the_starting_page_and_handoff_file(self):
        import json
        with open(self.POLICY) as f:
            pol = json.load(f)
        files = [e for e in pol["URLAllowlist"] if e.startswith("file:")]
        self.assertEqual(files, ["file://" + k.STARTING_PAGE, "file:///run/onemind-session/handoff/start.html"])
        self.assertIn("file://*", pol["URLBlocklist"])

    def test_the_page_asks_the_local_gateway_until_it_answers(self):
        src = self.page()
        self.assertIn('var GATEWAY = "http://localhost:8080";', src)
        self.assertIn('fetch(GATEWAY + "/healthz"', src)
        self.assertIn("location.replace(GATEWAY + next)", src)
        self.assertIn("setTimeout(ask, 1000)", src)                             # no last try: it never gives up
        import re
        # Nothing is loaded from anywhere: no external script, style, font or picture, and no other address.
        self.assertEqual(set(re.findall(r"https?://[^\s\"'<>]+", src)), {"http://localhost:8080/healthz",
                                                                         "http://localhost:8080"})
        self.assertNotRegex(src, r"<(link|img|iframe|object|embed)\b|src=")

    def test_the_next_page_can_only_be_a_path_on_the_gateway(self):
        import re
        js = re.search(r"if \(!/(.+)/\.test\(next\)\) next = \"/\";", self.page()).group(1)
        rule = re.compile(js.replace("\\/", "/"))
        for ok in ("/", "/?kiosk=1", "/setup?x=1&y=2", "/a%2Fb"):
            self.assertTrue(rule.fullmatch(ok), ok)
        for bad in ("//evil.example", "http://evil.example", "javascript:alert(1)", "/a b", "/\\evil", "", "?x"):
            self.assertIsNone(rule.fullmatch(bad), bad)

    def test_the_launchers_wait_a_few_seconds_at_most(self):
        src = read("onemind", "onemind_kiosk.py")
        self.assertIn("argv = plan(url=start_url(wait_for_gateway(tries=READY_TRIES)))", src)
        self.assertLessEqual(k.READY_TRIES, 10)
        main = src[src.index("def main():"):]
        self.assertNotIn("wait_for_gateway()", main)
        with open(os.path.join(ROOT, "os", "rootfs", "layers", "desktop-pc", "usr", "lib", "onemind", "onemind-desktop")) as f:
            desktop = f.read()
        # The desktop's kiosk mode (cage shows nothing until the browser opens) waits a few seconds; the desktop's
        # dashboard window waits as before, because the wallpaper and the bar are already on the screen (and the battery's
        # F36 finds the dashboard window by its address).
        self.assertEqual(desktop.count("start_url(wait_for_gateway(tries=READY_TRIES))"), 1)
        self.assertEqual(desktop.count("start_url(wait_for_gateway())"), 1)
        self.assertEqual(desktop.count("wait_for_gateway("), 2)


class Wait(unittest.TestCase):
    def test_waits_until_healthz_answers(self):
        calls = []
        def fetch(u):
            calls.append(u)
            if len(calls) < 3:
                raise OSError("refused")
            return 200
        slept = []
        self.assertTrue(k.wait_for_gateway(fetch=fetch, sleep=slept.append, pause=0.5))
        self.assertEqual(len(calls), 3)
        self.assertEqual(slept, [0.5, 0.5])
        self.assertEqual(calls[0], "http://127.0.0.1:8080/healthz")

    def test_gives_up_after_the_tries(self):
        def refuse(u):
            raise OSError("refused")
        self.assertFalse(k.wait_for_gateway(tries=3, fetch=refuse, sleep=lambda s: None))


class Wiring(unittest.TestCase):
    def test_kiosk_session_is_the_seat_session_that_gets_security_keys(self):
        # Passkeys on the box's own screen: systemd's 70-uaccess.rules gives FIDO keys (ID_SECURITY_TOKEN, from Debian
        # udev's 60-fido-id.rules) to the seat's active session. The kiosk must open that session on tty1 itself.
        unit = read("systemd", "system", "onemind-kiosk.service")
        lines = unit.splitlines()
        self.assertIn("PAMName=login", lines)
        self.assertIn("TTYPath=/dev/tty1", lines)
        self.assertIn("User=onemind-kiosk", lines)
        # No rule file of our own for FIDO keys: the Debian-native rules do it (founder rule "Debian native first").
        rules = os.path.join(LIB, "udev", "rules.d")
        own = os.listdir(rules) if os.path.isdir(rules) else []
        self.assertFalse([r for r in own if "u2f" in r or "fido" in r], own)

    def test_kiosk_unit_is_owner_enabled_and_replaces_the_text_screen(self):
        unit = read("systemd", "system", "onemind-kiosk.service")
        self.assertIn("ConditionPathExists=" + k.FLAG, unit)
        # Conflicts= on the screen unit makes systemd drop both start jobs at boot (blank monitor); the two
        # ConditionPathExists lines already keep them exclusive. Only the getty may be conflicted.
        conflicts = [l for l in unit.splitlines() if l.startswith("Conflicts=")]
        self.assertEqual(conflicts, ["Conflicts=getty@tty1.service"])
        self.assertIn("ExecStart=/usr/lib/onemind/onemind-kiosk", unit)
        self.assertEqual(os.readlink(os.path.join(LIB, "systemd", "system", "multi-user.target.wants",
                                                  "onemind-kiosk.service")), "../onemind-kiosk.service")
        self.assertTrue(os.access(os.path.join(LIB, "onemind", "onemind-kiosk"), os.X_OK))

    def test_the_browser_never_runs_as_root(self):
        unit = read("systemd", "system", "onemind-kiosk.service")
        self.assertIn("User=onemind-kiosk", unit)        # Chromium refuses root; cage loops forever otherwise
        self.assertIn("ProtectSystem=strict", unit)      # also covers the text-screen fallback
        self.assertIn("onemind-kiosk", read("sysusers.d", "onemind-kiosk.conf"))
        self.assertNotIn("--no-sandbox", read("onemind", "onemind_kiosk.py"))

    def test_switching_over_the_api_reaches_the_screen(self):
        path = read("systemd", "system", "onemind-kiosk.path")
        self.assertIn("PathChanged=" + os.path.dirname(k.FLAG), path)
        self.assertIn("restart onemind-screen.service onemind-kiosk.service", read("systemd", "system", "onemind-kiosk-apply.service"))
        self.assertEqual(os.readlink(os.path.join(LIB, "systemd", "system", "multi-user.target.wants",
                                                  "onemind-kiosk.path")), "../onemind-kiosk.path")
        gw = read("systemd", "system", "onemind-gateway.service")    # the gateway may write only the flag dir
        self.assertIn("/data/onemind/kiosk", gw)

    def test_a_kiosk_switch_on_the_desktop_starts_the_desktop_again(self):
        # Live bug 2026-12-13 (Latitude 5540): kiosk off and on over the API restarted greetd only; the old labwc
        # session stayed as a "closing" session and greetd showed its "could not start" safe screen, since it runs its
        # initial session once per boot (greetd(5) runfile). The switch must end the old session, clear the runfile,
        # then start the screen units, in that order.
        desk = os.path.join(ROOT, "os", "rootfs", "layers", "desktop-pc")
        with open(os.path.join(desk, "usr", "lib", "systemd", "system", "onemind-kiosk-apply.service.d",
                               "20-onemind-desktop.conf")) as f:
            steps = [l.split("=", 1)[1] for l in f.read().splitlines() if l.startswith("ExecStart=")]
        with open(os.path.join(desk, "etc", "greetd", "config.toml")) as f:
            runfile = re.search(r'^runfile = "(/run/[^"]+)"$', f.read(), re.M).group(1)
        with open(os.path.join(desk, "usr", "lib", "tmpfiles.d", "onemind-desktop.conf")) as f:
            self.assertIn("d /data/onemind/kiosk/.restart-stage 0700 onemind onemind -", f.read())
        self.assertEqual(steps[0], "")                                   # replaces the base unit's single restart
        self.assertEqual(runfile, "/run/greetd.run")
        self.assertEqual(steps[1:], ["/usr/bin/python3 -I /usr/lib/onemind/onemind_desktop_lifecycle.py --restart-screen"])

    def test_strict_restart_drains_the_slice_and_starts_greetd_without_waiting_for_kiosk(self):
        import hashlib
        import runpy
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace

        source = Path(ROOT) / "os/rootfs/layers/desktop-pc/usr/lib/onemind/onemind_desktop_lifecycle.py"
        restart = runpy.run_path(str(source))["restart_screen"]
        for mode in ("terminated", "killed", "still_populated"):
            with self.subTest(mode=mode), TemporaryDirectory() as folder:
                root = Path(folder)
                runfile, events = root / "greetd.run", root / "cgroup.events"
                request, receipt = root / "restart", root / "recovered"
                boot_id = root / "boot-id"
                boot_id.write_text("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa\n")
                restart.__globals__["BOOT_ID_PATH"] = boot_id
                nonce = "a" * 32
                request.write_text(nonce)
                runfile.touch()
                events.write_text("populated 1\n")
                seconds, calls = [0.0], []
                left = {"dbus-file-manager", "ignores-term"}
                drain = mode != "still_populated"

                def run(argv, **_kwargs):
                    calls.append(argv)
                    if "show" in argv:
                        state = "inactive" if not left or mode == "still_populated" else "active"
                        return SimpleNamespace(returncode=0, stdout=state + "\n")
                    if "terminate-user" in argv:
                        left.discard("dbus-file-manager")
                        if mode == "terminated":
                            left.clear()
                            events.unlink()
                    if "kill-user" in argv:
                        if drain:
                            left.clear()
                            events.write_text("populated 0\n")
                    if "restart" in argv:
                        self.assertEqual(runfile.exists(), not drain)
                        self.assertEqual(left, set() if drain else {"ignores-term"})
                        self.assertEqual(receipt.exists(), drain)
                        if drain:
                            self.assertEqual(receipt.read_text(),
                                             hashlib.sha256(f"{'a' * 32}:{nonce}".encode()).hexdigest())
                    return SimpleNamespace(returncode=0)

                def sleep(delay):
                    seconds[0] += delay

                self.assertEqual(restart(run, lambda: seconds[0], sleep, runfile, events, request, receipt),
                                 0 if drain else 1)
                self.assertEqual(calls[:2], [["/usr/bin/systemctl", "stop", "greetd.service"],
                                             ["/usr/bin/loginctl", "terminate-user", "onemind-kiosk"]])
                kill = ["/usr/bin/loginctl", "kill-user", "--signal=SIGKILL", "onemind-kiosk"]
                self.assertEqual(calls.count(kill), int(mode != "terminated"))
                self.assertEqual(seconds[0], {"terminated": 0, "killed": 10, "still_populated": 20}[mode])
                self.assertEqual([call for call in calls if "restart" in call], [[
                    "/usr/bin/systemctl", "restart", "greetd.service", "onemind-screen.service", "onemind-kiosk.service",
                ]])

    def test_text_screen_steps_aside_only_when_kiosk_is_on(self):
        self.assertIn("ConditionPathExists=!" + k.FLAG, read("systemd", "system", "onemind-screen.service"))

    def test_the_kiosk_never_touches_the_owner_token(self):
        self.assertNotRegex(read("onemind", "onemind_kiosk.py").replace("owner token", ""), r"owner-token|secrets|join-token|Authorization")


if __name__ == "__main__":
    unittest.main()


class Keyboard(unittest.TestCase):
    """P-11: the kiosk screen starts with the owner's layout, read from the file the console unit also reads."""

    def file(self, text):
        import tempfile
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        p = os.path.join(d.name, "keyboard")
        with open(p, "w") as f:
            f.write(text)
        return p

    def test_the_layout_and_variant_become_xkb_variables_for_cage(self):
        env = k.keyboard_env(self.file('XKBMODEL="pc105"\nXKBLAYOUT="de"\nXKBVARIANT="nodeadkeys"\nXKBOPTIONS=""\n'))
        self.assertEqual(env, {"XKB_DEFAULT_MODEL": "pc105", "XKB_DEFAULT_LAYOUT": "de", "XKB_DEFAULT_VARIANT": "nodeadkeys"})

    def test_no_file_means_no_variables_so_the_compositor_keeps_its_default(self):
        self.assertEqual(k.keyboard_env("/nonexistent/keyboard"), {})

    def test_a_file_with_odd_characters_is_refused_whole_and_never_run(self):
        self.assertEqual(k.keyboard_env(self.file('XKBMODEL="pc105"\nXKBLAYOUT="de$(reboot)"\n')), {})
        self.assertEqual(k.keyboard_env(self.file('XKBLAYOUT="de"\nXKBOPTIONS="ctrl:nocaps;x"\n')), {})

    def test_last_line_wins_and_unknown_keys_are_ignored(self):
        env = k.keyboard_env(self.file('XKBLAYOUT=us\nBACKSPACE="guess"\nXKBLAYOUT="fr"\n'))
        self.assertEqual(env, {"XKB_DEFAULT_LAYOUT": "fr"})

    def test_main_hands_the_variables_to_the_compositor(self):
        src = read("onemind", "onemind_kiosk.py")
        self.assertIn("os.environ.update(keyboard_env())", src)
        self.assertLess(src.index("os.environ.update(keyboard_env())"), src.index("os.execve(argv[0], argv, env)"))
