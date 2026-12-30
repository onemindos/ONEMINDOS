# SPDX-License-Identifier: Apache-2.0
"""UX-07 (#242): the box's own screen. view()/render() are pure functions of the facts the box has.

The QR code comes from Debian's qrencode (founder rule "Debian native first", 2026-12-06; Debian-native audit row 60),
not a hand-written encoder. These tests feed the screen what qrencode 4.1.1 really printed for known payloads
(fixtures/qrencode-4.1.1.json) and, where qrencode is installed, check the real tool still prints exactly that.
CI installs it and sets ONEMIND_REQUIRE_QRENCODE=1, so there the real-tool checks never skip."""
import hashlib, importlib.util, json, os, re, shutil, subprocess, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LIB = os.path.join(ROOT, "os", "rootfs", "layers", "onemind", "usr", "lib")
spec = importlib.util.spec_from_file_location("onemind_screen", os.path.join(LIB, "onemind", "onemind_screen.py"))
sc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sc)
def read(*p):
    with open(os.path.join(ROOT, *p)) as f:
        return f.read()

PHONE_QR = ("onemind-join:v2?hub=https%3A%2F%2Fonemind.local&ca=" + "a" * 64
            + "&code=23456789ABCD2345&kind=phone")
with open(os.path.join(ROOT, "test", "unit", "fixtures", "qrencode-4.1.1.json")) as _f:
    RECORDED = {(c["text"], c["level"]): [[int(b) for b in row] for row in c["rows"]] for c in json.load(_f)["codes"]}
REAL_QRENCODE = shutil.which("qrencode")
REQUIRE_QRENCODE = os.environ.get("ONEMIND_REQUIRE_QRENCODE") == "1"


class FakeQrencode:
    """Stands in for subprocess.run with what qrencode printed for the recorded payloads (ASCII: '##' dark)."""

    def __init__(self):
        self.calls = []

    def __call__(self, argv, **kw):
        self.calls.append((argv, kw))
        level = argv[argv.index("-l") + 1]
        m = RECORDED[(kw["input"].decode("utf-8"), level)]
        out = "".join("".join("##" if v else "  " for v in row) + "\n" for row in m)
        return subprocess.CompletedProcess(argv, 0, out.encode("ascii"), b"")


def recorded_qrencode(test):
    fake = FakeQrencode()
    patch = mock.patch.object(sc, "_run", fake)
    patch.start()
    test.addCleanup(patch.stop)
    return fake


def digest(m):
    return hashlib.sha256("\n".join("".join(map(str, r)) for r in m).encode()).hexdigest()


class Qr(unittest.TestCase):
    def setUp(self):
        self.fake = recorded_qrencode(self)

    def test_runs_debians_qrencode_with_the_payload_on_stdin(self):
        m = sc.qr_matrix("http://192.0.2.10:8080/", "M")
        argv, kw = self.fake.calls[-1]
        self.assertEqual(argv, ["/usr/bin/qrencode", "-t", "ASCII", "-m", "0", "-l", "M", "-8"])
        self.assertEqual(kw["input"], b"http://192.0.2.10:8080/")   # never on the command line (pairing codes)
        self.assertLessEqual(kw["timeout"], 10)
        self.assertEqual(m, RECORDED[("http://192.0.2.10:8080/", "M")])

    def test_sizes_follow_the_version(self):
        self.assertEqual(len(sc.qr_matrix("A", "M")), 21)
        self.assertEqual(len(sc.qr_matrix("http://192.0.2.10:8080/", "M")), 25)
        self.assertEqual(len(sc.qr_matrix("x" * 100, "L")), 37)
        self.assertEqual(len(sc.qr_matrix(PHONE_QR, "L")), 45)
        with self.assertRaises(ValueError):
            sc.qr_matrix("x" * 200, "L")                      # versions 1-7 only: the screen has room for that
        with self.assertRaises(ValueError):
            sc.qr_matrix("A", "H")

    def test_fixed_patterns(self):
        m = sc.qr_matrix("http://192.0.2.10:8080/", "M")
        n = len(m)
        for r0, c0 in ((0, 0), (0, n - 7), (n - 7, 0)):
            ring = [[m[r0 + r][c0 + c] for c in range(7)] for r in range(7)]
            self.assertEqual(ring[0], [1] * 7)
            self.assertEqual(ring[3][3], 1)
            self.assertEqual(ring[1][1:6], [0] * 5)
        self.assertEqual([m[6][i] for i in range(8, n - 8)], [1 - i % 2 for i in range(8, n - 8)])   # timing
        self.assertEqual(m[n - 8][8], 1)                                                              # dark module
        self.assertEqual([m[18][16:21], m[16][16:21]], [[1, 0, 1, 0, 1], [1, 1, 1, 1, 1]])            # alignment (v2)

    def test_known_answers(self):
        got = {k: digest(sc.qr_matrix(*k)) for k in RECORDED}
        self.assertEqual(len(set(got.values())), len(got))        # different texts, different codes
        self.assertEqual(got, EXPECTED)

    def test_terminal_rows_are_black_on_white_with_a_quiet_zone(self):
        lines = sc.qr_lines("A")
        self.assertTrue(all(l.startswith("\x1b[30;47m") and l.endswith("\x1b[0m") for l in lines))
        body = re.sub(r"\x1b\[[0-9;]*m", "", lines[0])
        self.assertEqual(len(body), 21 + 4)
        self.assertEqual(len(lines), (21 + 4 + 1) // 2)
        self.assertTrue(body.startswith("  "))                    # top-left quiet zone is blank (white)


class QrWithoutTheTool(unittest.TestCase):
    """qrencode missing, failing or printing nonsense: no QR, and the screen still shows the address as text."""

    def test_missing_tool_or_bad_output_means_no_code(self):
        def missing(argv, **kw):
            raise FileNotFoundError(argv[0])

        def failing(argv, **kw):
            raise subprocess.CalledProcessError(1, argv)

        def garbage(argv, **kw):
            return subprocess.CompletedProcess(argv, 0, b"not a qr code\n", b"")

        for run in (missing, failing, garbage):
            with mock.patch.object(sc, "_run", run):
                self.assertIsNone(sc.qr_matrix("http://192.0.2.10:8080/"), run.__name__)
                self.assertEqual(sc.qr_lines("http://192.0.2.10:8080/"), [], run.__name__)
                out = sc.render({**FACTS, "setup_open": True})
                self.assertIn("http://192.0.2.10:8080/", out)
                self.assertNotIn("\x1b[30;47m", out)
                pair = {"role": "hub", "host": "box", "name": None, "ready": True, "tls": True,
                        "addrs": [], "setup_open": False, "phone_pair": PHONE_QR}
                self.assertIn("Open Phone in Add a machine", sc.render(pair, height=60))   # the pairing note instead


@unittest.skipUnless(REAL_QRENCODE or REQUIRE_QRENCODE, "qrencode is not installed (CI installs it and requires it)")
class RealQrencode(unittest.TestCase):
    """The recorded fixtures are what the real tool prints (Debian trixie and the CI runner ship qrencode 4.1.1)."""

    def test_the_tool_prints_the_recorded_matrices(self):
        self.assertIsNotNone(REAL_QRENCODE, "ONEMIND_REQUIRE_QRENCODE=1 but qrencode is not on PATH")
        with mock.patch.object(sc, "QRENCODE", REAL_QRENCODE):
            for (text, level), m in RECORDED.items():
                self.assertEqual(sc.qr_matrix(text, level), m, (text, level))


FACTS = {"host": "onemind", "name": None, "addrs": ["192.0.2.10"], "role": None, "setup_open": False, "ready": False}


class Image(unittest.TestCase):
    def test_both_package_lists_ship_qrencode_and_the_build_checks_it(self):
        for leg in ("debian", "ubuntu"):
            self.assertRegex(read("os", "rootfs", "packages", f"{leg}-common.txt"), r"(?m)^qrencode$", leg)
        self.assertRegex(read("os", "rootfs", "Containerfile"), r"for t in [^;]*\bqrencode; do command -v")


class View(unittest.TestCase):
    def setUp(self):
        recorded_qrencode(self)

    def test_a_fresh_box_says_how_to_finish_setup(self):
        head, lines, url = sc.view({**FACTS, "setup_open": True})
        self.assertEqual(head, "FINISH SETUP")
        text = "\n".join(lines)
        self.assertIn("http://192.0.2.10:8080/", text)
        self.assertIn("onemind.local:8080", text)
        self.assertEqual(url, "http://192.0.2.10:8080/")

    def test_setup_shows_the_one_time_code(self):
        text = "\n".join(sc.view({**FACTS, "setup_open": True, "setup_code": "12345678"})[1])
        self.assertIn("Setup code (the page asks for it): 12345678", text)
        self.assertNotIn("Setup code", "\n".join(sc.view({**FACTS, "setup_open": True})[1]))

    def test_a_box_before_anything_answers_is_treated_as_setup(self):
        self.assertEqual(sc.view(FACTS)[0], "FINISH SETUP")

    def test_without_a_network_address_it_says_so_and_draws_no_qr(self):
        head, lines, url = sc.view({**FACTS, "addrs": [], "setup_open": True})
        self.assertIsNone(url)
        self.assertIn("no network yet", "\n".join(lines))

    def test_a_running_hub_shows_the_dashboard_address(self):
        head, lines, url = sc.view({**FACTS, "role": "hub", "ready": True})
        self.assertEqual(head, "ONEMIND IS RUNNING")
        self.assertEqual(url, "https://192.0.2.10/")
        text = "\n".join(lines)
        self.assertIn("https://onemind.local/", text)
        self.assertNotIn("8080", text)

    def test_tls_on_a_non_hub_role_value_still_shows_https(self):
        head, lines, url = sc.view({**FACTS, "role": "standalone", "tls": True, "ready": True})
        self.assertEqual(url, "https://192.0.2.10/")
        self.assertNotIn("8080", "\n".join(lines))

    def test_the_setup_wizard_stays_on_8080_even_with_tls_set(self):
        self.assertEqual(sc.view({**FACTS, "tls": True, "setup_open": True})[2], "http://192.0.2.10:8080/")

    def test_gather_reads_tls_from_gateway_env(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "data", "onemind", "etc"))
            self.assertFalse(sc.gather(d)["tls"])
            with open(os.path.join(d, "data", "onemind", "etc", "gateway.env"), "w") as f:
                f.write("ONEMIND_NET_TLS=1\n")
            self.assertTrue(sc.gather(d)["tls"])

    def test_a_hub_that_is_still_starting(self):
        self.assertEqual(sc.view({**FACTS, "role": "hub"})[0], "ONEMIND IS STARTING")

    def test_workers_point_at_the_hub_and_draw_no_code(self):
        head, lines, url = sc.view({**FACTS, "role": "worker", "ready": True})
        self.assertIsNone(url)
        self.assertIn("hub", "\n".join(lines))

    def test_the_screen_never_shows_a_token(self):
        for facts in (FACTS, {**FACTS, "setup_open": True}, {**FACTS, "role": "hub", "ready": True}):
            out = sc.render(facts)
            self.assertNotRegex(out, r"(?i)owner token:|join_token|[A-Za-z0-9_-]{32,}")
            self.assertIn("never shown on this screen", sc.render({**FACTS, "setup_open": True}))

    def test_render_includes_the_qr_only_with_an_address(self):
        self.assertIn("\x1b[30;47m", sc.render({**FACTS, "setup_open": True}))
        self.assertNotIn("\x1b[30;47m", sc.render({**FACTS, "addrs": [], "setup_open": True}))


class BoxCode(unittest.TestCase):
    """D-028, N-1 b: the code that proves a person stands at the box, shown only on this screen."""

    def setUp(self):
        recorded_qrencode(self)

    def write(self, d, doc):
        os.makedirs(os.path.join(d, "data", "onemind", "gateway"), exist_ok=True)
        with open(os.path.join(d, *sc.BOX_CODE), "w") as f:
            f.write(doc if isinstance(doc, str) else __import__("json").dumps(doc))

    def test_pairing_display_can_only_replace_the_ready_hub_url(self):
        base = {"role": "hub", "host": "box", "name": None, "ready": True, "tls": True,
                "addrs": [], "setup_open": False, "phone_pair": PHONE_QR}
        self.assertEqual(sc.view(base)[2], PHONE_QR)
        self.assertIn("PAIR A PHONE", sc.render(base, height=30))
        self.assertIn("Open Phone in Add a machine", sc.render(base, height=25))
        self.assertEqual(sc.view({**base, "role": "worker"})[2], None)
        approved = {**base, "box_code": {"code": "234567", "what": "approval"}}
        self.assertEqual(sc.view(approved)[0], "CONFIRM AT THE BOX")
        self.assertNotIn("PAIR A PHONE", sc.render(approved))

    def test_a_live_code_is_the_headline(self):
        head, lines, _ = sc.view({**FACTS, "role": "hub", "ready": True,
                                  "box_code": {"code": "482913", "what": "approve backup.restore"}})
        self.assertEqual(head, "CONFIRM AT THE BOX")
        text = "\n".join(lines)
        self.assertIn("Code:  482 913", text)
        self.assertIn("approve backup.restore", text)
        self.assertIn("https://192.0.2.10/", text)  # the usual lines stay below it

    def test_gather_reads_only_a_live_well_formed_code(self):
        import tempfile, time as t
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(sc.gather(d)["box_code"])
            self.write(d, {"code": "123456", "what": "x", "expires_at": int(t.time()) + 60})
            self.assertEqual(sc.gather(d)["box_code"], {"code": "123456", "what": "x"})
            self.write(d, {"code": "123456", "what": "x", "expires_at": int(t.time()) - 1})
            self.assertIsNone(sc.gather(d)["box_code"])  # expired: gone from the screen
            for bad in ("not json", "[]", '{"code": "12ab56", "expires_at": 9999999999}'):
                self.write(d, bad)
                self.assertIsNone(sc.gather(d)["box_code"])

    def test_the_gateway_unit_names_the_file_the_screen_reads(self):
        unit = read("os", "rootfs", "layers", "onemind", "usr", "lib", "systemd", "system", "onemind-gateway.service")
        self.assertIn("ONEMIND_IDENTITY_BOX_CODE_FILE=/" + "/".join(sc.BOX_CODE), unit)


class SerialConsole(unittest.TestCase):
    """#1724: a VM whose console is serial-only (Proxmox `vga: serial0`) never shows tty1, so the box code also goes
    to the serial system console, where first boot's opt-in allows it, and never to the journal."""

    def test_one_line_when_a_code_appears_and_one_when_it_is_gone(self):
        live = {"box_code": {"code": "482913", "what": "claim this box"}}
        line, shown = sc.serial_notice(None, live)
        self.assertEqual(shown, "482913")
        self.assertIn("ONEMIND BOX CODE: 482 913 for: claim this box", line)
        self.assertIn("works once, for 2 minutes", line)
        self.assertEqual(sc.serial_notice(shown, live), (None, "482913"))          # each 5 s loop: nothing new
        line, shown = sc.serial_notice(shown, {"box_code": {"code": "105322", "what": ""}})
        self.assertTrue(line.startswith("ONEMIND BOX CODE: 105 322 (type it"), line)
        line, shown = sc.serial_notice(shown, {"box_code": None})
        self.assertEqual((line, shown), ("ONEMIND BOX CODE: used or expired, nothing to type now", None))
        self.assertEqual(sc.serial_notice(None, {"box_code": None}), (None, None))  # never a code: never a line

    def test_a_request_cannot_send_terminal_escapes(self):
        line, _ = sc.serial_notice(None, {"box_code": {"code": "123456", "what": "x\x1b[2Jy\r\nz"}})
        self.assertNotIn("\x1b", line)
        self.assertNotIn("\n", line)
        self.assertIn("for: x[2Jyz", line)

    def put(self, d, rel, text):
        path = os.path.join(d, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)

    def test_the_serial_console_gets_it_only_with_the_owners_opt_in(self):
        import contextlib, io, json, tempfile
        with tempfile.TemporaryDirectory() as d:
            for t in ("tty0", "tty1", "ttyS0"):
                self.put(d, "dev/" + t, "")
            self.put(d, "sys/class/tty/console/active", "tty0 ttyS0\n")
            state = {"schema": 1, "role": "hub", "name": "x", "node_id": "n"}
            self.put(d, "data/onemind/firstboot/state.json", json.dumps(state))
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(sc.to_serials("ONEMIND BOX CODE: 482 913", d), 0)    # no opt-in: nothing
                self.put(d, "data/onemind/firstboot/state.json", json.dumps({**state, "secrets_serial": "yes"}))
                self.assertEqual(sc.to_serials("ONEMIND BOX CODE: 482 913", d), 1)
            with open(os.path.join(d, "dev", "ttyS0"), newline="") as f:
                self.assertEqual(f.read(), "ONEMIND BOX CODE: 482 913\r\n")
            for t in ("tty0", "tty1"):                                           # the screen draws its own
                with open(os.path.join(d, "dev", t)) as f:
                    self.assertEqual(f.read(), "")
            self.assertEqual(out.getvalue(), "")                                 # standard output is the journal

    def test_main_shows_the_code_on_the_serial_console_and_the_screen(self):
        src = read("os", "rootfs", "layers", "onemind", "usr", "lib", "onemind", "onemind_screen.py")
        loop = src[src.index("def main():"):]
        self.assertIn("line, shown = serial_notice(shown, info)", loop)
        self.assertIn("to_serials(line)", loop)
        self.assertNotIn("print(", loop)


class Wiring(unittest.TestCase):
    def test_unit_takes_tty1_from_the_login_prompt_and_is_enabled_by_symlink(self):
        unit = read("os", "rootfs", "layers", "onemind", "usr", "lib", "systemd", "system", "onemind-screen.service")
        self.assertIn("Conflicts=getty@tty1.service", unit)
        self.assertIn("Restart=always", unit)
        self.assertIn("ExecStart=/usr/lib/onemind/onemind-screen", unit)
        link = os.path.join(LIB, "systemd", "system", "multi-user.target.wants", "onemind-screen.service")
        self.assertEqual(os.readlink(link), "../onemind-screen.service")
        self.assertTrue(os.access(os.path.join(LIB, "onemind", "onemind-screen"), os.X_OK))

    def test_wrapper_uses_the_gateway_python(self):
        self.assertIn("/usr/lib/onemind/gateway/venv/bin/python3 -I /usr/lib/onemind/onemind_screen.py",
                      read("os", "rootfs", "layers", "onemind", "usr", "lib", "onemind", "onemind-screen"))

    def test_the_screen_only_reads(self):
        src = read("os", "rootfs", "layers", "onemind", "usr", "lib", "onemind", "onemind_screen.py")
        self.assertNotRegex(src, r"owner-token|secrets|join-token")



class SafeScreen(unittest.TestCase):
    """Live bug #1849: when the screen session cannot start, the box's display shows how to reach it, never a secret."""

    SECRETS = {"setup_code": "SETUP-7Q2K", "box_code": {"code": "481516", "what": "unlock"},
               "phone_pair": "onemind-join:v2?code=PAIRCODE"}

    def setUp(self):
        self.fake = recorded_qrencode(self)

    def info(self, **kv):
        return {"tls": False, "setup_code": None, "box_code": None, "phone_pair": None, "host": "onemind-7k2m9q",
                "addrs": ["192.0.2.10"], "role": None, "name": None, "setup_open": False, "ready": True, **kv}

    def test_a_set_up_box_shows_its_name_its_https_addresses_and_a_qr_of_the_ip(self):
        lines, url = sc.safe_view(self.info())
        self.assertEqual(url, "https://192.0.2.10/")
        self.assertIn("Box: onemind-7k2m9q", lines)
        self.assertIn("   https://onemind-7k2m9q.local/", lines)
        self.assertIn("   https://192.0.2.10/", lines)
        self.assertEqual(lines[-1], "Open this address on your phone or computer to finish setup or send diagnostics.")
        text = sc.render_safe(self.info(name="Kitchen box"))
        self.assertIn("Box: Kitchen box", text)
        self.assertIn("\x1b[30;47m", text)                              # the QR code is drawn
        self.assertEqual(self.fake.calls[-1][1]["input"], b"https://192.0.2.10/")

    def test_while_setup_is_open_it_points_at_the_wizard(self):
        lines, url = sc.safe_view(self.info(setup_open=True, ready=False))
        self.assertEqual(url, "http://192.0.2.10:8080/")
        self.assertIn("   http://onemind-7k2m9q.local:8080/", lines)

    def test_without_an_address_it_says_so_and_the_qr_holds_the_name(self):
        lines, url = sc.safe_view(self.info(addrs=[]))
        self.assertEqual(url, "https://onemind-7k2m9q.local/")
        self.assertIn("   (no network address yet: plug in the network cable)", lines)

    def test_it_never_shows_a_secret(self):
        text = sc.render_safe(self.info(setup_open=True, **self.SECRETS))
        for secret in ("SETUP-7Q2K", "481516", "PAIRCODE", "token"):
            self.assertNotIn(secret, text)

    def run_safe(self, args, wait, gather=None, stdin=None):
        import tempfile
        out = tempfile.NamedTemporaryFile("r", delete=False)
        self.addCleanup(os.unlink, out.name)
        ticks = iter(range(0, 10_000, 5))
        execv = mock.Mock(side_effect=RuntimeError("exec"))
        with mock.patch.dict(os.environ, ONEMIND_SCREEN_TTY=out.name), \
                mock.patch.object(sc.sys, "stdin", stdin or mock.Mock(isatty=lambda: False)):
            try:
                code = sc.safe_main(args, gather=gather or (lambda: self.info(setup_open=True, **self.SECRETS)),
                                    clock=lambda: next(ticks), wait=wait, execv=execv)
            except RuntimeError:
                code = "exec"
        return code, open(out.name).read(), execv

    def test_main_draws_it_without_the_secrets_gather_found_and_returns_after_the_time(self):
        waits = []
        code, text, execv = self.run_safe(["--for", "12"], lambda r, w, x, t: waits.append(t) or ([], [], []))
        self.assertEqual(code, 0)
        self.assertEqual(len(waits), 2)            # ends at 0 + 12: draws at 5 and 10, stops at 15
        self.assertIn("THE SCREEN COULD NOT START", text)
        for secret in ("SETUP-7Q2K", "481516", "PAIRCODE"):
            self.assertNotIn(secret, text)
        execv.assert_not_called()

    def test_after_a_sign_out_it_says_signed_out_not_could_not_start(self):
        """Issue #2385: greetd shows this page after a sign-out too; a fresh mark from the session tells the two apart."""
        waits = []
        code, text, _ = self.run_safe(["--for", "6"], lambda r, w, x, t: waits.append(t) or ([], [], []))
        self.assertIn(sc.SAFE_HEAD, text)
        out_text = sc.render_safe(self.info(), ended_by_sign_out=True, sign_in=True)
        self.assertIn(sc.SIGNED_OUT_HEAD, out_text)
        self.assertNotIn("COULD NOT START", out_text)
        self.assertIn(sc.SIGNED_OUT_LINE, out_text)
        self.assertIn("Press Enter to sign in on this screen.", out_text)
        self.assertIn("   https://192.0.2.10/", out_text)                 # still how to reach the box
        self.assertNotIn(sc.SIGN_IN_LINE, sc.render_safe(self.info(), ended_by_sign_out=True, sign_in=False))
        self.assertNotIn("SIGNED OUT", sc.render_safe(self.info()))

    def test_only_a_fresh_sign_out_mark_counts(self):
        stat = lambda age: (lambda p: type("S", (), {"st_mtime": 1000.0 - age})())
        read = lambda text: (lambda p: text)
        self.assertTrue(sc.signed_out("/m", now=lambda: 1000.0, stat=stat(2), read=read("signed-out\n")))
        self.assertFalse(sc.signed_out("/m", now=lambda: 1000.0, stat=stat(61), read=read("signed-out\n")))
        self.assertFalse(sc.signed_out("/m", now=lambda: 1000.0, stat=stat(-5), read=read("signed-out\n")))
        self.assertFalse(sc.signed_out("/m", now=lambda: 1000.0, stat=stat(2), read=read("crashed\n")))

        def missing(p):
            raise FileNotFoundError(p)
        self.assertFalse(sc.signed_out("/m", stat=missing))
        self.assertEqual(sc.SESSION_ENDED, "/run/onemind-session/ended")

    def test_the_greeter_reads_the_mark_once_and_words_the_page_by_it(self):
        import tempfile
        out = tempfile.NamedTemporaryFile("r", delete=False)
        self.addCleanup(os.unlink, out.name)
        ticks, asked = iter(range(0, 10_000, 5)), []
        with mock.patch.dict(os.environ, ONEMIND_SCREEN_TTY=out.name), \
                mock.patch.object(sc.sys, "stdin", mock.Mock(isatty=lambda: False)):
            sc.safe_main(["--for", "12"], gather=lambda: self.info(), clock=lambda: next(ticks),
                         wait=lambda r, w, x, t: ([], [], []), execv=mock.Mock(),
                         ended=lambda: asked.append(1) or True)
        text = open(out.name).read()
        self.assertEqual(len(asked), 1)
        self.assertIn(sc.SIGNED_OUT_HEAD, text)
        self.assertNotIn("COULD NOT START", text)

    def test_enter_opens_the_sign_in_for_a_console_account(self):
        stdin = mock.Mock(isatty=lambda: True, readline=lambda: "\n")
        code, _, execv = self.run_safe(["--sign-in", "/usr/bin/tuigreet", "--cmd", "x"],
                                       lambda r, w, x, t: (r, [], []), stdin=stdin)
        self.assertEqual(code, "exec")
        execv.assert_called_once_with("/usr/bin/tuigreet", ["/usr/bin/tuigreet", "--cmd", "x"])

    def test_bad_arguments_are_refused(self):
        for args in (["--for"], ["--for", "soon"], ["--sign-in"], ["--bogus"]):
            with self.assertRaises(SystemExit):
                sc.safe_options(args)
        with self.assertRaises(SystemExit):
            with mock.patch.object(sc.sys, "argv", ["onemind-screen", "--bogus"]):
                sc.main()

EXPECTED = {  # sha256 of the rows ("0"/"1" per module, newline between rows) qrencode 4.1.1 printed
    ("http://192.0.2.10:8080/", "M"): "cbf13baacc4c531ce31bf1098920a17905d8d604c788fdd1477dee1e55140806",
    ("http://onemind.local:8080/", "L"): "754e9b994de2b0c6a5ceb6679e2474e9cd08f71ac9eb7ddb83523ae0bdcd8d29",
    ("A", "M"): "177b3a1897a152aee17ab1ee4b667913c6bb873e6ba357debfc5ba243dabff0e",
    ("http://box-with-a-long-name.example.test:8080/some/path?code=12345678", "M"): "ccdcb5c96c8dfd06d4bc8e89ef9f6a71842dfeb3fadc566003a7dcbcfcb49cbf",
    ("x" * 100, "L"): "8329f9290d7ddd42f689b11d49a87d8bfd8f0f431685f76b1392a6d5bad9bc6d",
    ("https://192.0.2.10/", "M"): "74db1b6ac887d3ccf488ba1e6c0d8e96a6901a53d33b52837e090ffcf1b67767",
    (PHONE_QR, "L"): "a1bb597d4d71658136c237ce238d3a488b2a33d44246178bfc10a3949c4fd28f",
}

if __name__ == "__main__":
    unittest.main()
