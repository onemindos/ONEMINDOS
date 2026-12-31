# SPDX-License-Identifier: Apache-2.0
"""WO-72: the box's sign-in screen (onemind_sign_in.py) and how WO-101's lock-keeper runs it (onemind_display.py).

Stdlib only, no GTK and no compositor: what the screen says, what it sends, the time and the battery, and each line of
"it fails closed". The booted proof is F81-F95 (test/qemu/CRITERIA-FIRSTBOOT.md section 72)."""
import ast, http.server, importlib.util, inspect, json, os, re, subprocess, sys, tempfile, threading, unittest, unittest.mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LAYERS = os.path.join(ROOT, "os", "rootfs", "layers")


def load(name, *path):
    spec = importlib.util.spec_from_file_location(name, os.path.join(LAYERS, *path))
    mod = importlib.util.module_from_spec(spec)
    # Unit discovery must not leave binary caches inside the image layer that desktop tests scan.
    with unittest.mock.patch.object(sys, "dont_write_bytecode", True):
        spec.loader.exec_module(mod)
    return mod


PROGRAM = ("desktop-pc", "usr", "lib", "onemind", "onemind_sign_in.py")
si = load("onemind_sign_in", *PROGRAM)
disp = load("onemind_display_wo72", "onemind", "usr", "lib", "onemind", "onemind_display.py")
SECRET = "correct horse battery"


def rd(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return f.read()


class Hub:
    """A hub on loopback that gives one prepared answer after the other and remembers what it was asked."""

    def __init__(self, *answers):
        self.asked, left = [], list(answers)
        hub = self

        class Answers(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                hub.asked.append((self.command, self.path, json.loads(body) if body else None, dict(self.headers)))
                status, doc, headers = left.pop(0) if len(left) > 1 else left[0]
                raw = doc if isinstance(doc, bytes) else json.dumps(doc).encode()
                self.send_response(status)
                for k, v in {**headers, "Content-Length": str(len(raw))}.items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(raw)
            do_GET = do_POST

            def log_message(self, *args):
                pass
        self.server = http.server.HTTPServer(("127.0.0.1", 0), Answers)
        self.address = ("127.0.0.1", self.server.server_port)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def refusal(reason, seconds):
    """A 429 as the gateway sends it (core/onemind_core/errors.py): the wait is in the header and in the body."""
    return 429, {"error": "rate_limited", "reason": reason, "retry_after_s": seconds}, {"Retry-After": str(seconds)}


class WithHub(unittest.TestCase):
    def hub(self, *answers):
        hub = Hub(*answers)
        self.addCleanup(hub.close)
        patch = unittest.mock.patch.object(si, "HUB", hub.address)
        patch.start()
        self.addCleanup(patch.stop)
        return hub

    def door(self, people=(("u1", "Zeus"), ("u2", "Ana"))):
        """A form with these tiles, on a clock the test moves: (door, clock)."""
        clock = [1000.0]
        door = si.Door(now=lambda: clock[0])
        self.assertTrue(door.due())
        door.named(("people", list(people)))
        return door, clock

    def try_password(self, door, name="", password=SECRET):
        """What Form.submit does, without the thread: True when the screen opens."""
        who = door.submit(name, password)
        self.assertIsNotNone(who, "nothing was sent")
        return door.answered(si.sign_in(password, *who))


class WhatItSays(WithHub):
    """Point 2 of the order: plain words, never a code; and each message from the answer the real hub gives."""

    def test_a_wrong_name_and_a_wrong_password_get_the_same_words(self):
        said = []
        for person in ("u1", None):
            self.hub((401, {"error": "unauthenticated", "reason": "bad_credentials"}, {}))
            door, _ = self.door()
            door.choose(person)
            self.assertFalse(self.try_password(door, name="nobody"))
            said.append((door.text, door.kind))
        self.assertEqual(said, [("That name and password do not match. Try again.", "bad")] * 2)

    def test_this_screens_own_limit_says_how_long_and_never_wrong_password(self):
        self.hub(refusal("too_many_failures", 661))
        door, _ = self.door()
        self.assertFalse(self.try_password(door))
        self.assertEqual((door.text, door.kind), ("Too many tries. Wait 12 minutes.", "wait"))   # 11 min 1 s, rounded up

    def test_the_limit_of_the_whole_address_says_how_long_and_never_wrong_password(self):
        self.hub(refusal("auth_backoff", 720))
        door, _ = self.door()
        self.assertFalse(self.try_password(door))
        self.assertEqual((door.text, door.kind), ("Too many tries. Wait 12 minutes.", "wait"))

    def test_too_many_requests_at_once_is_nobodys_mistake(self):
        self.hub(refusal("rate", 1))
        door, _ = self.door()
        self.assertFalse(self.try_password(door))
        self.assertEqual((door.text, door.waiting()), (si.BUSY, 0))       # the next try goes out at once
        self.assertNotRegex(si.BUSY, r"(?i)tries|password|wrong|match")

    def test_the_minutes_are_whole_and_rounded_up(self):
        for seconds, words in ((1, "1 minute."), (60, "1 minute."), (61, "2 minutes."), (720, "12 minutes."), (721, "13 minutes."),
                               (900, "15 minutes.")):
            self.assertEqual(si.wait_words(seconds), "Too many tries. Wait " + words)

    def test_the_number_is_the_one_in_retry_after(self):
        self.hub((429, {"reason": "too_many_failures", "retry_after_s": 60}, {"Retry-After": "840"}))
        self.assertEqual(si.sign_in(SECRET, "u1"), ("wait", 840))
        for header in ({}, {"Retry-After": "soon"}, {"Retry-After": "-5"}):     # none that can be read: a minute
            self.hub((429, {"reason": "too_many_failures"}, header))
            self.assertEqual(si.sign_in(SECRET, "u1"), ("wait", 60))

    def test_the_wait_counts_down_sends_nothing_and_ends(self):
        hub = self.hub(refusal("too_many_failures", 120), (200, {}, {}))
        door, clock = self.door()
        self.try_password(door)
        clock[0] += 59.5
        door.tick()
        self.assertEqual(door.text, "Too many tries. Wait 2 minutes.")
        clock[0] += 1
        door.tick()
        self.assertEqual(door.text, "Too many tries. Wait 1 minute.")
        self.assertIsNone(door.submit("", SECRET))
        door.choose("u2")                                                       # another name gives nobody more tries
        self.assertIsNone(door.submit("", SECRET))
        self.assertEqual((door.text, len(hub.asked)), ("Too many tries. Wait 1 minute.", 1))
        clock[0] += 60
        door.tick()
        self.assertEqual((door.text, door.waiting()), ("", 0))
        self.assertTrue(self.try_password(door))

    def test_the_wait_shows_without_tiles_when_the_names_are_refused_too(self):
        self.hub(refusal("auth_backoff", 700))
        door = si.Door(now=lambda: 5.0)
        self.assertTrue(door.due())
        self.assertFalse(door.named(si.people()))
        self.assertEqual((door.text, door.people, door.person), ("Too many tries. Wait 12 minutes.", None, None))
        door, _ = self.door()                                                   # and tiles that are there stay
        door.named(si.people())
        self.assertEqual(([n for _, n in door.people], door.person), (["Zeus", "Ana"], "u1"))

    def test_a_refusal_of_the_names_for_too_many_requests_says_nothing(self):
        self.hub(refusal("rate", 1))
        door, clock = self.door()
        door.named(si.people())
        self.assertEqual((door.text, door.due()), ("", False))
        clock[0] += 1
        self.assertTrue(door.due())

    def test_a_hub_that_is_still_starting(self):
        """It says so, the field stays usable, it asks again by itself, and it does not keep the password to do so."""
        for answer in ((503, {"error": "unavailable"}, {}), (500, b"broken", {}), (302, b"", {"Location": "/elsewhere"}),
                       (404, {}, {}), (403, {"reason": "screen_not_at_box"}, {})):
            hub = self.hub(answer)
            door, clock = self.door()
            self.assertFalse(self.try_password(door))
            self.assertEqual((door.text, door.kind), ("OneMind is still starting.", "wait"), answer)
            self.assertEqual(len(hub.asked), 1)                                 # one request, never sent again
            self.assertNotIn(SECRET, repr(vars(door)))
            self.assertTrue(door.due())                                         # it asks for the names, not with the password
            self.assertIsNotNone(door.submit("", SECRET))                       # and a new try may go out at any time
            door.checking = False
            door.named(("starting", None))
            clock[0] += si.ASK_EVERY
            self.assertTrue(door.due())
            door.named(("people", door.people))
            self.assertEqual(door.text, "")                                     # the hub is there: the message goes

    def test_nobody_answering_is_a_hub_that_is_still_starting(self):
        hub = Hub((200, {}, {}))
        hub.close()
        with unittest.mock.patch.object(si, "HUB", hub.address):
            self.assertEqual(si.sign_in(SECRET, "u1"), ("starting", None))
            self.assertEqual(si.people(), ("starting", None))

    def test_a_right_password_of_someone_who_may_not_open_the_screen(self):
        self.hub((403, {"error": "permission_denied", "reason": "owner_only"}, {}))
        door, _ = self.door()
        self.assertFalse(self.try_password(door))
        self.assertEqual((door.text, door.kind), ("Only an owner can open this screen after a restart.", "bad"))

    def test_only_a_200_opens(self):
        for status in [0, *range(201, 600)]:
            self.assertNotEqual(si.sign_in(SECRET, "u1", ask=lambda *a, s=status: (s, {}, None))[0], "open", status)
        for kind in ("wrong", "owner", "wait", "busy", "starting", "something else"):
            door, _ = self.door()
            door.submit("", SECRET)
            self.assertIs(door.answered((kind, 5)), False, kind)
            self.assertTrue(door.text and not door.checking, kind)              # it always says something, and goes on

    def test_wrong_is_said_only_when_the_hub_said_so(self):
        for status in range(100, 600):
            said = si.sign_in(SECRET, "u1", ask=lambda *a, s=status: (s, {}, None))[0]
            self.assertEqual(said == "wrong", status in (401, 422), status)


class WhomItAsksAbout(WithHub):
    def test_the_tiles_are_the_hubs_people_and_the_last_one_is_chosen(self):
        hub = self.hub((200, {"people": [{"id": "b", "name": "Bo"}, {"id": "a", "name": "Ana"}, {"id": 3, "name": "x"}, "odd"]}, {}))
        door = si.Door(now=lambda: 0.0)
        self.assertTrue(door.named(si.people()))
        self.assertEqual((door.people, door.person), ([("b", "Bo"), ("a", "Ana")], "b"))
        method, path, body, headers = hub.asked[0]
        self.assertEqual((method, path, body), ("GET", "/v1/auth/screen/people", None))
        # What the hub asks of a program (screenpeer.py): no browser's marks, no proxy's, and a loopback name.
        self.assertFalse({"origin", "sec-fetch-site", "x-forwarded-for", "forwarded"} & {h.lower() for h in headers})
        self.assertTrue(headers["Host"].startswith("127.0.0.1"))

    def test_only_the_chosen_person_or_the_typed_name_is_sent(self):
        hub = self.hub((401, {}, {}))
        door, _ = self.door()
        self.try_password(door)
        door.choose("u2")
        self.try_password(door, name="left over in the hidden field")
        door.choose(None)
        self.try_password(door, name="maria")
        self.assertEqual([body for _, _, body, _ in hub.asked], [
            {"password": SECRET, "person_id": "u1"}, {"password": SECRET, "person_id": "u2"}, {"password": SECRET, "username": "maria"}])

    def test_two_owners_and_the_others_password(self):
        """Choosing Zeus and typing Ana's password does not open the screen: the hub is told Zeus and says no."""
        right = {"u1": "zeus's", "u2": "ana's"}

        def ask(method, path, body):
            return (200 if right[body["person_id"]] == body["password"] else 401), {}, None
        door, _ = self.door()
        for person, password, opens in (("u1", "ana's", False), ("u2", "zeus's", False), ("u2", "ana's", True)):
            door.choose(person)
            self.assertEqual(door.answered(si.sign_in(password, *door.submit("", password), ask=ask)), opens, (person, password))

    def test_nothing_is_sent_without_a_password_or_a_name_or_twice_at_once(self):
        door, _ = self.door()
        self.assertIsNone(door.submit("", ""))
        door.choose(None)
        self.assertIsNone(door.submit("", SECRET))
        self.assertEqual(door.submit("maria", SECRET), (None, "maria"))
        self.assertIsNone(door.submit("maria", SECRET))                         # the hub has not answered yet

    def test_new_names_do_not_move_somebody_who_has_chosen_or_is_typing(self):
        door, _ = self.door()
        door.choose("u2")
        door.named(("people", [("u1", "Zeus"), ("u3", "Bo"), ("u2", "Ana")]))
        self.assertEqual(door.person, "u2")
        self.assertTrue(door.named(("people", [("u1", "Zeus")])))
        self.assertEqual(door.person, "u1")                                     # gone from the list: the first one
        self.assertFalse(door.named(("people", [("u1", "Zeus")])))              # nothing changed, nothing is drawn again
        door.choose(None)
        door.named(("people", [("u2", "Ana")]))
        self.assertIsNone(door.person)                                          # "Someone else" was picked
        for typed, want in ((True, None), (False, "u1")):                       # the names come late
            door = si.Door(now=lambda: 0.0)
            door.named(("starting", None))
            door.named(("people", [("u1", "Zeus")]), typed=typed)
            self.assertEqual(door.person, want)

    def test_a_box_where_nobody_is_listed_still_takes_a_name(self):
        for answer in ((404, {"error": "not_found"}, {}), (200, {"people": []}, {})):
            self.hub(answer)
            door = si.Door(now=lambda: 0.0)
            door.named(si.people())
            self.assertEqual((door.people, door.person, door.text), ([], None, ""))
            self.assertEqual(door.submit("zeus", SECRET), (None, "zeus"))


class ThePassword(WithHub):
    """From the field to the hub, and nowhere else."""

    def test_the_hub_itself_is_asked_never_a_proxy_or_another_address(self):
        other = Hub((200, {}, {}))
        self.addCleanup(other.close)
        hub = Hub((307, b"", {"Location": f"http://127.0.0.1:{other.address[1]}/v1/auth/screen/unlock"}))
        self.addCleanup(hub.close)
        # In a process of its own: urllib and http.client read the environment a program was started with.
        ask = ("import importlib.util as u, sys; s = u.spec_from_file_location('s', sys.argv[1]); m = u.module_from_spec(s); "
               "s.loader.exec_module(m); m.HUB = ('127.0.0.1', int(sys.argv[2])); print(m.sign_in(sys.stdin.read(), 'u1'))")
        proxy = f"http://127.0.0.1:{other.address[1]}"
        ran = subprocess.run([sys.executable, "-I", "-B", "-c", ask, si.__file__, str(hub.address[1])], input=SECRET, text=True,
                             env={"http_proxy": proxy, "HTTP_PROXY": proxy, "ALL_PROXY": proxy}, capture_output=True, timeout=60)
        self.assertEqual((ran.stdout.strip(), ran.stderr), ("('starting', None)", ""))
        self.assertEqual((len(hub.asked), other.asked), (1, []))
        self.assertEqual(si.HUB, ("127.0.0.1", 8080))

    def test_the_program_has_no_other_way_for_it_to_leave(self):
        src = rd("os", "rootfs", "layers", *PROGRAM)
        code = re.sub(r'""".*?"""|#[^\n]*', "", src, flags=re.S)
        for word in ("subprocess", "os.system", "popen", "print(", "syslog", "logging", "urllib", "putenv", "execv",
                     ".write_text(", ".write_bytes("):
            self.assertNotIn(word, code)
        tree = ast.parse(src)
        environment = [node for node in ast.walk(tree) if isinstance(node, ast.Subscript)
                       and ast.unparse(node.value) == "os.environ"]
        self.assertEqual([ast.unparse(node.slice) for node in environment], ["'ONEMIND_SCREEN_READY'"] * 2)
        self.assertTrue(all(isinstance(node.ctx, ast.Load) for node in environment))
        calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)]
        self.assertCountEqual([ast.unparse(node) for node in calls if ast.unparse(node.func.value) == "os.environ"],
                              ["os.environ.get('ONEMIND_HANDOFF_FD')", "os.environ.pop('TZ', None)",
                               *["os.environ.get('XDG_RUNTIME_DIR', '')"] * 2])
        # Read-only battery, native markers, and the word of the last lock that was asked for, which it holds and never writes. Output stays limited to readiness and exception type.
        self.assertEqual(re.findall(r"\bopen\(([^)]*)\)", code), ["path", "path, os.O_RDONLY | os.O_NOFOLLOW"])
        self.assertCountEqual([ast.unparse(node.func.value) for node in calls if node.func.attr == "read_text"],
                              ["ready", "ready.with_name('desktop-restart-exhausted')",
                               "ready.with_name('desktop-end-complete')", "directory / name"])
        self.assertIn('for name, word in (("desktop-end-complete", end), ("dashboard-profile-tag", profile)):', code)
        self.assertEqual(re.findall(r"\bwrite\((.*)\)", code), ['f"sign-in screen: {type(exc).__name__}\\n"', 'ready, b"\\n"'])
        packets = [node for node in calls if node.func.attr == "sendall"]
        self.assertEqual(len(packets), 1)
        packet, = (node for node in ast.walk(packets[0]) if isinstance(node, ast.Dict))
        self.assertEqual([key.value for key in packet.keys], ["grant", "profile", "switch", "prior_end", "deadline"])
        self.assertEqual(ast.unparse(packet.values[0]), "doc['handoff']")
        self.assertNotIn("password", ast.unparse(packets[0]))
        self.assertLess(code.index("keep_to_itself()\n    sys.exit"), code.index("sys.exit(run("))

    def test_the_field_is_emptied_before_the_password_is_sent(self):
        submit = inspect.getsource(si.run).split("def submit(self):")[1].split("def answered(")[0]
        cleared = submit.index('self.password.set_text("")')
        sent = submit.index("off_the_ui(work,")
        for attempt in ("lambda: sign_in(password, *who)", "lambda: desktop_sign_in(password, *who, channel, confirmed, "):
            self.assertLess(cleared, submit.index(attempt))
            self.assertLess(submit.index(attempt), sent)

    @unittest.skipUnless(sys.platform == "linux", "Linux: prctl")
    def test_no_other_program_can_look_into_it_and_it_can_still_be_found(self):
        do = ("import importlib.util as u, sys, os; s = u.spec_from_file_location('s', sys.argv[1]); m = u.module_from_spec(s); "
              "s.loader.exec_module(m); print(m.keep_to_itself(), m.process_name(), flush=True); sys.stdin.read()")
        with subprocess.Popen([sys.executable, "-I", "-B", "-c", do, si.__file__], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              text=True) as child:
            self.assertEqual(child.stdout.readline().split(), ["True", "True"])
            # onemind_display.py needs its name, its start time, its account and its signals, and still gets them.
            name, started, owner = disp.process(child.pid)
            self.assertEqual((name, owner), (si.NAME, os.getuid()))
            self.assertTrue(disp.still_runs([child.pid, started], names=disp.LOCK_NAMES))
            self.assertFalse(disp.catches(child.pid, disp.signal.SIGUSR1))
            self.assertIn(child.pid, disp.own_swaylocks())
            if os.getuid():                                                     # root may read everything
                with self.assertRaises(PermissionError):
                    open(f"/proc/{child.pid}/mem", "rb").close()
            child.stdin.close()


class Look(unittest.TestCase):
    def test_the_colours_are_the_design_systems_dark_values(self):
        tokens = rd("ui", "src", "tokens", "tokens.css")
        dark = tokens[tokens.index(":root[data-theme='dark'] {"):]
        for name, value in si.COLORS.items():
            found = re.search(rf"--om-color-{name}:\s*(#[0-9a-fA-F]{{6}})", dark)
            self.assertTrue(found and found.group(1).lower() == value, (name, value, found and found.group(1)))

    def test_the_style_scales_and_names_no_unfilled_value(self):
        for lines in (768, 1080, 2160):
            self.assertNotRegex(si.css(si.scale_for(lines)), r"\{[a-z_]+\}|None")
        self.assertEqual((si.scale_for(768), si.scale_for(1080), si.scale_for(4000)), (0.8, 1.0, 2.5))
        self.assertEqual((si.letter(" zeus"), si.letter("")), ("Z", "?"))

    def test_the_time_is_taken_through_both_links(self):
        """/etc/localtime is a link to /data/state/localtime, itself a link to the zone's file (seen on the Latitude: a
        program that reads only the first link finds no name and shows UTC). Here with the same two links in a folder;
        F95 does it with the box's own."""
        zones = next((z for z in ("/usr/share/zoneinfo", "/usr/share/zoneinfo.default") if os.path.exists(z + "/Asia/Tokyo")), None)
        if zones is None:
            self.skipTest("no zone files here")
        with tempfile.TemporaryDirectory() as folder:
            for link, target in (("zone", f"{zones}/Asia/Tokyo"), ("state", folder + "/zone"), ("localtime", folder + "/state")):
                os.symlink(target, os.path.join(folder, link))
            show = ("import importlib.util as u, os, sys; s = u.spec_from_file_location('s', sys.argv[1]); m = u.module_from_spec(s); "
                    "s.loader.exec_module(m); m.os.environ.pop = lambda *a: None; print(m.clock(0))")
            ran = subprocess.run([sys.executable, "-I", "-B", "-c", show, si.__file__], capture_output=True, text=True, timeout=60,
                                 env={"TZ": f":{folder}/localtime"})
        self.assertEqual((ran.stdout.strip(), ran.stderr), ("('09:00', 'Thursday, January 1')", ""))

    def test_the_clock_looks_at_the_zone_again_each_time(self):
        calls = []
        with unittest.mock.patch.dict(os.environ, {"TZ": "Pacific/Auckland"}), \
                unittest.mock.patch.object(si.time, "tzset", lambda: calls.append(os.environ.get("TZ"))):
            now, today = si.clock(0)
            si.clock(0)
        self.assertEqual(calls, [None, None])               # and never at a zone the session began with
        self.assertRegex(now, r"^\d\d:\d\d$")
        self.assertRegex(today, r"^(Wednesday, December 31|Thursday, January 1)$")

    def test_the_battery_is_the_boxs_own(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(si.battery(folder), "")

            def supply(name, **files):
                os.mkdir(os.path.join(folder, name))
                for k, v in files.items():
                    with open(os.path.join(folder, name, k), "w") as f:
                        f.write(v + "\n")
            supply("AC", type="Mains", online="1")
            supply("A-mouse", type="Battery", scope="Device", capacity="11")
            self.assertEqual(si.battery(folder), "")
            supply("BAT0", type="Battery", capacity="82", status="Charging")
            self.assertEqual(si.battery(folder), "Battery 82%, charging")

    def test_the_form_is_on_the_main_screen(self):
        self.assertEqual(si.main_monitor([(1920, 0, 1280, 800), (0, 0, 1920, 1080)]), 1)
        self.assertEqual(si.main_monitor([(100, 0, 1280, 800)]), 0)
        self.assertIsNone(si.main_monitor([]))


class Source(unittest.TestCase):
    """The part that runs only on a compositor, read from its text. F92 to F94 run it."""

    run_ = inspect.getsource(si.run)

    def test_it_locks_before_it_draws(self):
        order = ["GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, unlock)", "lock.lock_lock()", "form = Form()",
                 "Gtk.main()"]
        at = [self.run_.rindex(x) for x in order]
        self.assertEqual(at, sorted(at))

    def test_the_only_ways_to_open(self):
        self.assertEqual((self.run_.count("unlock_and_destroy"), self.run_.count("os._exit(UNLOCKED)")), (1, 1))
        opens = self.run_.split("def unlock(*_):")[1].split("\n    def arrange(")[0]
        self.assertRegex(opens, r'^\n\s+if state\["locked"\]:\n')              # everything it does stands under this one question
        self.assertRegex(opens, r"\n            lock\.unlock_and_destroy\(\)")
        self.assertLess(opens.index("closing_locally(directory)"), opens.index("lock.unlock_and_destroy()"))
        # Its callers: the hub's "open", and the signal.
        self.assertEqual(re.findall(r"(?<!def )\bunlock\(\)", self.run_), ["unlock()"])
        self.assertRegex(self.run_, r'if self\.door\.answered\(answer\):\n\s+state\["prior_end"\] = value\n\s+unlock\(\)')
        self.assertEqual(self.run_.count("SIGUSR1, unlock)"), 1)

    def test_it_never_stays_behind_an_open_screen(self):
        """The gate, with the real programs: opened by the signal, it never ended, and the next idle lock took it for a lock
        and did nothing. A callback above GDK's own priority (GDK_PRIORITY_EVENTS, the default one) waits for itself there."""
        signals = re.findall(r"unix_signal_add\((.*?),", self.run_)
        self.assertEqual(signals, ["GLib.PRIORITY_DEFAULT"])
        self.assertNotIn("PRIORITY_HIGH", self.run_)
        # Should the compositor not answer for another reason, it ends all the same, and not as "open".
        opens = self.run_.split("def unlock(*_):")[1].split("\n    def arrange(")[0]
        order = [opens.index(x) for x in ("threading.Timer(UNLOCK_WAIT, os._exit, (BROKEN,))", "late.daemon = True", "late.start()",
                                          "lock.unlock_and_destroy()", "display.sync()", "os._exit(UNLOCKED)")]
        self.assertEqual(order, sorted(order))
        self.assertNotEqual(si.BROKEN, si.UNLOCKED)
        # The keeper's new window comes up while whoever sent the signal still looks for one (lift_lock).
        self.assertLess(si.UNLOCK_WAIT + disp.RELOCK_PAUSE + 2, disp.LIFT_LOOKS * disp.LIFT_PAUSE)

    def test_a_password_can_be_typed_at_once(self):
        """At the start the cursor is in the name field. The names hide it, GTK drops the cursor, and what is typed is lost."""
        people = self.run_.split("def show_people(self):")[1].split("def choose(")[0]
        self.assertRegex(people, r"self\.name_part\.set_visible\(self\.door\.person is None\)\n\s+"
                                 r"if on_a_tile or \(panes and panes\[0\]\.window\.get_focus\(\) is None\):\n\s+self\.focus\(\)")

    def test_each_field_says_what_it_is_for_also_with_the_cursor_in_it(self):
        self.assertNotIn("placeholder", self.run_)                      # GTK's own hint goes as soon as the field has the cursor
        self.assertEqual(re.findall(r'= self\.field\("([^"]+)"', self.run_), ["Your sign-in name", "Password"])
        self.assertIn('return e, styled(Gtk.Label(label=what, halign=Gtk.Align.START), "label")', self.run_)
        for part, line in (("self.name_part, name_label", "self.name"), ("password_part, password_label", "row")):
            self.assertIn(f"({part}, {line})", self.run_)
        self.assertRegex(self.run_, r"part\.pack_start\(label, .*\n\s+part\.pack_start\(line, ")          # the label above its field
        for part in ("self.name_part", "password_part"):
            self.assertIn(f"fields.pack_start({part}, ", self.run_)
        self.assertNotIn("name.set_visible(", self.run_)                # the label comes and goes with its field
        self.assertIn(".label {", si.css(1.0))

    def test_enter_on_a_tile_chooses_it(self):
        """The arrow keys only move the ring. Enter went on to the password while another person was still chosen."""
        key = self.run_.split("def key(self, window, event):")[1].split("provider = ")[0]
        order = [key.index(x) for x in ("in ENTER and form.on_a_tile(home)", "home.get_focus().set_active(True)", "form.focus()")]
        self.assertEqual(order, sorted(order))

    def test_locked_is_said_only_after_the_compositor_covered_what_was_open(self):
        self.assertIn("GLib.timeout_add(COVERED_AFTER, or_end(say_ready))", self.run_)
        self.assertGreater(si.COVERED_AFTER, 100)                       # labwc 0.8.3 covers it up to 100 ms after its "locked"
        said = self.run_.split("def say_ready():")[1]
        self.assertLess(said.index("process_name()"), said.index("os.write(ready"))   # known as a lock before it says so
        self.assertEqual([si.ready_fd(a) for a in (["--ready-fd", "7"], [], ["--ready-fd", "x"], ["7"])], [7, None, None, None])

    def test_no_paste_and_no_menu_in_the_fields_and_a_left_password_goes(self):
        for name in ("paste-clipboard", "button-press-event", "popup-menu"):
            self.assertIn(f'e.connect("{name}"', self.run_)
        self.assertRegex(self.run_, r"self\.typed_at >= FORGET_AFTER:\n\s+self\.password\.set_text\(\"\"\)")
        self.assertLessEqual(si.FORGET_AFTER, 60)

    def test_its_name_and_exit_codes_match_onemind_display(self):
        self.assertIn(si.NAME, disp.LOCK_NAMES)
        self.assertLessEqual(max(map(len, disp.LOCK_NAMES)), 15)        # the kernel keeps 15 characters
        self.assertEqual(si.UNLOCKED, disp.UNLOCKED)
        # No ordinary end means "open", and none reads as swaylock's "another program holds the lock".
        self.assertEqual(len({0, 1, disp.LOCK_HELD, si.UNLOCKED, si.DENIED, si.NO_DISPLAY, si.BROKEN}), 7)
        self.assertTrue(disp.SIGN_IN[0] == "/usr/bin/python3" and disp.SIGN_IN[-1].endswith("/onemind_sign_in.py"))


class FailsClosed(unittest.TestCase):
    """Point 6 of the order, line by line, on WO-101's keeper. A screen is (locked?, exit code), or the error of a start."""

    OPENED, DIED = (True, si.UNLOCKED), (True, -9)

    def setUp(self):
        self.logged = []
        for patch in (unittest.mock.patch.object(disp, "log", self.logged.append), unittest.mock.patch("sys.stderr")):
            patch.start()
            self.addCleanup(patch.stop)

    def keep(self, screens, swaylocks=(), there=lambda env: True, lived=1.0, other=lambda env: True):
        """Run the keeper over the sign-in screens and then the swaylocks: (exit code, what happened in order)."""
        did, clock, left = [], [0.0], {"sign-in": iter(screens), "swaylock": iter(swaylocks)}

        def starter(which):
            def start(env):
                did.append(which)
                nth = next(left[which])
                if isinstance(nth, Exception):
                    raise nth

                def wait():
                    clock[0] += lived
                    return nth[1]
                return type("P", (), {"pid": 41, "wait": staticmethod(wait)}), nth[0]
            return start

        def sleep(seconds):
            did.append("pause")
            clock[0] += seconds
        code = disp.lock_keeper({}, lambda: did.append("locked"), start=starter("swaylock"), sign_in=starter("sign-in"),
                                note=lambda pid, env: did.append("note"), there=there, end=lambda env: did.append("end"),
                                other=other, sleep=sleep, now=lambda: clock[0])
        return code, did

    def test_a_password_ends_it(self):
        self.assertEqual(self.keep([self.OPENED]), (0, ["sign-in", "note", "locked"]))

    def test_it_cannot_start_or_ends_before_the_lock_then_swaylock_shows_at_once(self):
        # Even "10" without a lock is no unlock; 3 and 4 are its own refusals, -9 is one that hung and was stopped.
        for screen in ((False, 1), (False, 3), (False, 4), (False, 0), (False, si.UNLOCKED), (False, -9), OSError("no python")):
            code, did = self.keep([screen], [(True, 0)])
            self.assertEqual((code, did), (0, ["sign-in", "swaylock", "note", "locked"]), screen)

    def test_swaylock_cannot_start_either_then_nobody_says_locked_and_the_session_ends(self):
        for swaylock, want in (((False, 1), 1), (OSError("no swaylock"), 1)):
            code, did = self.keep([(False, 1)], [swaylock])
            self.assertEqual((code, "locked" in did), (want, False))
        # At start-up autostart ends the session on that code (WO-101's tests); after that the keeper itself does.
        for code, there, ends in ((1, True, True), (0, True, False), (disp.LOCK_HELD, True, False), (1, False, False)):
            ended = []
            with unittest.mock.patch.object(disp, "lock_keeper", return_value=code):
                self.assertEqual(disp.keep_locked({}, end=ended.append, there=lambda env, t=there: t), code)
            self.assertEqual(bool(ended), ends, (code, there))

    def test_it_dies_while_locked_and_is_started_again(self):
        for code in (-9, -11, 0, 1, 3, 5):                                      # nothing but its own 10 means "open"
            got, did = self.keep([(True, code), self.OPENED])
            self.assertEqual((got, did), (0, ["sign-in", "note", "locked", "pause", "sign-in", "note"]), code)

    def test_after_three_quick_deaths_swaylock_shows(self):
        got, did = self.keep([self.DIED] * 3, [(True, 0)])
        self.assertEqual((got, did.count("sign-in"), did.count("swaylock"), did.count("locked"), "end" in did), (0, 3, 1, 1, False))
        # swaylock's own 0 opens; the sign-in screen's 10 from swaylock would not.
        got, did = self.keep([self.DIED] * 3, [(True, si.UNLOCKED), (True, 0)])
        self.assertEqual((got, did.count("swaylock")), (0, 2))

    def test_deaths_that_are_far_apart_never_give_up_the_sign_in_screen(self):
        got, did = self.keep([self.DIED] * 9 + [self.OPENED], lived=disp.STEADY)
        self.assertEqual((got, did.count("sign-in"), did.count("swaylock")), (0, 10, 0))

    def test_swaylock_gets_all_its_own_tries_and_then_the_session_ends(self):
        got, did = self.keep([self.DIED] * 3, [(True, 1)] * 9)
        self.assertEqual((got, did.count("sign-in"), did.count("swaylock"), did[-1]), (1, 3, 1 + disp.RELOCKS, "end"))
        got, did = self.keep([self.DIED, (False, 1)], [(False, 1)] * 9)         # shut, and neither can lock again
        self.assertEqual((got, did.count("swaylock"), did[-1]), (1, 1 + disp.RELOCKS, "end"))

    def test_somebody_elses_lock_or_the_end_of_the_session_ends_it(self):
        self.assertEqual(self.keep([(False, si.DENIED)], [(False, disp.LOCK_HELD)])[0], disp.LOCK_HELD)
        self.assertEqual(self.keep([self.DIED, (False, si.DENIED)], [(False, disp.LOCK_HELD)])[0], 0)
        # "Already locked", but that lock has no keeper: this one stays (WO-101).
        got, did = self.keep([self.DIED, (False, si.DENIED)], [(False, disp.LOCK_HELD), (True, 0)], other=lambda env: False)
        self.assertEqual((got, did.count("swaylock")), (0, 2))
        self.assertEqual(self.keep([self.DIED], there=lambda env: False), (0, ["sign-in", "note", "locked"]))
        self.assertEqual(self.keep([(False, 1)], there=lambda env: False), (1, ["sign-in"]))

    def test_there_is_never_an_end_without_a_password_a_signal_or_the_end_of_the_session(self):
        """Every mix of up to four deaths: the keeper only comes back with 0 after a window that itself opened the screen."""
        import itertools
        bad = [(True, -9), (True, 0), (True, 1), (False, 1), (False, si.UNLOCKED), OSError("x")]
        for screens in itertools.product(bad, repeat=3):
            for swaylocks in itertools.product([(True, 1), (True, si.UNLOCKED), (False, -9)], repeat=2):
                got, did = self.keep(screens, [*swaylocks, (True, 1), (True, 1), (True, 1)])
                self.assertEqual((got, did[-1]), (1, "end"), (screens, swaylocks))


class RunsLikeSwaylock(unittest.TestCase):
    """The sign-in screen is a window of WO-101's keeper: started, written down, found and signalled the same way."""

    def test_the_desktop_gets_it_first_and_the_kiosk_keeps_what_it_had(self):
        for kiosk, options in ((False, {"start": disp.start_fallback, "sign_in": disp.start_sign_in}), (True, {})):
            with unittest.mock.patch.object(disp, "is_kiosk", lambda env, k=kiosk: k), \
                    unittest.mock.patch.object(disp, "lock_keeper", return_value=0) as keeper:
                self.assertEqual(disp.main(["lock-keeper"]), 0)
            self.assertEqual(keeper.call_args.kwargs, options)
        self.assertIsNone(inspect.signature(disp.lock_keeper).parameters["sign_in"].default)
        self.assertTrue(disp.is_kiosk({"XDG_RUNTIME_DIR": "/run/onemind-kiosk"}, find=lambda: []))

    def test_how_it_is_started(self):
        env = {"XDG_RUNTIME_DIR": "/run/user/965", "WAYLAND_DISPLAY": "wayland-0", "SECRET": "x", "http_proxy": "http://192.0.2.1",
               "GTK_MODULES": "x", "LD_PRELOAD": "x", "HOME": "/data/home", "GTK_DEBUG": "interactive"}
        got = {}
        disp.start_sign_in(env, start=lambda e, **kw: got.update(env=e, **kw))
        self.assertEqual((got["command"], got["seconds"]), (disp.SIGN_IN, disp.SIGN_IN_WAIT))
        self.assertEqual((got["env"]["XDG_RUNTIME_DIR"], got["env"]["WAYLAND_DISPLAY"]), ("/run/user/965", "wayland-0"))
        self.assertEqual((got["env"]["HOME"], got["env"]["GDK_BACKEND"]), ("/nonexistent", "wayland"))
        self.assertFalse({"SECRET", "http_proxy", "GTK_MODULES", "LD_PRELOAD", "GTK_DEBUG", "PYTHONPATH"} & set(got["env"]))

    def test_it_counts_as_locked_once_it_says_so_and_a_hung_one_is_stopped(self):
        def program(code):
            return lambda argv, **kw: subprocess.Popen([sys.executable, "-I", "-c", code, *argv[1:]], **kw)
        ready = ("import os, sys; assert sys.argv[1:3] == ['-I', '/usr/lib/onemind/onemind_sign_in.py']; "
                 "os.write(int(sys.argv[sys.argv.index('--ready-fd') + 1]), b'\\n'); sys.exit(10)")
        with unittest.mock.patch.object(disp, "catches", lambda pid, sig: True):
            child, locked = disp.start_window(dict(os.environ), program(ready), seconds=20, command=disp.SIGN_IN)
            self.assertEqual((locked, child.wait()), (True, 10))
        child, locked = disp.start_window(dict(os.environ), program("import time; time.sleep(60)"), seconds=0.5, command=disp.SIGN_IN)
        self.assertEqual((locked, child.wait()), (False, -9))

    def test_both_waits_fit_in_the_time_the_callers_give(self):
        got = {}
        disp.start_fallback({}, start=lambda env, **kw: got.update(kw))
        self.assertGreaterEqual(got["seconds"], 25)
        self.assertLessEqual(disp.SIGN_IN_WAIT + got["seconds"] + 5, 60)        # 5: start_window waits for the signal's handler
        self.assertEqual(inspect.signature(disp.start_lock).parameters["timeout"].default, 60)

    def test_only_the_window_that_is_written_down_is_found_and_signalled(self):
        with tempfile.TemporaryDirectory() as folder:
            env = {"XDG_RUNTIME_DIR": folder}

            def process(pid, name, started):
                os.makedirs(os.path.join(folder, str(pid)), exist_ok=True)
                with open(os.path.join(folder, str(pid), "stat"), "w") as f:
                    f.write(f"{pid} ({name}) S 1 " + "0 " * 17 + f"{started} 0 0\n")
                with open(os.path.join(folder, str(pid), "comm"), "w") as f:
                    f.write(name + "\n")
            process(41, "onemind-sign-in", 700)
            process(42, "onemind-sign-in", 701)                                 # another one, that no keeper wrote down
            process(43, "cage", 1)
            process(44, "python3", 1)                                           # a sign-in screen that has not locked yet
            with open(os.path.join(folder, disp.LOCK_NOTE), "w") as f:
                json.dump({"window": [41, 700], "keeper": [1, 1]}, f)
            self.assertEqual(disp.lock_window(env, folder), [41])
            process(41, "onemind-sign-in", 900)                                 # the number was used again
            self.assertEqual(disp.lock_window(env, folder), [])
            self.assertEqual(sorted(disp.own_swaylocks(folder)), [41, 42])
            self.assertEqual(disp.own_swaylocks(folder, name="cage"), [43])


class OnTheImage(unittest.TestCase):
    def test_the_packages_are_named_watched_and_checked(self):
        words = set(re.sub(r"#.*", "", rd("os/boards/x86_64-efi/packages-debian.txt")).split())
        watch = rd("os/update/licence-watch.txt").split()
        for package in ("gir1.2-gtk-3.0", "gir1.2-gtksessionlock-0.1", "libgtk-session-lock0", "python3-gi", "swaylock",
                        "librsvg2-common"):
            self.assertIn(package, words)
        for package in ("gir1.2-gtk-3.0", "gir1.2-gtksessionlock-0.1", "libgtk-session-lock0", "python3-gi", "swaylock"):
            self.assertIn(package, watch)
        build = rd("os/boards/x86_64-efi/post-install.sh")
        self.assertIn("libgtk-session-lock.so.0", build)
        self.assertIn(f'[ "$code" -eq {si.NO_DISPLAY} ]', build)                # the build starts the program once
        self.assertIn(si.MARK, build)


if __name__ == "__main__":
    unittest.main()
