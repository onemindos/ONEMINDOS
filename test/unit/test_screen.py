# SPDX-License-Identifier: Apache-2.0
"""UX-07 (#242): the box's own screen. view()/render() are pure functions of the facts the box has.

The QR code comes from Debian's qrencode (founder rule "Debian native first", 2026-12-06; Debian-native audit row 60),
not a hand-written encoder. These tests feed the screen what qrencode 4.1.1 really printed for known payloads
(fixtures/qrencode-4.1.1.json) and, where qrencode is installed, check the real tool still prints exactly that.
CI installs it and sets ONEMIND_REQUIRE_QRENCODE=1, so there the real-tool checks never skip."""
import hashlib, importlib.util, json, os, re, shutil, subprocess, unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock
from urllib.parse import urlencode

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
        for facts in (FACTS, {**FACTS, "setup_open": True}, {**FACTS, "role": "hub", "ready": True},
                      {**FACTS, "role": "worker"}, {**FACTS, "role": "leaf", "joined": True}):
            with self.subTest(facts=facts):
                out = sc.render(facts)
                self.assertNotRegex(out, r"(?i)owner token:|join_token|[A-Za-z0-9_-]{32,}")
                self.assertIn("never shown on this screen", sc.render({**FACTS, "setup_open": True}))

    def test_render_includes_the_qr_only_with_an_address(self):
        self.assertIn("\x1b[30;47m", sc.render({**FACTS, "setup_open": True}))
        self.assertNotIn("\x1b[30;47m", sc.render({**FACTS, "addrs": [], "setup_open": True}))


class WorkerScreen(unittest.TestCase):
    def setUp(self):
        recorded_qrencode(self)
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name
        self.paths = sc.fb.Paths(self.root)

    def write(self, path, text):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def role(self, role="worker"):
        self.write(self.paths.state, json.dumps({"role": role, "name": "Workshop box"}))

    def joined(self, role="worker", hub="https://hub.example.test:443/"):
        self.write(self.paths.fabric_state, json.dumps({"schema": "onemind.fabric.state/v1", "role": role,
                                                        "hub_url": hub,
                                                        "joined_at": "2026-12-08T00:00:00Z"}))

    def gather(self, leafz=(None, "")):
        def get(url, **kwargs):
            return leafz if url == "http://127.0.0.1:8222/leafz" else (None, "")

        with mock.patch.object(sc, "_get", side_effect=get), \
                mock.patch.object(sc, "addresses", return_value=FACTS["addrs"]), \
                mock.patch.object(sc.socket, "gethostname", return_value=FACTS["host"]):
            return sc.gather(self.root)

    def test_worker_waiting_for_approval(self):
        self.role()
        self.assertNotIn("Match code", sc.render(self.gather()))
        self.write(self.paths.join_match_code, "K7-4QXZ\n")
        text = sc.render(self.gather())
        for line in ("WAITING FOR THE OWNER'S APPROVAL", "Box: Workshop box", "Job: Worker of a OneMind hub",
                     "Hub: not joined yet", "Address: 192.0.2.10", "Match code: K7-4QXZ",
                     "1. On the hub's dashboard, open Approvals."):
            self.assertIn(line, text)

    def test_joined_worker_with_link_up(self):
        self.role()
        self.joined()
        text = sc.render(self.gather((200, '{"leafnodes": 1, "leafs": [{"name": "hub", "rtt": "1ms"}]}')))
        for line in ("CONNECTED TO THE HUB", "Hub: hub.example.test", "Box: Workshop box", "Address: 192.0.2.10",
                     "Manage it from the hub's dashboard at hub.example.test: Devices."):
            self.assertIn(line, text)

    def test_joined_worker_with_link_down(self):
        self.role()
        self.joined()
        for probe in ((200, '{"leafnodes": 0}'), (None, ""), (200, "invalid response")):
            with self.subTest(probe=probe):
                text = sc.render(self.gather(probe))
                self.assertIn("THE HUB CANNOT BE REACHED", text)
                self.assertIn("Hub: hub.example.test", text)
                self.assertNotIn("CONNECTED", text)

    def test_the_hub_is_shown_by_name_and_address_when_the_worker_knows_both(self):
        self.write(self.paths.state, json.dumps({"role": "worker", "name": "Workshop box",
                                                 "hub": "https://onemind-qh79et.local:443", "hub_addr": "192.168.1.236"}))
        self.joined(hub="https://192.168.1.236:443/")
        self.assertIn("Hub: onemind-qh79et, 192.168.1.236", sc.render(self.gather()))
        self.joined(hub="https://onemind-qh79et.local/")        # by name only: the name alone
        self.write(self.paths.state, json.dumps({"role": "worker", "name": "Workshop box"}))
        self.assertIn("Hub: onemind-qh79et\n", sc.render(self.gather()))

    def test_joined_leaf(self):
        self.role("leaf")
        self.joined("leaf", hub="https://192.0.2.20/")
        text = sc.render(self.gather())
        self.assertIn("Job: Leaf of a OneMind hub", text)
        self.assertIn("THE HUB CANNOT BE REACHED", text)
        self.assertIn("Hub: 192.0.2.20", text)

    def test_the_screen_omits_sensitive_join_data(self):
        self.role()
        self.write(self.paths.join_match_code, "7KQ4-M2XP-9D3F\n")
        text = sc.render(self.gather())
        self.assertNotIn("Match code", text)
        self.assertNotIn("7KQ4-M2XP-9D3F", text)
        userinfo, query_value = "example-userinfo", "example-query-value"
        query = urlencode({"token": query_value})
        self.joined(hub=f"https://account:{userinfo}@hub.example.test/?{query}")
        text = sc.render(self.gather())
        self.assertIn("Hub: hub.example.test", text)
        for value in (userinfo, query_value, "7KQ4-M2XP-9D3F"):
            self.assertNotIn(value, text)

    def test_firstboot_publishes_only_the_active_match_code(self):
        self.role()
        ticket = "onemind-join:v1?code=7KQ4-M2XP-9D3F&ca=" + "a" * 64 + "&hub=https%3A%2F%2Fhub.example.test"
        self.write(self.paths.join_code, ticket + "\n")

        def stream(argv, env, show):
            show("Code        7KQ4-M2XP-9D3F   <- check this matches the card on your phone")
            self.assertNotIn("Match code", sc.render(self.gather()))
            show("Code        K7-4QXZ   <- check this matches the card on your phone")
            self.assertIn("Match code: K7-4QXZ", sc.render(self.gather()))
            if approved:
                show("Approved.")
                self.assertNotIn("Match code", sc.render(self.gather()))
            return 1

        with mock.patch.object(sc.fb, "run_stream", side_effect=stream), \
                mock.patch.object(sc.fb, "log"), mock.patch.object(sc.fb, "console"):
            for approved in (False, True):
                with self.subTest(approved=approved):
                    self.assertEqual(sc.fb.join(self.paths), 1)
                    self.assertFalse(Path(self.paths.join_match_code).exists())

    def test_a_join_that_ended_says_needs_attention_and_the_next_attempt_clears_it(self):
        self.role()
        ticket = "onemind-join:v1?code=7KQ4-M2XP-9D3F&ca=" + "a" * 64 + "&hub=https%3A%2F%2Fhub.example.test"
        self.write(self.paths.join_code, ticket + "\n")
        self.assertIn("GETTING READY TO JOIN THE HUB", sc.render(self.gather()))

        def stream(argv, env, show):
            self.assertFalse(Path(self.paths.join_ended).exists())     # an attempt in progress is not "ended"
            return rc

        with mock.patch.object(sc.fb, "run_stream", side_effect=stream), \
                mock.patch.object(sc.fb, "log"), mock.patch.object(sc.fb, "console"):
            rc = 1
            self.assertEqual(sc.fb.join(self.paths), 1)
            self.assertEqual(oct(Path(self.paths.join_ended).stat().st_mode & 0o777), "0o644")
            self.assertIn("NEEDS ATTENTION: NOT JOINED YET", sc.render(self.gather()))
            self.assertNotIn("STARTING", sc.render(self.gather()))
            rc = 1
            sc.fb.join(self.paths)                                         # stream asserts it was cleared first

    def test_unreadable_role_keeps_the_setup_screen(self):
        self.joined()
        for content in (b"not json", b"\xff"):
            with self.subTest(content=content):
                Path(self.paths.state).parent.mkdir(parents=True, exist_ok=True)
                Path(self.paths.state).write_bytes(content)
                self.assertIn("FINISH SETUP", sc.render(self.gather()))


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
        for role in (None, "hub", "worker", "leaf"):
            with self.subTest(role=role):
                text = sc.render_safe(self.info(role=role, setup_open=True, match_code="K7-4QXZ", **self.SECRETS))
                for secret in ("SETUP-7Q2K", "481516", "PAIRCODE", "token", "K7-4QXZ"):
                    self.assertNotIn(secret, text)

    def test_joined_worker_safe_screen_points_to_the_hub(self):
        info = self.info(role="worker", joined=True, hub="hub.example.test", link_up=True)
        text = sc.render_safe(info)
        self.assertIn("THE SCREEN COULD NOT START", text)
        self.assertIn("Hub: hub.example.test", text)
        self.assertIn("CONNECTED TO THE HUB", text)
        self.assertIn("Manage it from the hub's dashboard at hub.example.test: Devices.", text)
        self.assertEqual(self.fake.calls, [])

    def run_safe(self, args, wait, gather=None, stdin=None):
        import tempfile
        with tempfile.NamedTemporaryFile(delete=False) as out:
            path = Path(out.name)
        self.addCleanup(path.unlink)
        ticks = iter(range(0, 10_000, 5))
        execv = mock.Mock(side_effect=RuntimeError("exec"))
        with mock.patch.dict(os.environ, ONEMIND_SCREEN_TTY=str(path)), \
                mock.patch.object(sc.sys, "stdin", stdin or mock.Mock(isatty=lambda: False)):
            try:
                code = sc.safe_main(args, gather=gather or (lambda: self.info(setup_open=True, **self.SECRETS)),
                                    clock=lambda: next(ticks), wait=wait, execv=execv)
            except RuntimeError:
                code = "exec"
        return code, path.read_text(encoding="utf-8"), execv

    def test_main_draws_it_without_the_secrets_gather_found_and_returns_after_the_time(self):
        waits = []
        code, text, execv = self.run_safe(["--for", "12"], lambda r, w, x, t: waits.append(t) or ([], [], []))
        self.assertEqual(code, 0)
        self.assertEqual(len(waits), 2)            # ends at 0 + 12: draws at 5 and 10, stops at 15
        self.assertIn("THE SCREEN COULD NOT START", text)
        for secret in ("SETUP-7Q2K", "481516", "PAIRCODE"):
            self.assertNotIn(secret, text)
        execv.assert_not_called()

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
