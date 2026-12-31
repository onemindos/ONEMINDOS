# SPDX-License-Identifier: Apache-2.0
"""WO-135: the verdicts of F36, F44 (g) and F96 (CRITERIA-FIRSTBOOT.md section 74), fed canned facts. No VM.

The rule under test: a browser that never leaves the "OneMind is starting" page is a FAIL in all three.
"""
import contextlib, hashlib, importlib.util, io, os, re, runpy, subprocess, sys, tempfile, unittest
from pathlib import Path
from shlex import quote
from unittest import mock
from urllib.parse import unquote

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def load(name, *path):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, *path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


fb = load("firstboot_wo135", "test", "qemu", "firstboot.py")
sb = fb.screen_browser

CHROMIUM = "/usr/lib/chromium/chromium"
DASHBOARD_ARG = "--app=http://localhost:8080/?kiosk=1"
# The log as `journalctl -o short-monotonic` prints it. 40001 is the page, 40002 the dashboard, 50000 somebody else.
HEALTH = '[  {t}] onemind python3[900]: INFO:     127.0.0.1:{port} - "GET /healthz HTTP/1.1" 200 OK'
LOG_MOVED = "\n".join([
    "[   10.000001] onemind systemd[1]: Started onemind-gateway.service - OneMind Core gateway.",
    HEALTH.format(t="100.100000", port=50000),
    HEALTH.format(t="100.400000", port=40001),
    '[  100.500000] onemind python3[900]: INFO:     127.0.0.1:40002 - "GET / HTTP/1.1" 200 OK',
    '[  100.700000] onemind python3[900]: INFO:     127.0.0.1:40003 - "GET /assets/index-B1x_9.js HTTP/1.1" 200 OK',
    '[  100.800000] onemind python3[900]: INFO:     127.0.0.1:40003 - "GET /v1/instance/name HTTP/1.1" 200 OK',
])
LOG_STAYS = "\n".join(HEALTH.format(t=f"{100 + n}.400000", port=40001) for n in range(30))


def browser(arg=sb.STARTING_ARG, pid=700, start=80.0, ppid=1):
    return {"pid": pid, "ppid": ppid, "start": start, "argv": [CHROMIUM, "--incognito", arg, "--start-maximized"]}


def look(log=LOG_MOVED, found=None):
    found = [browser()] if found is None else found
    return {"browsers": found, "asked": sb.telling(sb.requests(log), min((b["start"] for b in found), default=0))}


class TheBrowserAndTheLog(unittest.TestCase):
    KIOSK = os.path.join(ROOT, "os", "rootfs", "layers", "onemind", "usr", "lib", "onemind")
    LAUNCHER = os.path.join(ROOT, "os", "rootfs", "layers", "desktop-pc", "usr", "lib", "onemind", "onemind-desktop")

    def test_the_kiosks_address_is_the_one_the_image_uses(self):
        k = load("onemind_kiosk_wo135", self.KIOSK, "onemind_kiosk.py")
        self.assertEqual(sb.KIOSK_STARTING_URL, k.STARTING_URL)
        self.assertEqual(k.start_url(False), k.STARTING_URL)
        self.assertEqual(unquote(sb.STARTING_ARG.partition("next=")[2]), "/?kiosk=1&waybar=1")
        with open(os.path.join(ROOT, "test", "qemu", "CRITERIA-FIRSTBOOT.md"), encoding="utf-8") as f:
            said = f.read()
        self.assertIn(f"exactly `{sb.STARTING_ARG}`", said)
        self.assertIn(f"(`{sb.KIOSK_STARTING_URL}`)", said)

    def test_the_desktops_address_is_the_one_its_launcher_gives(self):
        """Section 78. The launcher of #2596 decides the address. A tree whose launcher says nothing of waybar=1 does not
        have that change yet: skipped there, with the reason. Once it says it, a missing function is an error, not a skip."""
        with open(self.LAUNCHER, encoding="utf-8") as f:
            source = f.read()
        if "waybar=1" not in source and "waybar%3D1" not in source and "managed_dashboard_url" not in source:
            self.skipTest("this tree's onemind-desktop does not add waybar=1 (#2596 is not in it), so F96 cannot pass on its image")
        with mock.patch.object(sys, "path", [self.KIOSK, os.path.dirname(self.LAUNCHER), *sys.path]):
            desktop = runpy.run_path(self.LAUNCHER, run_name="onemind_desktop_wo135")
        address = desktop["managed_dashboard_url"](desktop["start_url"](False))
        self.assertEqual("--app=" + address, sb.STARTING_ARG)
        self.assertIn(sb.STARTING_ARG, desktop["browser_args"](Path("/p"), False, address))
        self.assertIn("managed_dashboard_url(start_url(wait_for_gateway()))", source)      # what the session's browser is started with
        self.assertNotIn(sb.STARTING_ARG, desktop["browser_args"](Path("/p"), True, desktop["start_url"](False)))

    def test_only_the_starting_pages_address_is_ever_reported(self):
        private = "file:///run/onemind-session/handoff/start.html#synthetic-fragment"
        old = "file:///usr/share/onemind/screen/starting.html?next=%2F%3Fkiosk%3D1"
        for given, said in ((sb.STARTING_ARG, [sb.STARTING_ARG[6:]]), ("--app=" + old, [old]), ("--app=" + private, ["another address"]),
                            (DASHBOARD_ARG, ["another address"]), ("--kiosk", [])):
            found = sb.browsers([browser(given)])
            self.assertEqual(found[0]["address"], said)
            self.assertNotIn("synthetic-fragment", str(found))

    def test_only_the_main_process_is_the_browser(self):
        renderer = browser(pid=701, ppid=700)
        renderer["argv"].insert(1, "--type=renderer")
        forked = browser(pid=702, ppid=700)       # a child before it runs its own program
        other = {"pid": 703, "ppid": 1, "start": 1.0, "argv": ["/usr/bin/waybar"]}
        gone = {"pid": 704, "ppid": 1, "start": 1.0, "argv": []}
        self.assertEqual([p["pid"] for p in sb.browsers([browser(), renderer, forked, other, gone])], [700])

    def test_browser_evidence_preserves_the_fixed_start_without_recording_other_addresses(self):
        private = "--app=file:///run/onemind-session/handoff/start.html#synthetic-fragment"
        original = browser(private)
        public = sb.browsers([original, browser(pid=900)])
        self.assertEqual(public[0]["argv"], [CHROMIUM])
        self.assertEqual(public[1]["argv"], [CHROMIUM, sb.STARTING_ARG])
        self.assertIn(private, original["argv"])

    def test_the_hubs_log_is_read_as_it_is_written(self):
        asked = sb.requests(LOG_MOVED)
        self.assertEqual(asked[2], [100.5, 40002, "/", 200])
        self.assertEqual(len(asked), 5)
        # Not from this box, another method, a unit's own line, and a client whose address only ends the same.
        for line in ('[  1.000000] h python3[9]: INFO:     192.0.2.7:1 - "GET / HTTP/1.1" 200 OK',
                     '[  1.000000] h python3[9]: INFO:     127.0.0.1:1 - "POST / HTTP/1.1" 200 OK',
                     "[  1.000000] h systemd[1]: 127.0.0.1", "-- Boot 1 --", ""):
            self.assertEqual(sb.requests(line), [], line)

    def test_it_reached_the_dashboard_only_when_the_page_and_its_script_were_asked_for(self):
        self.assertTrue(sb.reached(look()))
        self.assertFalse(sb.reached(look(LOG_STAYS)))
        only_page = "\n".join(l for l in LOG_MOVED.splitlines() if "/assets/" not in l)
        self.assertFalse(sb.reached(look(only_page)))                                     # a program that fetched "/"
        self.assertFalse(sb.reached(look(LOG_MOVED.replace("[  100.7", "[  131.7"))))      # the script much later
        self.assertFalse(sb.reached(look(LOG_MOVED.replace('GET / HTTP/1.1" 200', 'GET / HTTP/1.1" 503'))))
        self.assertFalse(sb.reached(look(LOG_MOVED.replace("GET / ", "GET /f8xprobe-1 "))))   # the probe of section 64
        self.assertFalse(sb.reached(look(found=[browser(start=101.0)])))                  # asked before it was started
        self.assertFalse(sb.reached(look(found=[])))
        self.assertFalse(sb.reached(look(found=[browser(), browser(pid=900)])))           # a second browser
        for arg in (DASHBOARD_ARG, "--app=" + sb.KIOSK_STARTING_URL, sb.STARTING_ARG + "x", sb.STARTING_ARG.partition("?")[0],
                    "--app=file:///tmp/starting.html?next=%2F%3Fkiosk%3D1%26waybar%3D1"):
            self.assertFalse(sb.reached(look(found=[browser(arg)])), arg)
        for nothing in ({}, {"browsers": [browser()]}, {"asked": sb.requests(LOG_MOVED)}):
            self.assertFalse(sb.reached(nothing))

    def test_a_long_log_is_cut_to_what_the_verdict_needs(self):
        asked = sb.requests(LOG_STAYS + "\n" + LOG_MOVED.replace("[  100.", "[  200."))
        short = sb.telling(asked, 80.0)
        self.assertLess(len(short), 10)
        self.assertEqual(sb.opened(short, 80.0), sb.opened(asked, 80.0))


class F36AndF44(unittest.TestCase):
    def test_f44_distinguishes_the_dashboard_bind_from_the_ordinary_handoff_block(self):
        ordinary = '{"URLBlocklist": ["file:///run/onemind-session/handoff/start.html"]}'
        kiosk = '{"URLBlocklist": ["*", "file://*"], "AllowFileSelectionDialogs": false}'
        expanded = '{"URLBlocklist": ["file:///run/onemind-session/handoff/start.html", "file://*"]}'
        script = 'ok() { echo "$1=$2"; }\nd=123\nbrowser_policy=$1\nordinary_policy=$2\nkiosk_policy=$3\n'
        script += fb.F44_POLICY_PROBE.replace("/usr/bin/python3", quote(sys.executable), 1)
        with tempfile.TemporaryDirectory() as directory:
            browser_file, ordinary_file, kiosk_file = (Path(directory) / name for name in ("browser", "ordinary", "kiosk"))
            kiosk_file.write_text(kiosk, encoding="utf-8")
            for browser, outside, want in ((kiosk, ordinary, "locked/open"),
                                           (ordinary, ordinary, "open/open"),
                                           (kiosk, expanded, "locked/locked")):
                with self.subTest(want=want):
                    browser_file.write_text(browser, encoding="utf-8")
                    ordinary_file.write_text(outside, encoding="utf-8")
                    result = subprocess.run(["/bin/sh", "-c", script, "f44-policy",
                                             str(browser_file), str(ordinary_file), str(kiosk_file)],
                                            capture_output=True, check=True, text=True, timeout=10)
                    self.assertEqual(result.stdout.strip(), f"G={want}")

    SESSION = {"GREETD": "active", "LABWC": "1", "CHROMIUM": "0", "CHOICES": "2"}
    FACTS = {"A": "ok", "B": "ok", "C": "ok", "D": "onemind-kiosk:700", "DSRC": "/data/x", "DPART": "/dev/vda5",
             "E": "HOME=/home/onemind-kiosk", "F": "ok", "G": "locked/open", "GB": "starting"}

    def test_f36_takes_a_browser_that_moved_on_and_not_one_that_stays(self):
        self.assertTrue(fb.f36_judge(self.SESSION, look()))
        self.assertFalse(fb.f36_judge(self.SESSION, look(LOG_STAYS)))
        self.assertFalse(fb.f36_judge(self.SESSION, {}))

    def test_f36_judges_a_browser_started_with_the_dashboard_as_before(self):
        fast = {**self.SESSION, "CHROMIUM": "1"}
        self.assertTrue(fb.f36_judge(fast, {}))
        for key, value in (("GREETD", "failed"), ("LABWC", "0"), ("CHOICES", "1")):
            self.assertFalse(fb.f36_judge({**fast, key: value}, {}), key)
            self.assertFalse(fb.f36_judge({**self.SESSION, key: value}, look()), key)
        self.assertFalse(fb.f36_judge({}, {}))

    def test_f44_g_takes_a_browser_that_moved_on_and_not_one_that_stays(self):
        self.assertTrue(all(fb.f44_judge(self.FACTS, look()).values()))
        self.assertEqual([k for k, v in fb.f44_judge(self.FACTS, look(LOG_STAYS)).items() if not v], ["g"])
        self.assertFalse(fb.f44_judge(self.FACTS, {})["g"])
        self.assertFalse(fb.f44_judge({**self.FACTS, "G": "open/open"}, look())["g"])     # the lockdown still counts
        self.assertFalse(fb.f44_judge({**self.FACTS, "GB": ""}, {})["g"])

    def test_f44_judges_a_browser_started_with_the_dashboard_as_before(self):
        fast = {**self.FACTS, "GB": "dashboard"}
        self.assertTrue(all(fb.f44_judge(fast, {}).values()))
        for key, value, check in (("A", "x", "a"), ("B", "bad", "b"), ("C", "bad", "c"), ("D", "root:755", "d"),
                                  ("DSRC", "/dev/vda2", "d"), ("E", "", "e"), ("F", "bad", "f"), ("G", "open/open", "g"),
                                  ("G", "locked/locked", "g")):
            self.assertEqual([k for k, v in fb.f44_judge({**fast, key: value}, {}).items() if not v], [check], key)

    def run_with(self, fn, answers, looked):
        """Run f36 or f44 with a VM that prints `answers`; returns the record and how the browser was looked for."""
        asked = []

        class VM:
            extra_args = []

            def run(self, cmd, timeout=None):
                return 0, next((out for key, out in answers.items() if key in cmd), "")

            def __getattr__(self, name):
                return lambda *a, **k: None

        old = fb.screen_browser_run, fb.qmp_screenshot, fb.screenshot_size, fb.time.sleep
        fb.screen_browser_run = lambda vm, args, timeout: asked.append(args) or looked
        fb.qmp_screenshot, fb.screenshot_size, fb.time.sleep = (lambda *a: None), (lambda *a: (1280, 800)), (lambda s: None)
        try:
            fb.RESULTS.clear()
            with contextlib.redirect_stdout(io.StringIO()):
                fn(VM())
            return fb.RESULTS[-1]["verdict"], asked
        finally:
            fb.screen_browser_run, fb.qmp_screenshot, fb.screenshot_size, fb.time.sleep = old

    def test_the_cases_themselves_look_only_after_a_slow_start(self):
        with tempfile.TemporaryDirectory() as work:
            for chromium, looked, want, asked in (("0", look(), "PASS", ["look 60"]), ("0", look(LOG_STAYS), "FAIL", ["look 60"]),
                                                  ("0", {}, "FAIL", ["look 60"]), ("2", {}, "PASS", [])):
                out = f"GREETD=active\nLABWC=1\nCHROMIUM={chromium}\nCHOICES=2\n"
                got = self.run_with(lambda vm: fb.f36(vm, work), {"GREETD=": out, "STARTLOCK=": "STARTLOCK=0\n"}, looked)
                self.assertEqual(got, (want, asked), (chromium, looked))
        for kind, looked, want, asked in (("starting", look(), "PASS", ["look 0"]), ("dashboard", {}, "PASS", []),
                                          ("starting", look(LOG_STAYS), "FAIL", ["look 0"])):
            out = "".join(f"{k}={v}\n" for k, v in {**self.FACTS, "GB": kind}.items())
            self.assertEqual(self.run_with(fb.f44, {"base64 -d": out}, looked), (want, asked), kind)


class F96TheStartingPageMovesOn(unittest.TestCase):
    HELD = 70.0
    BEFORE = {"browsers": [browser()], "seen": 90.0, "in_time": True}
    SHOWN = {"starting": True, "flat": False, "locked": 0.1, "locks": "0", "health": "000"}
    LAST = {"starting": False, "flat": False, "locked": 0.02, "locks": "0", "health": "200"}

    def after(self, log=LOG_MOVED, ports=(40001, 40002, 40003), found=None):
        asked = sb.requests(log)
        first = next((t for t, _, path, status in asked if path == "/healthz" and status == 200), None)
        return {"browsers": [browser()] if found is None else found, "asked": sb.telling(asked, 90.0), "first": first,
                "ports": list(ports)}

    def failed(self, held=HELD, before=None, picture=None, after=None, last=None):
        checks = fb.f96_judge(held, self.BEFORE if before is None else before, {**self.SHOWN, **(picture or {})},
                              self.after() if after is None else after,
                              {**self.LAST, **(last or {})})
        return "".join(k[0] for k, ok in checks.items() if not ok)

    def test_a_page_that_moves_on_passes(self):
        self.assertEqual(self.failed(), "")

    def test_a_browser_that_never_leaves_the_starting_page_fails(self):
        self.assertEqual(self.failed(after=self.after(LOG_STAYS), last={"starting": True}), "ce")

    def test_a_second_browser_does_not_count(self):
        # Another program opened the dashboard: the kernel gives none of the asking connections to the session's browser.
        self.assertEqual(self.failed(after=self.after(ports=(40001,))), "c")
        self.assertEqual(self.failed(after=self.after(ports=())), "c")
        self.assertEqual(self.failed(after=self.after(found=[browser(), browser(pid=900)])), "d")
        self.assertEqual(self.failed(after=self.after(found=[browser(start=99.0)])), "d")   # started again meanwhile
        self.assertEqual(self.failed(after=self.after(found=[])), "d")

    def test_the_browser_is_the_new_sessions_and_was_started_with_the_page(self):
        for before in ({"browsers": []}, {}, {"browsers": [browser(DASHBOARD_ARG)]}, {"browsers": [browser(), browser(pid=9)]},
                       {"in_time": True, "browsers": [browser("--app=" + sb.KIOSK_STARTING_URL)]}):   # section 78: the old address
            self.assertIn("a", self.failed(before=before))
        self.assertEqual(self.failed(held=None), "a")
        self.assertEqual(self.failed(held=80.5), "a")                                     # older than the hold

    def test_the_starting_page_was_on_the_screen_while_the_hub_was_silent(self):
        self.assertEqual(self.failed(picture={"starting": False}), "b")
        for health in ("200", "", None):
            self.assertEqual(self.failed(picture={"health": health}), "b")

    def test_sixty_seconds_after_the_hubs_first_answer_is_the_limit(self):
        def moved_at(t):
            return self.after(LOG_MOVED.replace("[  100.5", f"[  {t}.5").replace("[  100.7", f"[  {t}.7"))
        self.assertEqual(self.failed(after=moved_at(159)), "")
        self.assertEqual(self.failed(after=moved_at(161)), "c")
        for silent in (self.after(""), {}):                                                 # the hub never answered
            self.assertIn("c", self.failed(after=silent))

    def test_the_last_picture_is_neither_flat_nor_locked(self):
        for last in ({"flat": True}, {"locked": 0.99}, {"starting": True}, {"locks": "1"}, {"locks": None}):
            self.assertEqual(self.failed(last=last), "e", last)

    def ppm(self, pixels, width=200, height=200, ground=(0x0D, 0x0E, 0x10)):
        data = bytearray(bytes(ground) * (width * height))
        for x, y in pixels:
            data[3 * (y * width + x):3 * (y * width + x) + 3] = bytes(fb.STARTING_RING)
        f = tempfile.NamedTemporaryFile("wb", suffix=".ppm", delete=False)
        self.addCleanup(os.unlink, f.name)
        f.write(b"P6\n%d %d\n255\n" % (width, height) + bytes(data))
        f.close()
        return f.name

    def test_the_ring_of_the_starting_page_is_what_the_picture_is_read_by(self):
        ring = [(x, y) for x in range(200) for y in range(200)
                if 45 <= ((x - 100) ** 2 + (y - 100) ** 2) ** 0.5 <= 46.5 and y > 70]       # the bright quarter is not of it
        self.assertTrue(fb.shows_starting_page(self.ppm(ring)))
        self.assertFalse(fb.shows_starting_page(self.ppm([])))
        self.assertFalse(fb.shows_starting_page(self.ppm([(x, y) for x in range(60, 150) for y in range(60, 150)])))   # a tile
        self.assertFalse(fb.shows_starting_page(self.ppm([(x, 5) for x in range(200)] + [(x, 9) for x in range(100)])))  # lines
        self.assertFalse(fb.shows_starting_page(self.ppm([(x, 95) for x in range(200)] + [(x, 99) for x in range(100)])))
        with open(os.path.join(ROOT, "os/rootfs/layers/onemind/usr/share/onemind/screen/starting.html"), encoding="utf-8") as f:
            self.assertIn("border: 3px solid #%02x%02x%02x" % fb.STARTING_RING, f.read())

    def test_the_box_bars_own_text_is_not_read_as_part_of_the_ring(self):
        with open(os.path.join(ROOT, "os/rootfs/layers/desktop-pc/etc/xdg/waybar/onemind.conf"), encoding="utf-8") as f:
            self.assertEqual(re.findall(r'"height": (\d+)', f.read()), [str(fb.BAR_HEIGHT)])
        ring = [(x, y) for x in range(800) for y in range(400)
                if 45 <= ((x - 400) ** 2 + (y - 200) ** 2) ** 0.5 <= 46.5 and y > 170]
        text = [(x, y) for x, y in zip(range(20, 760, 90), (9, 14, 11, 17, 20, 12, 16, 24, fb.BAR_HEIGHT - 1))]
        self.assertTrue(fb.shows_starting_page(self.ppm(ring + text, 800, 400)))
        self.assertFalse(fb.shows_starting_page(self.ppm(text, 800, 400)))                                   # the bar alone
        self.assertFalse(fb.shows_starting_page(self.ppm(ring + [(20, fb.BAR_HEIGHT)], 800, 400)))    # below it all counts

    def test_the_hub_is_held_by_its_own_start_and_the_image_starts_the_screen(self):
        hold = fb.F96_HOLD
        self.assertLess(hold.index("systemctl restart --no-block onemind-gateway.service"), hold.index("ok HELD"))
        self.assertLess(hold.index("ok HELD"), hold.index("systemctl start --no-block onemind-kiosk-apply.service"))
        self.assertIn("until [ -e /run/f96-go ]", hold)
        self.assertNotIn("onemind-desktop dashboard", hold)       # the session starts its browser, not the harness
        import inspect
        src = inspect.getsource(fb.f96)
        self.assertLess(src.index("f96-hub-held"), src.index("watch 300 60 /run/f96-go"))
        self.assertLess(src.index("watch 300 60"), src.index("f96-hub-answered"))

    def test_starting_the_screen_does_not_wait_for_the_hub_that_is_held(self):
        # The apply unit restarts onemind-kiosk.service, which is ordered after the hub. This stand-in for systemctl
        # refuses every start or restart that would wait; the script itself runs, in a folder of its own.
        with tempfile.TemporaryDirectory() as d:
            calls, stub = os.path.join(d, "calls"), os.path.join(d, "systemctl")
            with open(stub, "w") as f:
                f.write(f"""#!/bin/sh
echo "$*" >> {calls}
case "$*" in
  *--no-block*|daemon-reload) exit 0 ;;
  show*) echo activating ;;
  *) echo "this would wait: $*" >&2; exit 1 ;;
esac
""")
            os.chmod(stub, 0o755)
            env = {"PATH": d + ":/usr/bin:/bin", "LC_ALL": "C"}
            r = subprocess.run(["bash", "-c", fb.F96_HOLD.replace("/run/", d + "/run/")], env=env, timeout=90,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            self.assertIn("APPLY=0", r.stdout.splitlines(), r.stderr)
            with open(calls) as f:
                self.assertIn("start --no-block onemind-kiosk-apply.service", f.read().splitlines())

    def younger(self, *rounds, begin=105.0, look_s=0.0):
        """screen_browser.younger() with the hold at second 100, so the deadline is second 280. The clock stands still
        but for its sleeps and `look_s` for each look at the processes; each look sees the next round, the last one stays."""
        clock, rest = [begin], list(rounds)
        def processes(uid):
            clock[0] += look_s
            return rest.pop(0) if len(rest) > 1 else rest[0]
        with mock.patch.object(sb, "processes", processes), \
             mock.patch.object(sb, "now", lambda: clock[0]), \
             mock.patch.object(sb.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + s)):
            return sb.younger(1000, 100.0, 180.0)

    def wait_for_the_new_browser(self, *rounds, **clock):
        got = self.younger(*rounds, **clock)
        return [b["pid"] for b in got["browsers"]], got["seen"], got["in_time"]

    def test_the_old_sessions_browser_does_not_end_the_wait(self):
        old, new = browser(DASHBOARD_ARG, pid=400, start=60.0), browser(pid=700, start=170.0)
        self.assertEqual(self.wait_for_the_new_browser([old], [old], [], [new]), ([700], 108.0, True))
        self.assertEqual(self.wait_for_the_new_browser([old], [old, new], [new]), ([700], 107.0, True))
        # Only the old one, or none, until 180 s after the hold: the wait ends there, and (a) is a FAIL.
        self.assertEqual(self.wait_for_the_new_browser([old]), ([400], 280.0, False))
        self.assertEqual(self.wait_for_the_new_browser([]), ([], 280.0, False))
        self.assertIn("a", self.failed(held=100.0, before=self.younger([old])))

    def test_a_browser_first_seen_after_the_deadline_is_too_late(self):
        def verdict(new, *rounds, **clock):
            """All of F96, with everything after (a) as it should be for this browser."""
            before = self.younger(*rounds, **clock)
            # Keep the observed identity and fixed starting argument in evidence, late or not.
            self.assertEqual(before["browsers"], [{**new, "argv": [CHROMIUM, sb.STARTING_ARG], "address": [sb.STARTING_ARG[6:]]}])
            log = LOG_MOVED.replace("[  100.", "[  300.")
            return before["in_time"], self.failed(held=100.0, before=before, after=self.after(log, found=[new]))

        in_time, late = browser(start=279.0), browser(start=280.2)
        # Controls: seen before the deadline, and exactly at it.
        self.assertEqual(verdict(in_time, [], [in_time], begin=278.5), (True, ""))
        self.assertEqual(verdict(in_time, [], [in_time], begin=279.0), (True, ""))
        # The gate's case: started at 280.2 s, first seen at 280.9 s.
        self.assertEqual(verdict(late, [], [late], begin=279.9), (False, "a"))
        # It started in time, but the look that saw it came, or ended, too late.
        self.assertEqual(verdict(in_time, [], [in_time], begin=279.9), (False, "a"))
        self.assertEqual(verdict(in_time, [in_time], begin=279.5, look_s=0.75), (False, "a"))

    def test_a_probe_that_does_not_say_in_time_is_no_yes(self):
        for before in ({}, {"browsers": [browser()]}, {**self.BEFORE, "in_time": False}, {**self.BEFORE, "in_time": None}):
            self.assertIn("a", self.failed(before=before))

    def test_f96_waits_for_a_browser_younger_than_the_hold(self):
        asked = []
        def stop_there(vm, args, timeout):
            asked.append(args)
            raise RuntimeError("far enough")
        with mock.patch.object(fb, "run_probe", lambda *a, **k: "HELD=812.50\nAPPLY=0\n"), \
             mock.patch.object(fb, "screen_browser_run", stop_there), \
             mock.patch.object(fb, "record", lambda *a: None):
            fb.f96(mock.Mock(), "/nowhere")
        self.assertEqual(asked, ["younger 812.5 180"])

    def test_f96_says_which_address_it_saw_when_it_is_not_the_expected_one(self):
        for given, seen in (("--app=" + sb.KIOSK_STARTING_URL, sb.KIOSK_STARTING_URL), ("--app=http://localhost/#synthetic-fragment", "another address")):
            before = {**self.BEFORE, "browsers": sb.browsers([browser(given)])}
            said, kept = io.StringIO(), []
            with mock.patch.object(fb, "run_probe", lambda *a, **k: "HELD=70.0\nAPPLY=0\n"), \
                 mock.patch.object(fb, "screen_browser_run", lambda vm, args, timeout: before if "younger" in args else self.after()), \
                 mock.patch.object(fb, "f96_picture", lambda vm, work, name: self.SHOWN if "held" in name else self.LAST), \
                 mock.patch.object(fb.time, "sleep"), mock.patch.object(fb, "record", lambda *a: kept.append(a)), \
                 contextlib.redirect_stdout(said):
                fb.f96(mock.Mock(), "/nowhere")
            self.assertIs(kept[0][1], False)
            self.assertIn(f"F96 (a) saw [['{seen}']], expected {sb.STARTING_ARG[6:]}\n", said.getvalue())
            self.assertNotIn("synthetic-fragment", said.getvalue() + str(kept))

    def test_f96_runs_last(self):
        import inspect
        src = inspect.getsource(fb.desktop_firstboot)
        self.assertLess(src.index("f84(vm, args.work, owner)"), src.index("f96(vm, args.work)"))
        self.assertLess(src.index("f96(vm, args.work)"), src.index("vm.poweroff()"))

    def test_section_74_is_preregistered(self):
        with open(os.path.join(ROOT, "test", "qemu", "CRITERIA-FIRSTBOOT.md"), "rb") as f:
            criteria = f.read()
        self.assertIn("## 74. Amendment (2026-12-25): F96", criteria.decode())
        with open(os.path.join(ROOT, "test", "qemu", "PREREGISTRATION.sha256"), encoding="utf-8") as f:
            self.assertIn(hashlib.sha256(criteria).hexdigest() + "  CRITERIA-FIRSTBOOT.md", f.read())


class InTheGuest(unittest.TestCase):
    """The part that reads the kernel's tables, on Linux with this test's own connections (skipped on a Mac)."""

    @unittest.skipUnless(sys.platform == "linux", "reads /proc")
    def test_a_connection_belongs_to_the_process_that_holds_it(self):
        import socket
        server = socket.socket()
        self.addCleanup(server.close)
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            server.bind(("127.0.0.1", 8080))
        except OSError:
            self.skipTest("port 8080 is in use here")
        server.listen(1)
        client = socket.create_connection(("127.0.0.1", 8080))
        self.addCleanup(client.close)
        me = next(p for p in sb.processes(os.getuid()) if p["pid"] == os.getpid())
        self.assertGreater(me["start"], 0)
        self.assertLessEqual(me["start"], sb.now())
        self.assertIn(client.getsockname()[1], sb.ports_of(os.getpid(), os.getuid()))
        self.assertNotIn(client.getsockname()[1], sb.ports_of(1 << 30, os.getuid()))


if __name__ == "__main__":
    unittest.main()
