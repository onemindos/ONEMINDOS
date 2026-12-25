# SPDX-License-Identifier: Apache-2.0
"""The setup wizard's root helper (#578): the web part runs unprivileged (DynamicUser, no capabilities) and
only asks; the root helper takes three fixed requests, checks every field again and applies the form.

Runs with plain python3 (no core venv): the hub path, which needs onemind_core, is covered in
test_firstboot.py. The unit-file checks here read the files only; the score checks need systemd-analyze.
"""
import contextlib, io, json, os, re, shutil, socket, stat, subprocess, sys, tempfile, threading, unittest
import urllib.error, urllib.request
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LIB = os.path.join(ROOT, "os", "rootfs", "layers", "onemind", "usr", "lib", "onemind")
UNITS = os.path.join(ROOT, "os", "rootfs", "layers", "onemind", "usr", "lib", "systemd", "system")
sys.path.insert(0, LIB)
import onemind_firstboot as fb  # noqa: E402
import onemind_setup as setup  # noqa: E402
import onemind_setup_helper as helper  # noqa: E402

CA_SHA = "ab" * 32
JOIN = f"onemind-join:v1?code=7KQ4-M2XP-9D3F&ca={CA_SHA}&role=worker&hub=https%3A%2F%2Fhome-box.local"
LAN = "192.0.2.10"            # TEST-NET-1 (RFC 5737)
CODE = "23456789AB"


def text(path):
    with open(path) as f:
        return f.read()


def req(**kw) -> bytes:
    return json.dumps(kw).encode()


class Root(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.p = fb.Paths(self.tmp.name)
        os.makedirs(os.path.join(self.tmp.name, "dev"))
        open(self.p.console, "w").close()
        self.started = []
        for pt in (mock.patch.object(fb, "systemctl", lambda *a: self.started.append(a) or 0),
                   mock.patch.object(fb, "lan_addr", lambda: LAN),
                   mock.patch.object(fb.socket, "gethostname", lambda: "Home_Box")):
            pt.start()
            self.addCleanup(pt.stop)
        out = contextlib.redirect_stdout(io.StringIO())
        out.__enter__()
        self.addCleanup(out.__exit__, None, None, None)

    def configured(self):
        os.makedirs(os.path.dirname(self.p.state), exist_ok=True)
        with open(self.p.state, "w") as f:
            json.dump({"role": "hub", "node_id": "n"}, f)

    def refused(self, raw, kind):
        r = helper.handle(self.p, raw)
        self.assertFalse(r["ok"], r)
        self.assertEqual(r["kind"], kind, r)
        self.assertIsInstance(r["error"], str)
        return r


class HelperInput(Root):
    """Every request is checked as if the web part were hostile: fixed ops, fixed fields, bounded values."""

    def test_status(self):
        self.assertEqual(helper.handle(self.p, req(op="status")), {"ok": True, "configured": False})
        self.configured()
        self.assertEqual(helper.handle(self.p, req(op="status")), {"ok": True, "configured": True})

    def test_not_json_or_not_an_object_or_too_big(self):
        for raw in (b"", b"role=hub", b"\xff\xfe", b"[1]", b'"status"', b"null"):
            self.refused(raw, "bad-request")
        self.refused(b" " * (helper.MAX_REQUEST + 1) + req(op="status"), "bad-request")

    def test_unknown_op_and_extra_fields(self):
        for raw in (req(op="chown"), req(op="STATUS"), req(op=None), req(), req(op="status", path="/etc"),
                    req(op="publish-code", code=CODE, mode=0o644), req(op="apply", config={"role": "hub"}, root="/")):
            self.refused(raw, "bad-request")

    def test_code_must_be_ten_symbols_of_the_alphabet(self):
        for bad in ("", "23456789A", "23456789ABC", "23456789ab", "0123456789", "OOOOOOOOOO", "IIIIIIIIII",
                    "2345-6789A", "../../etc/", 2345678912, None, ["23456789AB"]):
            self.refused(req(op="publish-code", code=bad), "bad-request")
        self.assertFalse(os.path.exists(os.path.join(self.p.run, helper.CODE_FILE)))

    def test_apply_config_shape(self):
        for cfg in ("role=hub", ["hub"], {}, {"name": "x"}, {"role": "hub", "owner": "me"},
                    {"role": 1}, {"role": "hub", "name": None}, {"role": "worker", "join_code": "x" * 4000},
                    # owner-only keys come from onemind.conf or the user-data, never the wizard's form (V-1612-1)
                    {"role": "hub", "secrets_serial": "yes"}, {"role": "hub", "owner_token_sha256": "ab" * 32}):
            self.refused(req(op="apply", config=cfg), "bad-request")
        self.assertFalse(os.path.exists(self.p.state))

    def test_apply_validates_again(self):
        # the web part checks the form too, but the helper never trusts it
        for cfg in ({"role": "admin"}, {"role": "worker"}, {"role": "worker", "join_code": "onemind-join:v1?code=x"},
                    {"role": "hub", "join_code": JOIN}, {"role": "hub", "name": 'a"b'},
                    {"role": "worker", "join_code": JOIN, "hub_addr": "not-an-ip"}):
            self.refused(req(op="apply", config=cfg), "invalid")
        self.assertFalse(os.path.exists(self.p.state))
        self.assertEqual(self.started, [])

    def test_nothing_after_the_owner_exists(self):
        self.configured()
        self.refused(req(op="publish-code", code=CODE), "configured")
        self.refused(req(op="apply", config={"role": "worker", "join_code": JOIN}), "configured")
        self.assertFalse(os.path.exists(self.p.join_code))


class HelperApplies(Root):
    def test_publish_code_for_the_screen(self):
        self.assertEqual(helper.handle(self.p, req(op="publish-code", code=CODE)), {"ok": True})
        f = os.path.join(self.p.run, helper.CODE_FILE)
        self.assertEqual(text(f), CODE + "\n")
        self.assertEqual(stat.S_IMODE(os.stat(f).st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.stat(self.p.run).st_mode), 0o711)
        self.assertNotIn(CODE, text(self.p.console))                  # never /dev/console (V-1612-2)
        self.assertIn("setup code is shown on this box's screen", text(self.p.console))

    def test_setup_code_on_the_screen_never_a_serial_port(self):
        # Second review V-1612-2: the code lets another device finish setup and see the owner token, so it follows
        # the token's rule (rv7 OS-03): the screen's terminals, a serial port only with onemind.secrets-serial.
        for t in ("tty0", "ttyS0"):
            open(os.path.join(self.p.dev, t), "w").close()
        os.makedirs(os.path.dirname(self.p.console_active))
        with open(self.p.console_active, "w") as f:
            f.write("tty0 ttyS0\n")
        helper.handle(self.p, req(op="publish-code", code=CODE))
        self.assertIn(f"ONEMIND SETUP CODE: {CODE}", text(os.path.join(self.p.dev, "tty0")))
        self.assertNotIn(CODE, text(os.path.join(self.p.dev, "ttyS0")) + text(self.p.console))
        os.makedirs(os.path.dirname(self.p.secrets_serial))
        with open(self.p.secrets_serial, "w") as f:
            f.write("yes\n")
        code2 = "3456789ABC"
        helper.handle(self.p, req(op="publish-code", code=code2))
        self.assertIn(f"ONEMIND SETUP CODE: {code2}", text(os.path.join(self.p.dev, "ttyS0")))
        self.assertNotIn(code2, text(self.p.console))

    def test_apply_a_worker(self):
        helper.handle(self.p, req(op="publish-code", code=CODE))
        r = helper.handle(self.p, req(op="apply", config={"role": "worker", "join_code": JOIN, "hub_addr": LAN}))
        self.assertEqual(r, {"ok": True, "role": "worker", "token": None})
        self.assertEqual(text(self.p.join_code), JOIN + "\n")
        st = json.loads(text(self.p.state))
        self.assertEqual((st["source"], st["hub_addr"]), ("wizard", LAN))
        self.assertFalse(os.path.exists(os.path.join(self.p.run, helper.CODE_FILE)))   # the code is spent
        self.assertTrue(self.started)


class PeerCheck(unittest.TestCase):
    """The socket is 0666 so the DynamicUser can reach it; the helper serves only the wizard unit's processes."""

    def test_cgroup_must_be_the_wizard_unit(self):
        self.assertEqual(helper.UNIT_CGROUP, "/system.slice/onemind-setup.service")
        self.assertTrue(helper.cgroup_ok("0::/system.slice/onemind-setup.service\n"))
        for text in ("", "0::/system.slice/onemind-gateway.service\n", "0::/user.slice/user-1000.slice/session-2.scope\n",
                     "0::/system.slice/onemind-setup.service/evil\n", "0::/system.slice/onemind-setup.services\n",
                     "1:name=systemd:/system.slice/onemind-setup.service\n"):
            self.assertFalse(helper.cgroup_ok(text), text)

    def test_root_and_strangers_are_refused(self):
        unit = lambda pid: "0::/system.slice/onemind-setup.service\n"
        other = lambda pid: "0::/system.slice/onemind-gateway.service\n"
        self.assertTrue(helper.peer_allowed(4242, 61500, read_cgroup=unit))
        self.assertFalse(helper.peer_allowed(4242, 0, read_cgroup=unit))        # the web part never runs as root
        self.assertFalse(helper.peer_allowed(4242, 61500, read_cgroup=other))
        self.assertFalse(helper.peer_allowed(0, 61500, read_cgroup=unit))       # no peer pid

        def gone(pid):
            raise FileNotFoundError(pid)
        self.assertFalse(helper.peer_allowed(4242, 61500, read_cgroup=gone))


@unittest.skipUnless(hasattr(socket, "AF_UNIX"), "needs Unix sockets")
class OverTheSocket(Root):
    """The web part's client and the helper's server talk the same one-line JSON over a Unix socket."""

    def serve(self, allowed=True):
        path = os.path.join(self.tmp.name, "h.sock")
        srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        srv.bind(path)
        srv.listen(4)
        self.addCleanup(srv.close)

        def loop():
            while True:
                try:
                    conn, _ = srv.accept()
                except OSError:
                    return
                with conn:
                    helper.serve(self.p, conn, check=lambda c: allowed)
        threading.Thread(target=loop, daemon=True).start()
        return setup.Helper(path)

    def test_round_trip(self):
        h = self.serve()
        self.assertFalse(h.configured())
        h.publish_code(CODE)
        self.assertEqual(text(os.path.join(self.p.run, helper.CODE_FILE)).strip(), CODE)
        with self.assertRaises(setup.HelperError) as e:
            h.apply({"role": "worker"})
        self.assertEqual(e.exception.kind, "invalid")
        self.assertEqual(h.apply({"role": "worker", "join_code": JOIN})["role"], "worker")
        self.assertTrue(h.configured())

    def test_a_refused_peer_changes_nothing(self):
        h = self.serve(allowed=False)
        with self.assertRaises(setup.HelperError) as e:
            h.publish_code(CODE)
        self.assertEqual(e.exception.kind, "forbidden")
        self.assertFalse(os.path.exists(os.path.join(self.p.run, helper.CODE_FILE)))

    def test_a_failed_apply_is_an_answer(self):
        h = self.serve()
        with mock.patch.object(fb, "finish", side_effect=PermissionError("no")):
            with self.assertRaises(setup.HelperError) as e:
                h.apply({"role": "worker", "join_code": JOIN})
        self.assertEqual(e.exception.kind, "failed")
        self.assertFalse(h.configured())

    def test_no_helper_is_an_error_not_a_crash(self):
        with self.assertRaises(setup.HelperError) as e:
            setup.Helper(os.path.join(self.tmp.name, "missing.sock")).configured()
        self.assertEqual(e.exception.kind, "unavailable")


@unittest.skipUnless(hasattr(socket, "AF_UNIX"), "needs Unix sockets")
class HelperAnswersLate(Root):
    """Setting up a box with no network (Mac test box, 2026-12-24): first boot waits for an address and for the clock,
    so the helper answers after the page's own limit. The page then said "could not apply", the owner token was lost,
    and the page kept :8080 from the gateway until a restart. Here the real page (setup.main) talks to the real helper
    over its socket; only fb.finish is a stand-in, which answers when the test says so."""
    TOKEN = "c0ffee00" * 8

    def setUp(self):
        super().setUp()
        self.go = threading.Event()              # the helper is late until this is set
        self.addCleanup(self.go.set)
        self.fail_before = self.fail_after = False

        def finish(p, cfg, source):
            self.go.wait(20)
            if self.fail_before:
                raise OSError("disk")
            self.configured()
            if self.fail_after:
                raise OSError("disk")
            fb.write(os.path.join(p.run, "owner-token"), self.TOKEN + "\n")

        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.base = f"http://127.0.0.1:{self.port}"
        path = os.path.join(self.tmp.name, "h.sock")
        for pt in (mock.patch.object(fb, "finish", finish), mock.patch.object(setup, "PAGE_WAIT_S", 0.1),
                   mock.patch.object(setup.Wizard, "helper", None), mock.patch.object(setup.Wizard, "job", None),
                   mock.patch.object(setup.Wizard, "done", threading.Event()),
                   mock.patch.object(setup.Wizard, "gate", setup.Gate()),
                   mock.patch.dict(os.environ, {"ONEMIND_SETUP_HELPER": path, "ONEMIND_SETUP_BIND": "127.0.0.1",
                                                "ONEMIND_SETUP_PORT": str(self.port)})):
            pt.start()
            self.addCleanup(pt.stop)
        srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        srv.bind(path)
        srv.listen(8)
        self.addCleanup(srv.close)

        def answer(conn):
            with conn:
                helper.serve(self.p, conn, check=lambda c: True)

        def accept():
            while True:
                try:
                    conn, _ = srv.accept()
                except OSError:
                    return
                threading.Thread(target=answer, args=(conn,), daemon=True).start()   # Accept=yes: one each
        threading.Thread(target=accept, daemon=True).start()
        self.left = []
        self.page = threading.Thread(target=lambda: self.left.append(setup.main()), daemon=True)
        self.page.start()
        self.addCleanup(self.page.join, 10)
        self.addCleanup(setup.Wizard.done.set)
        for _ in range(200):
            if self.ask(self.browser(), "/healthz")[0] in (200, 403):
                return
            threading.Event().wait(0.02)
        self.fail("the setup page did not start")

    def browser(self):
        return urllib.request.build_opener(urllib.request.HTTPCookieProcessor())

    def ask(self, browser, path="/", data=None):
        try:
            with browser.open(self.base + path, data=data, timeout=20) as r:
                return r.status, r.read().decode()
        except urllib.error.HTTPError as e:
            with e:
                return e.code, e.read().decode()
        except urllib.error.URLError:
            return 0, ""

    def answered(self):
        self.go.set()
        self.assertTrue(setup.Wizard.job.finished.wait(10))

    def assert_port_is_free(self):
        self.page.join(10)
        self.assertEqual(self.left, [0])
        with socket.socket() as s:                                     # as the gateway binds it
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(("127.0.0.1", self.port))

    def test_the_token_reaches_the_browser_that_sent_the_form_and_nobody_else(self):
        with mock.patch.object(setup, "is_local", return_value=False):          # a phone on the LAN
            me, other = self.browser(), self.browser()
            form = f"role=hub&name=Lab&code={setup.Wizard.gate.code}".encode()
            self.assertEqual(self.ask(me)[0], 200)
            self.assertEqual(self.ask(other)[0], 200)
            code, body = self.ask(me, "/setup", form)
            self.assertEqual(code, 202)
            self.assertIn("Still setting up", body)
            self.assertNotRegex(body.lower(), "fail|could not|error")
            self.assertEqual(self.ask(me)[0], 202)                              # what the page's refresh asks
            self.assertEqual(self.ask(me, "/setup", form)[0], 202)              # a reload does not start a second one
            self.assertEqual(self.ask(other, "/setup", form)[0], 409)           # nor does another page, code or not
            self.answered()
            for path, data in (("/", None), ("/setup", form)):
                code, body = self.ask(other, path, data)
                self.assertEqual(code, 403)
                self.assertNotIn(self.TOKEN, body)
            self.assertNotIn(self.TOKEN, self.ask(me, "/favicon.ico")[1])       # browsers ask for it by themselves
            code, body = self.ask(me)
            self.assertEqual(code, 200)
            self.assertIn(f"<code>{self.TOKEN}</code>", body)
        self.assert_port_is_free()

    def test_a_client_that_cannot_come_back_gets_the_token_in_its_own_answer(self):
        threading.Timer(0.5, self.go.set).start()                               # well past PAGE_WAIT_S
        code, body = self.ask(urllib.request.build_opener(), "/setup", b"role=hub&name=Lab")
        self.assertEqual(code, 200)
        self.assertIn(self.TOKEN, body)
        self.assert_port_is_free()

    def test_a_reload_while_waiting_does_not_lose_the_token(self):
        me = self.browser()
        self.ask(me)
        cookie = next(iter(next(h for h in me.handlers if hasattr(h, "cookiejar")).cookiejar))
        with mock.patch.object(setup, "PAGE_WAIT_S", 20), socket.create_connection(("127.0.0.1", self.port)) as s:
            s.sendall(f"POST /setup HTTP/1.0\r\nCookie: {cookie.name}={cookie.value}\r\nContent-Length: 8\r\n\r\n"
                      "role=hub".encode())
            while setup.Wizard.job is None:
                threading.Event().wait(0.01)
        self.answered()                                                         # the first request is closed by now
        code, body = self.ask(me)
        self.assertEqual(code, 200)
        self.assertIn(self.TOKEN, body)

    def test_the_port_is_given_back_when_nobody_comes_for_the_answer(self):
        me = self.browser()
        self.ask(me)
        with mock.patch.object(setup, "HANDOVER_S", 0.1):
            self.assertEqual(self.ask(me, "/setup", b"role=hub")[0], 202)
            self.assertFalse(setup.Wizard.done.wait(1.5))                       # never while the helper works
            self.assertEqual(self.left, [])
            self.answered()
            self.assert_port_is_free()

    def test_a_late_failure_says_so_and_can_be_tried_again(self):
        self.fail_before = True
        me = self.browser()
        self.ask(me)
        self.assertEqual(self.ask(me, "/setup", b"role=hub")[0], 202)
        self.answered()
        code, body = self.ask(me)
        self.assertEqual(code, 503)
        self.assertIn("not set up yet: try again", body)
        self.assertIn('action="/setup"', body)
        self.fail_before = False
        code, body = self.ask(me, "/setup", b"role=hub")
        if code == 202:
            self.answered()
            code, body = self.ask(me)
        self.assertEqual(code, 200)
        self.assertIn(self.TOKEN, body)

    def test_a_box_that_was_set_up_without_an_answer_still_frees_the_port(self):
        self.fail_after = True                                                  # state.json is there, the reply is not
        me = self.browser()
        self.ask(me)
        self.assertEqual(self.ask(me, "/setup", b"role=hub")[0], 202)
        self.answered()
        code, body = self.ask(me)
        self.assertEqual(code, 503)
        self.assertIn("This box is set up", body)
        self.assert_port_is_free()


    # Runs a page's own scripts: the port answers as the setup page, then nobody has it, then the gateway is not ready,
    # then it answers. Prints where the page went by itself, and where its button then goes.
    BROWSER_JS = """
const [body, search] = JSON.parse(require("fs").readFileSync(0, "utf8"));
const went = [], timers = [], button = {disabled: true, onclick: null};
const answers = [() => ({ok: true, text: () => "setup"}), () => { throw new Error("refused"); },
                 () => ({ok: false, text: () => "starting"}), () => ({ok: true, text: () => '{"status":"ok"}'})];
const page = {
  location: {search, replace: (to) => went.push(to)}, navigator: {}, setTimeout: (f, ms) => timers.push([f, ms]),
  document: {getElementById: () => button, querySelector: () => ({textContent: "x"})},
  fetch: async (path) => { if (path !== "/healthz") throw new Error(path); return answers[0](); },
};
(async () => {
  for (const [, code] of body.matchAll(/<script>([^]*?)<\\/script>/g)) new Function(...Object.keys(page), code)(...Object.values(page));
  for (let asked = 0; asked < 6; asked++) {
    const due = timers.filter(([, ms]) => ms <= 3000);
    timers.length = 0;
    for (const [f] of due) f();
    await new Promise((done) => setImmediate(done));
    if (answers.length > 1) answers.shift();
  }
  const alone = [...went];
  if (button.onclick && !button.disabled) button.onclick();
  console.log(JSON.stringify([alone, went.slice(alone.length)]));
})();
"""

    def in_a_browser(self, body, address):
        """([where the page goes by itself], [where its button goes]) once the gateway answers. The scripts run in
        Node where there is one; the callers also read the page's text, which needs none."""
        search = address[address.index("?"):] if "?" in address else ""
        r = subprocess.run(["node", "-e", self.BROWSER_JS], input=json.dumps([body, search]), capture_output=True,
                           text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return tuple(json.loads(r.stdout))

    def assert_moves_on(self, body, address, to):
        self.assertIn('fetch("/healthz"', body)
        self.assertIn(f'ready(function(){{location.replace("{to}");}})', body)
        if shutil.which("node"):
            self.assertEqual(self.in_a_browser(body, address), ([to], []))

    def assert_token_page_stays(self, body, address, to):
        self.assertIn(f"<code>{self.TOKEN}</code>", body)
        self.assertNotIn("ready(function(){location", body)                     # only the button leaves
        self.assertNotIn("http-equiv", body)
        self.assertIn('b.onclick=function(){location.replace("/"+location.search)', body)
        self.assertEqual("/" + address[address.index("?"):] if "?" in address else "/", to)
        if shutil.which("node"):
            self.assertEqual(self.in_a_browser(body, address), ([], [to]))

    def next_address(self, body):
        """The address this page itself sends the browser to: its form, or its refresh."""
        found = re.findall(r'<form method="post" action="([^"]*)"|http-equiv="refresh" content="3;url=([^"]*)"', body)
        self.assertEqual(len(found), 1, body)
        return "".join(found[0])

    def test_the_box_screen_keeps_its_marker_when_the_helper_is_late(self):
        me = self.browser()
        address = self.next_address(self.ask(me, "/?kiosk=1")[1])               # what the launcher opens
        code, body = self.ask(me, address, b"role=hub")
        self.assertEqual(code, 202)
        address = self.next_address(body)
        self.assertEqual(self.ask(me, address)[0], 202)
        self.answered()
        code, body = self.ask(me, address)
        self.assertEqual(code, 200)
        self.assert_token_page_stays(body, address, "/?kiosk=1")

    def test_the_box_screen_keeps_its_marker_when_the_helper_is_on_time_and_after_a_failure(self):
        self.go.set()
        self.fail_before = True
        me = self.browser()
        with mock.patch.object(setup, "PAGE_WAIT_S", 20):
            address = self.next_address(self.ask(me, "/?kiosk=1")[1])
            code, body = self.ask(me, address, b"role=hub")
            self.assertEqual(code, 503)
            self.fail_before = False
            address = self.next_address(body)                                   # the form again
            code, body = self.ask(me, address, b"role=hub")
        self.assertEqual(code, 200)
        self.assert_token_page_stays(body, address, "/?kiosk=1")

    def test_the_box_screen_moves_on_when_another_device_did_the_setup(self):
        screen, phone = self.browser(), self.browser()
        _, form = self.ask(screen, "/?kiosk=1")
        self.assert_moves_on(form, "/?kiosk=1", "/?kiosk=1")
        with mock.patch.object(setup, "is_local", return_value=False):          # a phone on the LAN
            _, body = self.ask(phone)
            self.assertNotIn("<script", body)                                   # the LAN's form stays as it was
            self.assertEqual(self.ask(phone, "/setup", f"role=hub&code={setup.Wizard.gate.code}".encode())[0], 202)
        address = self.next_address(form)
        code, body = self.ask(screen, address, b"role=hub")                     # the person at the screen was second
        self.assertEqual(code, 409)
        self.assertIn("being set up from another page", body)
        self.assert_moves_on(body, address, "/?kiosk=1")
        self.answered()
        code, body = self.ask(screen, address, b"role=hub")
        self.assertEqual(code, 409)
        self.assertIn("already set up", body)
        self.assertNotIn(self.TOKEN, body)
        self.assert_moves_on(body, address, "/?kiosk=1")
        with mock.patch.object(setup, "is_local", return_value=False):
            _, body = self.ask(phone)
            self.assertIn(self.TOKEN, body)
            self.assertNotIn("location.replace", body)

    def test_only_the_fixed_marker_is_carried_and_only_for_the_box_itself(self):
        me, evil = self.browser(), "kiosk=1&x=%22%3E%3Cscript%3Ealert(1)%3C/script%3E"
        for address, form, home in (("/", "/setup", "/"), ("/?kiosk=2", "/setup", "/"), ("/?kiosk=1&kiosk=2", "/setup", "/"),
                                    ("/?" + evil, "/setup?kiosk=1", "/?kiosk=1")):
            _, body = self.ask(me, address)
            self.assertEqual(self.next_address(body), form, address)
            self.assertIn(f'location.replace("{home}")', body)
            self.assertNotIn("alert(1)", body)
        self.assertEqual(self.ask(me, "/setup?" + evil, b"role=hub")[0], 404)
        with mock.patch.object(setup, "is_local", return_value=False):
            _, body = self.ask(me, "/?kiosk=1")
            self.assertEqual(self.next_address(body), "/setup")
            self.assertNotIn("kiosk=1", body)
            self.assertEqual(self.ask(me, "/setup?kiosk=1", b"role=hub")[0], 404)
        self.assertIsNone(setup.Wizard.job)


class StatusIsBounded(Root):
    """Fix round 1 of PR 921: each helper connection starts a root process, and systemd fails a socket that is
    activated too often. A flood of LAN requests must cost the helper a bounded number of connections."""

    def counting(self, now, fail=False):
        self.ops = []

        def call(r):
            self.ops.append(r["op"])
            if fail:
                raise setup.HelperError("unavailable", "down")
            return json.loads(json.dumps(helper.handle(self.p, json.dumps(r).encode())))
        return setup.Helper(call=call, clock=lambda: now[0])

    def wizard(self, h):
        for pt in (mock.patch.object(setup.Wizard, "helper", h), mock.patch.object(setup.Wizard, "done", threading.Event()),
                   mock.patch.object(setup.Wizard, "gate", setup.Gate()), mock.patch.object(setup, "is_local", return_value=False)):
            pt.start()
            self.addCleanup(pt.stop)
        class FloodServer(setup.ThreadingHTTPServer):
            # Queue the whole eight-client burst even if accept has not run yet.
            request_queue_size = 8

        srv = FloodServer(("127.0.0.1", 0), setup.Wizard)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return f"http://127.0.0.1:{srv.server_address[1]}"

    def get(self, url):
        try:
            with urllib.request.urlopen(url) as response:
                return response.status
        except urllib.error.HTTPError as e:
            with e:
                return e.code

    def test_a_lan_flood_asks_the_helper_once_per_ttl(self):
        now = [100.0]
        base = self.wizard(self.counting(now))
        codes = []

        def flood():
            for _ in range(25):
                codes.append(self.get(base + "/"))
        threads = [threading.Thread(target=flood) for _ in range(8)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(len(codes), 200)
        self.assertLessEqual(self.ops.count("status"), 2)     # one question; a second only if two raced the first
        self.assertEqual(codes.count(200), 200 - codes.count(403))
        self.assertGreater(codes.count(200), 190)             # at most the requests racing the first answer fail closed
        now[0] += setup.STATUS_TTL_S
        for _ in range(50):
            self.assertEqual(self.get(base + "/"), 200)
        self.assertLessEqual(self.ops.count("status"), 3)

    def test_lan_posts_with_wrong_codes_never_reach_the_helper(self):
        now = [0.0]
        h = self.counting(now)
        base = self.wizard(h)
        setup.Wizard.gate.new(h.publish_code)
        for _ in range(200):
            try:
                urllib.request.urlopen(base + "/setup", data=b"role=hub&code=AAAAAAAAAA")
            except urllib.error.HTTPError as e:
                self.assertIn(e.code, (403, 429))
        self.assertEqual([op for op in self.ops if op != "publish-code"], ["status"])
        self.assertFalse(os.path.exists(self.p.state))

    def test_no_answer_fails_closed_and_is_asked_again_after_the_ttl(self):
        now = [0.0]
        h = self.counting(now, fail=True)
        for _ in range(100):
            with self.assertRaises(setup.HelperError):
                h.configured()
        self.assertEqual(self.ops, ["status"])
        now[0] += setup.STATUS_TTL_S
        with self.assertRaises(setup.HelperError):
            h.configured()
        self.assertEqual(self.ops, ["status", "status"])

    def test_an_owner_is_sticky_and_seen_within_the_ttl(self):
        now = [0.0]
        h = self.counting(now)
        self.assertFalse(h.configured())
        self.configured()                                     # set up some other way while the wizard runs
        self.assertFalse(h.configured())                      # the cached answer, for at most STATUS_TTL_S
        now[0] += setup.STATUS_TTL_S
        self.assertTrue(h.configured())
        os.remove(self.p.state)
        now[0] += 10 * setup.STATUS_TTL_S
        self.assertTrue(h.configured())                       # an owner never goes away for the wizard
        self.assertEqual(self.ops, ["status", "status"])

    def test_apply_and_a_configured_refusal_mark_the_owner(self):
        now = [0.0]
        h = self.counting(now)
        self.assertFalse(h.configured())
        h.apply({"role": "worker", "join_code": JOIN})
        self.assertTrue(h.configured())
        h2 = self.counting(now)
        with self.assertRaises(setup.HelperError) as e:
            h2.publish_code(CODE)
        self.assertEqual(e.exception.kind, "configured")
        self.assertTrue(h2.configured())
        self.assertEqual(self.ops, ["publish-code"])


def unit(name):
    """A unit file as {section: [(key, value), ...]} (repeated keys kept, comments dropped)."""
    out, sec = {}, None
    with open(os.path.join(UNITS, name)) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith(("#", ";")):
                continue
            if line.startswith("["):
                sec = line.strip("[]")
                out.setdefault(sec, [])
                continue
            k, v = line.split("=", 1)
            out[sec].append((k, v))
    return out


def values(u, sec, key):
    return [v for k, v in u.get(sec, []) if k == key]


class WebUnitIsUnprivileged(unittest.TestCase):
    """Acceptance (#578): the web part has no root and none of the chown/permission capabilities."""
    WEB = "onemind-setup.service"

    def test_web_runs_as_a_dynamic_user_without_capabilities(self):
        u = unit(self.WEB)
        self.assertEqual(values(u, "Service", "DynamicUser"), ["yes"])
        self.assertNotIn("root", values(u, "Service", "User"))
        self.assertEqual(values(u, "Service", "CapabilityBoundingSet"), [""])   # empty: no capability at all
        self.assertEqual(values(u, "Service", "AmbientCapabilities"), [""])
        self.assertEqual(values(u, "Service", "PrivateDevices"), ["yes"])
        self.assertEqual(values(u, "Service", "NoNewPrivileges"), ["yes"])
        self.assertEqual(values(u, "Service", "ReadWritePaths"), [])            # it writes nothing on the box
        for k, v in u["Service"]:
            for cap in ("CAP_CHOWN", "CAP_DAC_OVERRIDE", "CAP_FOWNER", "CAP_SYS_ADMIN"):
                self.assertNotIn(cap, v, f"{k}={v}")

    def test_only_the_firewall_lines_run_privileged(self):
        u = unit(self.WEB)
        # an Exec line's prefix is the characters before the path; "+" there means full privileges
        privileged = [v for k, v in u["Service"] if k.startswith("Exec") and "+" in v.split("/", 1)[0]]
        self.assertTrue(privileged)
        for v in privileged:
            self.assertRegex(v, r"^-\+(/usr/sbin/nft |/bin/sh -c 'test -e /etc/onemind/wizard-local-only \|\| exec "
                                r"/usr/sbin/nft |/bin/rm -f /run/onemind/setup-code$)")
        self.assertEqual(values(u, "Service", "ExecStart"), ["/usr/lib/onemind/onemind-setup"])

    def test_web_needs_the_helper_socket(self):
        u = unit(self.WEB)
        self.assertIn("onemind-setup-helper.socket", " ".join(values(u, "Unit", "Requires")))
        self.assertIn("onemind-setup-helper.socket", " ".join(values(u, "Unit", "After")))


class HelperUnits(unittest.TestCase):
    def test_socket(self):
        u = unit("onemind-setup-helper.socket")
        self.assertEqual(values(u, "Socket", "ListenStream"), [setup.HELPER_SOCK])
        self.assertEqual(values(u, "Socket", "Accept"), ["yes"])
        self.assertEqual(values(u, "Socket", "SocketMode"), ["0666"])        # peer check in the helper (cgroup)
        self.assertIn("onemind-setup.service", values(u, "Unit", "PartOf"))  # gone when the wizard stops
        self.assertNotIn("Install", u)                                       # never enabled on its own

    def test_socket_flood_limits_are_set_on_purpose(self):
        # systemd.socket(5): the trigger limit puts the socket in a failure state until a restart (no owner can
        # set the box up); the poll limit only pauses. Poll limit far under the trigger limit: never fatal.
        u = unit("onemind-setup-helper.socket")
        def dur(v):                                   # the unit uses plain seconds ("2s")
            self.assertRegex(v, r"^[0-9]+s$")
            return float(v[:-1])
        poll_i, poll_b = dur(values(u, "Socket", "PollLimitIntervalSec")[0]), int(values(u, "Socket", "PollLimitBurst")[0])
        trig_i, trig_b = dur(values(u, "Socket", "TriggerLimitIntervalSec")[0]), int(values(u, "Socket", "TriggerLimitBurst")[0])
        self.assertTrue(poll_i > 0 and poll_b > 0 and trig_i > 0 and trig_b > 0)
        # the most activations polling allows within one trigger window, with windows misaligned
        worst = poll_b * (int(trig_i // poll_i) + 1)
        self.assertLess(worst, trig_b)
        # the web part's own pace fits in the poll limit many times over
        self.assertLessEqual(poll_i / setup.STATUS_TTL_S * 4, poll_b)

    def test_helper_keeps_the_root_part_small_and_sandboxed(self):
        u = unit("onemind-setup-helper@.service")
        s = dict(u["Service"])
        self.assertEqual(s["ExecStart"], "/usr/lib/onemind/onemind-setup-helper")
        self.assertEqual(s["StandardInput"], "socket")
        self.assertEqual(s["StandardOutput"], "journal")   # log lines never land on the socket
        self.assertEqual(s["CapabilityBoundingSet"], "CAP_CHOWN CAP_DAC_OVERRIDE CAP_FOWNER")
        for d, v in (("NoNewPrivileges", "yes"), ("ProtectSystem", "strict"), ("ProtectHome", "yes"),
                     ("MemoryDenyWriteExecute", "yes"), ("RestrictNamespaces", "yes"), ("ProtectProc", "default"),
                     ("UMask", "0077")):
            self.assertEqual(s.get(d), v, d)
        self.assertIn("@system-service", values(u, "Service", "SystemCallFilter"))

    def test_the_page_waits_longer_than_the_helper_may_run(self):
        # The helper's answer or its end must come first: an answer nobody waits for loses the owner token.
        limit = dict(unit("onemind-setup-helper@.service")["Service"])["RuntimeMaxSec"]
        self.assertGreater(setup.APPLY_WAIT_S, int(limit))

    def test_wrappers_are_executable(self):
        for name in ("onemind-setup", "onemind-setup-helper"):
            path = os.path.join(LIB, name)
            self.assertTrue(os.stat(path).st_mode & stat.S_IXUSR, name)
        with open(os.path.join(LIB, "onemind-setup-helper")) as f:
            self.assertIn("/usr/lib/onemind/onemind_setup_helper.py", f.read())


@unittest.skipUnless(shutil.which("systemd-analyze"), "needs systemd-analyze")
class Scores(unittest.TestCase):
    def score_ok(self, name, threshold):
        with tempfile.TemporaryDirectory() as d:
            # a template cannot be scored by itself: score an instance of it
            path = os.path.join(d, name.replace("@.", "@1."))
            shutil.copy(os.path.join(UNITS, name), path)
            r = subprocess.run(["systemd-analyze", "security", "--offline=true", f"--threshold={threshold}",
                                "--no-pager", path], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    # --threshold is on the 0..100 exposure scale (19 = under 2.0 of 10). Measured with systemd 255: web 1.2
    # (it was 8.4 as root), helper 2.5.
    def test_web_scores_under_2(self):
        self.score_ok("onemind-setup.service", 19)

    def test_helper_scores_under_3(self):
        self.score_ok("onemind-setup-helper@.service", 29)


if __name__ == "__main__":
    unittest.main()
