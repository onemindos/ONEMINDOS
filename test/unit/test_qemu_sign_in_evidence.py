# SPDX-License-Identifier: Apache-2.0
"""WO-72: how the desktop first-boot run handles the owner's password it made, and what its proofs are worth
(test/qemu/firstboot.py, F81, F92, F93, the sign-in pictures). No VM: the harness's own guest scripts run here on a real
terminal pair, with stand-ins for the guest's programs. Every password below is made up for the test."""
import http.server, json, os, pty, re, select, shutil, struct, subprocess, sys, tempfile, threading, time, unittest, zlib

from test_qemu_firstboot_checks import load_firstboot

PASSWORD = 'made-up "test\\value'     # with the two characters curl's config format escapes
SURFACE, TEXT, BAD, WAIT, GREY = (0x17, 0x18, 0x1B), (0xF3, 0xF2, 0xEF), (0xFF, 0x6A, 0x6F), (0xF2, 0xB4, 0x5A), (0x86, 0x86, 0x86)


class Guest(unittest.TestCase):
    def setUp(self):
        self.fb = load_firstboot()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = folder.name
        self.calls = os.path.join(self.dir, "calls")

    def program(self, name, body):
        """A stand-in for a guest program. Each call's command line and environment go to the file `calls`."""
        path = os.path.join(self.dir, name)
        with open(path, "w") as f:
            f.write(f'#!/bin/sh\n{{ echo "$0 $*"; env; }} >> {self.calls}\n{body}\n')
        os.chmod(path, 0o755)

    def on_a_terminal(self, script, *args, secret=PASSWORD, timeout=30):
        """Run a guest script as the serial shell does; send the secret when it asks: (exit code, the console's text)."""
        path = os.path.join(self.dir, "script.py")
        with open(path, "w") as f:
            f.write(script.strip() + "\n")
        master, slave = pty.openpty()
        p = subprocess.Popen([sys.executable, "-I", path, *args], stdin=slave, stdout=slave, stderr=slave,
                             env={"PATH": self.dir + ":/usr/bin:/bin"})
        os.close(slave)
        seen, sent, end = b"", False, time.monotonic() + timeout
        while time.monotonic() < end:
            if select.select([master], [], [], 0.1)[0]:
                try:
                    piece = os.read(master, 65536)
                except OSError:
                    break
                if not piece:
                    break
                seen += piece
            elif p.poll() is not None:
                break
            if not sent and b"SECRET-READY" in seen:
                os.write(master, secret.encode() + b"\n")
                sent = True
        if p.poll() is None:
            p.kill()
        code = p.wait()
        os.close(master)
        self.assertNotIn(PASSWORD, seen.decode())                      # the console never shows it
        if os.path.exists(self.calls):
            with open(self.calls) as f:
                self.assertNotIn("made-up", f.read())                  # no command line and no environment holds it
        return code, seen.decode().replace("\r", "")

    # ---- F93 (d): a journal that was not read proves nothing
    def journal(self, stdout=b"", code=0, marks=("onemind-f8x-a", "onemind-f8x-b")):
        with open(os.path.join(self.dir, "journal"), "wb") as f:
            f.write(stdout)
        self.program("journalctl", f'cat "{self.dir}/journal"; exit {code}')
        _, out = self.on_a_terminal(self.fb.F93_JOURNAL, *marks)
        return self.fb.probe_facts(out, self.fb.JOURNAL_FACTS)

    GOOD = (b"__CURSOR=1\nMESSAGE=onemind-f8x-a\n\n__CURSOR=2\nMESSAGE=the hub answered 401\n\n"
            b"__CURSOR=3\nMESSAGE=onemind-f8x-b\n\n")

    def test_a_journal_that_was_read_and_does_not_hold_the_password_passes(self):
        got = self.journal(self.GOOD)
        self.assertEqual(got, {"JREAD": "0", "JENTRIES": "3", "JMARKS": "2/2", "LOGGED": "0"})
        self.assertTrue(self.fb.journal_clean(got))

    def test_a_failed_empty_or_partly_missing_journal_never_passes(self):
        for why, got in {"journalctl failed": self.journal(self.GOOD, code=1), "failed with nothing": self.journal(b"", code=1),
                         "empty": self.journal(b""), "no entries": self.journal(b"-- No entries --\n"),
                         "the start is gone": self.journal(self.GOOD.split(b"\n\n", 1)[1]),
                         "the end is missing": self.journal(self.GOOD.rsplit(b"__CURSOR=3", 1)[0]),
                         "our line only inside another": self.journal(self.GOOD.replace(b"MESSAGE=onemind-f8x-a", b"MESSAGE=x onemind-f8x-a")),
                         "no lines of ours to look for": self.journal(self.GOOD, marks=())}.items():
            self.assertFalse(self.fb.journal_clean(got), why)
            self.assertNotIn("LOGGED", got, why)                       # no count at all, so no zero to believe

    def test_no_journalctl_at_all_never_passes(self):
        code, out = self.on_a_terminal(self.fb.F93_JOURNAL.replace('"journalctl"', '"no-such-journalctl"'), "onemind-f8x-a", "b")
        self.assertNotEqual(code, 0)
        self.assertFalse(self.fb.journal_clean(self.fb.probe_facts(out, self.fb.JOURNAL_FACTS)))

    def test_the_password_in_any_field_of_any_entry_fails(self):
        for field in (b"MESSAGE=typed ", b"_CMDLINE=python3 type.py "):
            got = self.journal(self.GOOD + b"__CURSOR=4\n" + field + PASSWORD.encode() + b"\n\n")
            self.assertEqual(got.get("LOGGED"), "1")
            self.assertFalse(self.fb.journal_clean(got))

    def test_the_verdict_needs_every_fact(self):
        good = {"JREAD": "0", "JENTRIES": "3", "JMARKS": "2/2", "LOGGED": "0"}
        self.assertTrue(self.fb.journal_clean(good))
        for key, value in (("JREAD", "1"), ("JENTRIES", "0"), ("JENTRIES", ""), ("JMARKS", "1/2"), ("JMARKS", "0/0"),
                           ("JMARKS", "1/1"), ("JMARKS", ""), ("LOGGED", "1"), ("LOGGED", "")):
            self.assertFalse(self.fb.journal_clean({**good, key: value}), (key, value))
        for key in good:
            self.assertFalse(self.fb.journal_clean({k: v for k, v in good.items() if k != key}), key)

    def test_a_journal_that_does_not_take_our_line_stops_the_check(self):
        for logger, journalctl, want in ((0, 0, "0"), (1, 0, "1"), (0, 1, "1")):
            self.program("logger", f"exit {logger}")
            self.program("journalctl", f"exit {journalctl}")
            _, out = self.on_a_terminal(self.fb.F8X_LOG, "onemind-f8x-a")
            self.assertEqual(self.fb.probe_facts(out, ("MARKED",)), {"MARKED": want})

    # ---- the password's way into the guest
    def test_the_setup_sends_the_password_to_curl_on_its_standard_input(self):
        got = []

        class Hub(http.server.BaseHTTPRequestHandler):
            def answer(self):
                got.append((self.path, self.rfile.read(int(self.headers.get("Content-Length") or 0))))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"challenge_id": "c1"}')
            do_GET = do_POST = answer

            def log_message(self, *args):
                pass
        if not shutil.which("curl", path="/usr/bin:/bin"):
            self.skipTest("no curl")
        hub = http.server.HTTPServer(("127.0.0.1", 0), Hub)
        self.addCleanup(hub.server_close)
        self.addCleanup(hub.shutdown)
        threading.Thread(target=hub.serve_forever, daemon=True).start()
        self.program("setpriv", 'shift 3; exec "$@"')
        script = self.fb.F81_OWNER.replace("http://127.0.0.1:8080", f"http://127.0.0.1:{hub.server_port}")
        code, out = self.on_a_terminal(script)
        self.assertEqual(code, 0, out)
        setup = [json.loads(body) for path, body in got if path == "/v1/auth/setup"]
        self.assertEqual([b["password"] for b in setup], [PASSWORD])   # it arrives whole, quotes and backslash too
        self.assertIn("F81PRE ", out)

    def test_the_echo_is_off_before_the_script_asks_and_comes_back(self):
        script = self.fb.F8X_ASK + '\nx = typed_secret()\nimport termios\nprint("LEN=%d ECHO=%d" % (len(x), bool(termios.tcgetattr(0)[3] & termios.ECHO)))'
        self.assertIn(f"LEN={len(PASSWORD)} ECHO=1", self.on_a_terminal(script)[1])

    def test_no_command_line_of_the_harness_holds_the_password(self):
        import inspect
        for f in (self.fb.f81_to_f83, self.fb.f92, self.fb.f93, self.fb.f8x_type, self.fb.sign_in_pictures):
            src = inspect.getsource(f)
            self.assertNotRegex(src, r"\{(vm\.owner_)?password\}")
            for call in re.findall(r"vm\.(?:run|send)\([^\n]*", src):
                self.assertNotIn("password", call)
        for script in (self.fb.F81_OWNER, self.fb.F8X_TYPE, self.fb.F93_JOURNAL):
            self.assertIn("typed_secret()", script)
        self.assertNotIn("sys.argv", self.fb.F81_OWNER)


class Console:
    """The serial console as run_with_secret uses it: it answers from a list."""

    def __init__(self, *answers):
        self.answers, self.sent, self.buf, self.pos = list(answers), [], "", 0

    def here(self):
        return len(self.buf)

    def since(self, i):
        return self.buf[i:]

    def send(self, text):
        self.sent.append(text)
        self.buf += self.answers.pop(0) if self.answers else ""

    def expect(self, pattern, timeout):
        m = re.compile(pattern).search(self.buf, self.pos)
        if not m:
            raise TimeoutError(pattern)
        self.pos = m.end()
        return m


class Asking(unittest.TestCase):
    def setUp(self):
        self.fb = load_firstboot()

    def test_the_password_is_sent_only_after_the_script_asked(self):
        vm = Console("SECRET-READY\n", "DONE=1\n__RC=0__\n")
        self.assertEqual(self.fb.run_with_secret(vm, "python3 x.py", PASSWORD, 5)[0], 0)
        self.assertEqual(vm.sent, ["python3 x.py; echo __R''C=$?__", PASSWORD])
        for answer in ("Traceback\n__RC=1__\n", "nothing\n"):             # it died, or it hangs
            vm = Console(answer)
            with self.assertRaises((RuntimeError, TimeoutError)):
                self.fb.run_with_secret(vm, "python3 x.py", PASSWORD, 5)
            self.assertNotIn(PASSWORD, vm.sent)

    def test_an_echoed_password_is_an_error_that_does_not_repeat_it(self):
        vm = Console("SECRET-READY\n", f"{PASSWORD}\n__RC=0__\n")
        with self.assertRaises(RuntimeError) as caught:
            self.fb.run_with_secret(vm, "python3 x.py", PASSWORD, 5)
        self.assertNotIn(PASSWORD, str(caught.exception))

    def test_typing_stops_the_check_when_the_keyboard_fails(self):
        vm = Console("SECRET-READY\n", "__RC=1__\n")
        vm.owner_password = PASSWORD
        with self.assertRaises(RuntimeError):
            self.fb.f8x_type(vm, "+secret", "+enter")
        self.assertNotIn(PASSWORD, vm.sent[0])


class Pictures(unittest.TestCase):
    """A picture counts as proven only when its pixels, its size and the hub's answers say what its name says."""

    NONE = {"401": 1, "429": 0}

    def setUp(self):
        self.fb = load_firstboot()

    def form(self, fields=(0,), bad=0, wait=0, hint=False, size=(640, 480)):
        w, h = size
        rows = [bytearray(bytes((0x0D, 0x0E, 0x10)) * w) for _ in range(h)]

        def paint(x, y, width, height, colour):
            for row in rows[y:y + height]:
                row[3 * x:3 * (x + width)] = bytes(colour) * width
        for n, marks in enumerate(fields):
            top = 200 + 60 * n
            paint(100, top, 260, 44, SURFACE)
            for k in range(marks):
                paint(112 + 10 * k, top + 19, 5, 5, TEXT)
            if hint:
                paint(112, top + 14, 60, 14, GREY)
        paint(380, 200, 100, 44, (0x5F, 0xC4, 0xCB))
        paint(100, 400, bad, 1, BAD)
        paint(100, 410, wait, 1, WAIT)
        return w, h, b"".join(rows)

    def problems(self, name, form, before=None, after=None, shown=True, size=(1280, 800), mode=None):
        return self.fb.picture_problems(name, size, shown, self.fb.form_measures(*form), before, after, mode)

    def test_the_form_is_read_from_the_pixels(self):
        self.assertEqual(self.fb.form_measures(*self.form(fields=(5, 8), bad=120, wait=7, hint=False)),
                         {"fields": [5, 8], "bad": 120, "wait": 7})
        self.assertEqual(self.fb.form_measures(*self.form(fields=(0,), hint=True))["fields"], [0])   # the grey hint is no text

    def test_each_state_is_told_from_the_others(self):
        after = {"401": 12, "429": 1}
        states = {"at rest": (self.form(), None, None), "someone else": (self.form((5, 0)), None, None),
                  "typing": (self.form((5, 8)), None, None),
                  "wrong password": (self.form((1,), bad=300), self.NONE, after),
                  "waiting": (self.form((5, 0), wait=300), self.NONE, after)}
        for name in states:
            for shown, (form, before, now) in states.items():
                self.assertEqual(not self.problems(name, form, before, now), name == shown, (name, shown))

    def test_a_state_needs_the_hubs_answer_too(self):
        for name, form in (("wrong password", self.form((1,), bad=300)), ("waiting", self.form((5, 0), wait=300))):
            for before, after in ((None, None), (self.NONE, None), (self.NONE, self.NONE)):
                self.assertTrue(self.problems(name, form, before, after), (name, before, after))

    def test_another_screen_is_never_a_proof(self):
        for name in self.fb.PICTURES:
            self.assertIn("not the sign-in picture", self.problems(name, self.form(), shown=False))

    def test_1366_by_768_means_exactly_that(self):
        ok = dict(size=(1366, 768), mode="1366x768")
        self.assertEqual(self.problems("1366 by 768", self.form(), **ok), [])
        for change in ({"size": (1360, 768)}, {"size": (1280, 800)}, {"mode": "1360x768"}, {"mode": None}):
            self.assertTrue(self.problems("1366 by 768", self.form(), **{**ok, **change}), change)

    def png(self, width, height, pixels, step=3):
        """A PNG with each of the five row filters in turn."""
        def chunk(kind, body):
            return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
        rows, above = b"", bytes(width * step)
        for y in range(height):
            row = b"".join(pixels[3 * (y * width + x):3 * (y * width + x) + 3] + b"\xff" * (step - 3) for x in range(width))
            kind, line = y % 5, bytearray()
            for k, v in enumerate(row):
                a, b, c = row[k - step] if k >= step else 0, above[k], above[k - step] if k >= step else 0
                near = min((abs(b - c), 0, a), (abs(a - c), 1, b), (abs(a + b - 2 * c), 2, c))[2]
                line.append((v - (0, a, b, (a + b) // 2, near)[kind]) & 255)
            rows, above = rows + bytes([kind]) + bytes(line), row
        return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2 if step == 3 else 6, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))

    def test_the_compositors_png_is_read_as_it_is(self):
        pixels = bytes((x * 7 + y * 13 + c * 31) % 256 for y in range(11) for x in range(9) for c in range(3))
        for step in (3, 4):
            self.assertEqual(self.fb.png_pixels(self.png(9, 11, pixels, step)), (9, 11, pixels))
        for bad in (b"", b"GIF89a", self.png(9, 11, pixels)[:60]):
            with self.assertRaises((ValueError, TypeError, zlib.error)):
                self.fb.png_pixels(bad)

    def test_a_run_without_pictures_says_so_for_each_and_records_no_result(self):
        with tempfile.TemporaryDirectory() as work:
            listed = self.fb.sign_in_pictures(None, work, False)
            self.assertEqual({p["picture"] for p in listed}, set(self.fb.PICTURES))
            self.assertFalse(any(p["proven"] for p in listed))
            self.assertTrue(os.path.exists(os.path.join(work, "sign-in-pictures.json")))
        self.assertEqual(self.fb.RESULTS, [])


if __name__ == "__main__":
    unittest.main()
