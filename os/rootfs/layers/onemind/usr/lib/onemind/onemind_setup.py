# SPDX-License-Identifier: Apache-2.0
"""OneMind local setup wizard (docs/leap/core/IMAGES.md §3): the box's first page when no seed
and no /boot/efi/onemind.conf configured it. Served on :8080 (http://onemind.local:8080/) by
onemind-setup.service until the owner picks a role; then it shows the owner token once, exits,
and the gateway takes over the port.

Privileges (#578): this web part runs as an unprivileged dynamic user with no capabilities. It shows the
form, checks the setup code and the form, and asks the root helper (onemind_setup_helper.py, over
/run/onemind-setup-helper.sock) to publish the code for the box screen and to apply the form. The helper
checks every field again and refuses everything once the box has an owner.

Lockdown (P0, image-security review 07): the page on the box itself (loopback, which is what the
box screen asks) is open. A phone or computer on the LAN must type the one-time setup code that the
box screen shows (never a serial console, whose log may be stored), so nobody else on the network can claim the box first. Once an owner
exists (state.json) every LAN request is refused and the process exits. Plain HTTP on the LAN is
still v0; the owner passkey flow of brief 30 D-B9.1 replaces the token page in BM2.

The box's own monitor (kiosk, on by default since 2026-11-28) opens this page on loopback, so the person at
the box sets it up there. For a phone or computer instead, the loopback page shows the LAN address, its QR code
and the setup code, the same facts the text screen shows: only the box itself is ever served the code. The
form also asks whether that monitor keeps showing the OneMind desktop after setup (`kiosk`, a hub only).

A box with no network takes minutes to apply the form: first boot waits for a LAN address and for the clock before
it makes the box's certificate, then goes on without them. No browser waits that long, so the form is applied in a
thread of its own (Job) and the page that sent it follows along:
  1. The form page gives the browser a random ticket (a cookie). The form is sent with it.
  2. If the helper has not answered after PAGE_WAIT_S, the browser gets a "still setting up" page that asks again
     every few seconds. The answer, with the owner token, goes to that ticket only, whenever it comes.
  3. A client without a ticket (curl, cookies off) could not come back for it, so its request waits for the answer.
  4. The port goes back to the gateway as soon as the answer was shown, or HANDOVER_S after the box got its owner
     when nobody came for it. A setup that failed shows the form again.
"""
from __future__ import annotations

import hmac
import html
import ipaddress
import json
import os
import re
import secrets
import select
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import onemind_firstboot as fb  # noqa: E402
import onemind_screen as screen  # noqa: E402  (the QR matrix the text screen draws, from qrencode)
from onemind_setup_helper import ALPHABET, CODE_LEN  # noqa: E402,F401  (one definition of the code)

MAX_BODY = 8192
HELPER_SOCK = "/run/onemind-setup-helper.sock"   # onemind-setup-helper.socket
MAX_REPLY = 65536
# Every helper connection starts a root process (Accept=yes), so page requests never ask it directly: the
# owner question goes to the helper at most once per STATUS_TTL_S, however many requests the LAN sends.
STATUS_TTL_S = 5.0
MAX_WRONG = 5                 # wrong codes from the LAN (all clients together) before a back-off
LOCK_MIN_S, LOCK_MAX_S = 60.0, 900.0   # back-off: 1 min, doubling to 15 min
PAGE_WAIT_S = 10.0            # a browser's request waits this long for the helper, then shows "still setting up"
# How long this process waits for the helper to apply the form: past the RuntimeMaxSec= of its unit (300 s), so the
# helper's answer or its end decides, never a limit here. An answer nobody waits for would lose the owner token.
APPLY_WAIT_S = 330.0
HANDOVER_S = 120.0            # how long an answer nobody has fetched may keep the port from the gateway
COOKIE = "onemind_setup"
TICKET_RE = re.compile(r"[A-Za-z0-9_-]{43}")    # secrets.token_urlsafe(32)
STYLE = ("body{font-family:system-ui,sans-serif;max-width:40rem;margin:2rem auto;padding:0 1rem;line-height:1.5}"
         "label{display:block;margin:.6rem 0}input[type=text]{width:100%;padding:.4rem}"
         "code{word-break:break-all;background:#eee;padding:.2rem .4rem}button{padding:.5rem 1rem}"
         ".phone{border:1px solid #ccc;border-radius:.5rem;padding:.5rem 1rem;margin:1rem 0}"
         ".phone svg{width:9rem;height:9rem;float:right;margin-left:1rem}.phone strong{letter-spacing:.1em}")

FORM = """<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>OneMind setup</title><style>{style}</style></head><body>
<h1>Set up this OneMind box</h1>{error}{phone}
<form method="post" action="/setup{marker}">
{code_field}
<fieldset><legend>Role</legend>
<label><input type="radio" name="role" value="hub" checked> Hub: the box that runs the dashboard and the bus</label>
<label><input type="radio" name="role" value="worker"> Worker: joins a hub and runs workloads</label>
<label><input type="radio" name="role" value="leaf"> Leaf: an edge device that forwards to a hub</label>
</fieldset>
<label>Name <input type="text" name="name" value="OneMind" maxlength="64"></label>
<p>Worker and leaf only. On the hub, run <code>onemind fabric ticket</code> (or Add a device on the
dashboard) and copy the join code. The owner then approves this box on the hub.</p>
<label>Join code <input type="text" name="join_code" autocomplete="off" placeholder="onemind-join:v1?code=..."></label>
<label>Hub IP address (optional: only if this box cannot find the hub by name) <input type="text" name="hub_addr" placeholder="192.0.2.10"></label>
{kiosk_field}
<button type="submit">Set up</button></form>{move_on}</body></html>"""

DONE = """<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>OneMind setup</title><style>{style}</style></head><body>
<h1>Done: this box is a {role}</h1>{token}
<p>The OneMind services are starting. {next}</p>{cont}</body></html>"""


WORKING = """<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<meta http-equiv="refresh" content="3;url=/{marker}"><title>OneMind setup</title><style>{style}</style></head><body>
<h1>Still setting up this box</h1>
<p>Keep this page open. It checks again every few seconds and shows the result here; for a hub that is also where
your <strong>owner token</strong> appears, once.</p>
<p>Without a network or the internet this takes a few minutes: the box first waits for a network address and for the
right time, then goes on without them.</p></body></html>"""

NO_ANSWER = ("<p>This box is set up, but this page did not get the answer, so it has no owner token to show. If the "
             "dashboard does not open at this address in a few minutes, restart the box.</p>")


CODE_FIELD = ('<label>Setup code shown on the box screen <input type="text" name="code" autocapitalize="characters" '
              'autocomplete="off" maxlength="16" required></label>')


KIOSK_FIELD = """<fieldset><legend>This box's own monitor (hub only)</legend>
<label><input type="radio" name="kiosk" value="on" checked> Show the OneMind desktop full screen</label>
<label><input type="radio" name="kiosk" value="off"> Show a text screen with the address only</label>
</fieldset>"""

# The launcher opens this page with this marker (onemind_kiosk.py KIOSK_URL), and the dashboard knows the box's own
# screen only by it (forced idle lock, box code). Every address a page gives that screen carries it, as this fixed
# text and never as the query that came in: anyone on the LAN can send any query.
KIOSK_MARKER = "?kiosk=1"

# Calls go() once the gateway answers on this port in place of this page (which answers "setup"). Loopback only.
GATEWAY_READY = """function ready(go){function poll(){fetch("/healthz",{cache:"no-store"})
.then(function(r){return r.ok?r.text():"";}).then(function(t){if(t&&t.trim()!=="setup"){go();}else{setTimeout(poll,3000);}})
.catch(function(){setTimeout(poll,3000);});}setTimeout(poll,3000);}"""

# On the box's own monitor only: once the gateway answers on this port, the button opens the desktop's sign-in.
# It never leaves by itself, so the owner token above stays on screen until the person has copied it.
CONTINUE = """<p><button type="button" id="go" disabled>Starting OneMind...</button></p>
<script>(function(){""" + GATEWAY_READY + """var b=document.getElementById("go");ready(function(){b.disabled=false;
b.textContent="Continue to the OneMind desktop";b.onclick=function(){location.replace("/"+location.search);};});})();</script>"""

# On the box's own monitor only, for the pages that hold no token: another device may have done the setup, and nobody
# may be at the monitor to press a button, so these open the dashboard by themselves.
MOVE_ON = """<script>(function(){""" + GATEWAY_READY + """ready(function(){location.replace("/%s");});})();</script>"""


# The owner token on the done page is hidden again once it was copied, or after two minutes, so a monitor left
# on this page (the box's own screen) does not keep showing it. The page stays; nothing navigates away.
MASK = """<p><button type="button" id="copy">Copy the token</button></p>
<script>(function(){var c=document.querySelector("code"),b=document.getElementById("copy");if(!c)return;
function hide(){c.textContent="(hidden: it was shown once)";b.disabled=true;}
b.onclick=function(){var t=c.textContent;(navigator.clipboard?navigator.clipboard.writeText(t):Promise.reject())
.then(hide,function(){var r=document.createRange();r.selectNodeContents(c);var s=getSelection();s.removeAllRanges();s.addRange(r);
document.execCommand("copy");hide();});};setTimeout(hide,120000);})();</script>"""


def kiosk_field() -> str:
    """The monitor question, only on an image that can show the desktop (it ships the compositor)."""
    return KIOSK_FIELD if os.path.exists(fb.KIOSK_COMPOSITOR) else ""


def lan_address() -> str | None:
    """The box's LAN address, without netlink (the wizard's sandbox allows only AF_INET, AF_INET6 and AF_UNIX):
    the source address the kernel picks for a route out. A UDP connect sends nothing. None with no route."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))           # TEST-NET-1: never answered, only routed
            addr = s.getsockname()[0]
    except OSError:
        return None
    return None if addr.startswith(("127.", "0.")) else addr


def qr_svg(text: str) -> str:
    """The QR code of `text` as an inline SVG (dark modules on white, two-module quiet zone). Empty when there is
    no code (Debian's qrencode missing): the page still gives the address as text."""
    m = screen.qr_matrix(text)
    if m is None:
        return ""
    n = len(m) + 4
    cells = "".join(f'<rect x="{c + 2}" y="{r + 2}" width="1" height="1"/>'
                    for r, row in enumerate(m) for c, v in enumerate(row) if v)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {n} {n}" role="img" aria-label="QR code of the '
            f'setup address" shape-rendering="crispEdges"><rect width="{n}" height="{n}" fill="#fff"/>'
            f'<g fill="#000">{cells}</g></svg>')


def phone_panel(code: str, addr: str | None, host: str) -> str:
    """What the box's own monitor shows so a phone can do the setup instead: the address, its QR code and the
    one-time code. Served to loopback only (the caller checks), like the text screen that shows the same."""
    url = f"http://{addr}:{fb_port()}/" if addr else f"http://{host}.local:{fb_port()}/"
    qr = qr_svg(url)
    code_line = (f"<p>Setup code (the page asks for it): <strong>{html.escape(code)}</strong></p>" if code else "")
    return (f'<div class="phone">{qr}<p>Setting up from a phone or computer instead? On the same network, open '
            f'<code>{html.escape(url)}</code> or scan the code.</p>{code_line}</div>')


def fb_port() -> int:
    return int(os.environ.get("ONEMIND_SETUP_PORT", "8080"))


def is_local(addr: str) -> bool:
    """True for a request that came from the box itself (the screen, or ssh -L on a cloud image)."""
    try:
        ip = ipaddress.ip_address(addr.split("%")[0])
    except ValueError:
        return False
    if getattr(ip, "ipv4_mapped", None):
        ip = ip.ipv4_mapped
    return ip.is_loopback


class HelperError(RuntimeError):
    """The root helper refused (kind: bad-request, invalid, configured, forbidden) or is not there (unavailable)."""

    def __init__(self, kind: str, msg: str):
        super().__init__(msg)
        self.kind = kind


class Helper:
    """Client of the root helper: one JSON line out, one back, one connection per request.
    `call` replaces the socket transport (the tests run the helper's handle() in-process).

    configured() keeps the helper's answer: "set up" never changes back (a box gets an owner once), and
    "not set up yet" (or no answer) is asked again at most once per STATUS_TTL_S. A flood of LAN requests
    therefore costs the helper a bounded number of connections and never trips the socket's limits."""

    def __init__(self, path: str = HELPER_SOCK, call=None, clock=time.monotonic):
        self.path = path
        self._call = call or self._socket_call
        self.clock = clock
        self._lock = threading.Lock()
        self._owner = False                      # sticky: the box has an owner
        self._asking = False                     # one status question at a time
        self._next = 0.0                         # no new status question before this time
        self._err: HelperError | None = HelperError("unavailable", "the setup helper has not answered yet")

    def _socket_call(self, req: dict) -> dict:
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
                s.settimeout(APPLY_WAIT_S if req["op"] == "apply" else 120)
                s.connect(self.path)
                s.sendall(json.dumps(req).encode() + b"\n")
                s.shutdown(socket.SHUT_WR)
                buf = b""
                while len(buf) <= MAX_REPLY:
                    chunk = s.recv(4096)
                    if not chunk:
                        break
                    buf += chunk
            return json.loads(buf.decode("utf-8"))
        except (OSError, ValueError) as exc:
            raise HelperError("unavailable", f"the setup helper did not answer ({exc.__class__.__name__})") from None

    def call(self, op: str, **fields) -> dict:
        resp = self._call({"op": op, **fields})
        if not isinstance(resp, dict) or resp.get("ok") is not True:
            resp = resp if isinstance(resp, dict) else {}
            kind = str(resp.get("kind", "unavailable"))
            if kind == "configured":
                self._set_owner()
            raise HelperError(kind, str(resp.get("error", "the setup helper failed")))
        return resp

    def _set_owner(self) -> None:
        with self._lock:
            self._owner = True

    def configured(self) -> bool:
        """Whether the box has an owner. Raises HelperError while the helper's last answer is missing, so the
        caller fails closed. At most one question per STATUS_TTL_S; meanwhile the last answer stands."""
        with self._lock:
            if self._owner:
                return True
            if self._asking or self.clock() < self._next:
                if self._err is not None:
                    raise self._err
                return False
            self._asking = True
            self._next = self.clock() + STATUS_TTL_S
        owner, err = False, None
        try:
            owner = self.call("status").get("configured") is True
        except HelperError as exc:
            err = exc
        with self._lock:
            self._asking = False
            self._owner = self._owner or owner
            self._err = None if self._owner else err
            if self._owner:
                return True
        if err is not None:
            raise err
        return False

    def owner_known(self) -> bool:
        """Whether some answer already said that the box has an owner. Never asks the helper."""
        with self._lock:
            return self._owner

    def recheck(self) -> None:
        """Ask once more now, whatever STATUS_TTL_S says: an apply ended badly, and the box may have an owner."""
        try:
            if self.call("status").get("configured") is True:
                self._set_owner()
        except HelperError:
            pass

    def publish_code(self, code: str) -> None:
        self.call("publish-code", code=code)

    def apply(self, cfg: dict) -> dict:
        res = self.call("apply", config=cfg)
        self._set_owner()                        # the box has its owner now: no more status questions
        return res


class Job:
    """One form on its way through the helper, in its own thread, so the request that sent it may end first.
    `ticket` names the browser that sent it: only that browser gets the reply, which on a hub holds the owner token."""

    def __init__(self, helper: Helper, cfg: dict, ticket: str | None):
        self.role = cfg["role"]
        self.ticket = ticket
        self.finished = threading.Event()
        self.error: HelperError | None = None    # set before `finished`, None while it runs
        self.reply: dict | None = None           # the helper's answer, until one browser got it
        self.lock = threading.Lock()             # held while the reply is handed out: it is shown once
        threading.Thread(target=self._run, args=(helper, cfg), daemon=True).start()

    def _run(self, helper: Helper, cfg: dict) -> None:
        error: HelperError | None = HelperError("failed", "the setup did not finish")
        try:
            self.reply = helper.apply(cfg)
            error = None
        except HelperError as exc:
            error = exc
            helper.recheck()
        finally:
            self.error = error
            self.finished.set()


class Gate:
    """The one-time setup code, with a global back-off.

    new() makes a fresh CODE_LEN-character code (no look-alike letters, 32 symbols = 50 bits) and
    publishes it for the screen (through the root helper: this process cannot write /run/onemind). The code is NOT changed by wrong tries: changing it gives a guesser
    a fresh target and locks the real owner out. Instead, after MAX_WRONG wrong tries from the LAN
    (counted across all clients) every LAN try is refused for a back-off that doubles up to
    LOCK_MAX_S, so a loop of guesses gets about MAX_WRONG tries per LOCK_MAX_S. The box screen
    (loopback) needs no code, so a locked-out owner still sets up from the box itself.
    """

    def __init__(self, clock=time.monotonic):
        self.lock = threading.Lock()
        self.clock = clock
        self.code = ""
        self.wrong = 0
        self.lock_s = 0.0
        self.until = 0.0

    def new(self, publish) -> str:
        """A fresh code, handed to publish(code) for the box screen before it is accepted."""
        with self.lock:
            code = "".join(secrets.choice(ALPHABET) for _ in range(CODE_LEN))
            publish(code)
            self.code = code
            self.wrong = 0
            self.lock_s = 0.0
            self.until = 0.0
            return self.code

    def locked(self) -> float:
        """Seconds left of the back-off (0 when tries are allowed)."""
        with self.lock:
            return max(0.0, self.until - self.clock())

    def check(self, given: str) -> bool:
        """True for the right code. While locked out, every try is refused, even the right code."""
        with self.lock:
            now = self.clock()
            if now < self.until:
                return False
            norm = given.strip().upper().replace("-", "").replace(" ", "")
            if self.code and hmac.compare_digest(norm.encode(), self.code.encode()):
                return True
            self.wrong += 1
            if self.wrong >= MAX_WRONG:
                self.wrong = 0
                self.lock_s = min(max(self.lock_s * 2, LOCK_MIN_S), LOCK_MAX_S)
                self.until = now + self.lock_s
            return False


class Wizard(BaseHTTPRequestHandler):
    server_version = "onemind-setup"
    helper: Helper = Helper()
    done = threading.Event()
    gate = Gate()
    job: Job | None = None                       # the form being applied, or the last one
    job_lock = threading.Lock()

    def log_message(self, fmt, *args):  # no client addresses in the journal
        pass

    def _send(self, code: int, body: str, ticket: str | None = None) -> None:
        b = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(b)))
        if ticket:
            self.send_header("Set-Cookie", f"{COOKIE}={ticket}; Path=/; HttpOnly; SameSite=Strict")
        self.end_headers()
        self.wfile.write(b)

    def _local(self) -> bool:
        return is_local(self.client_address[0])

    def _configured(self) -> bool | None:
        """Whether the box has an owner; None when the helper cannot tell."""
        try:
            return self.helper.configured()
        except HelperError:
            return None

    def _marker(self) -> str:
        """KIOSK_MARKER when the box's own screen asks with it, else "". Never anything else from the query."""
        query = parse_qs(self.path.partition("?")[2])
        return KIOSK_MARKER if self._local() and query.get("kiosk") == ["1"] else ""

    def _move_on(self) -> str:
        """What takes the box's own screen from a page without a token to the dashboard. The LAN gets nothing."""
        return MOVE_ON % self._marker() if self._local() else ""

    def _taken(self, text: str = "This box is already set up.") -> None:
        """Somebody else did, or is doing, the setup."""
        self._send(409, f"<p>{text}</p>" + self._move_on())

    def _refuse_lan(self) -> bool:
        """Once an owner exists the wizard answers the box itself only. True when it refused.
        Without an answer from the helper the LAN is refused too (fail closed)."""
        if not self._local() and self._configured() is not False:
            self._send(403, "<p>This box is already set up.</p>")
            return True
        return False

    def _form(self, error: str) -> str:
        """The form for this client: the box itself gets the phone panel and no code field; the LAN gets the
        code field and never the code."""
        local = self._local()
        phone = phone_panel(self.gate.code, lan_address(), socket.gethostname()) if local else ""
        return FORM.format(style=STYLE, error=error, phone=phone, code_field="" if local else CODE_FIELD,
                           kiosk_field=kiosk_field(), marker=self._marker(), move_on=self._move_on())

    def _show_form(self, code: int, error: str = "") -> None:
        """The form, with a ticket for this browser (the one it has, else a new one)."""
        alert = f'<p role="alert"><strong>{html.escape(error)}</strong></p>' if error else ""
        self._send(code, self._form(alert), self._ticket() or secrets.token_urlsafe(32))

    def _ticket(self) -> str | None:
        for part in (self.headers.get("Cookie") or "").split(";"):
            name, _, value = part.strip().partition("=")
            if name == COOKIE and TICKET_RE.fullmatch(value):
                return value
        return None

    def _my_job(self) -> Job | None:
        """The job this browser started, if any."""
        job, ticket = Wizard.job, self._ticket()
        if job and job.ticket and ticket and hmac.compare_digest(job.ticket, ticket):
            return job
        return None

    def _gone(self) -> bool:
        """True when the browser has closed this connection (a reload, a closed tab): what is written now is lost."""
        try:
            ready, _, _ = select.select([self.connection], [], [], 0)
            return bool(ready) and not self.connection.recv(1, socket.MSG_PEEK)
        except OSError:
            return True

    def _follow(self, job: Job, wait: float | None) -> None:
        """Answer for a job: its result when it ends within `wait` seconds (None: however long the helper takes),
        else the page that asks again. Never "failed" while the helper is still working."""
        if not job.finished.wait(wait):
            return self._send(202, WORKING.format(style=STYLE, marker=self._marker()))
        if job.error is not None:
            return self._failed(job.error)
        with job.lock:
            if job.reply is None:
                return self._taken()
            if self._gone():
                return                           # kept for this browser's next request
            try:
                self._send(200, self._done_page(job.role, job.reply))
            except OSError:
                return
            job.reply = None
        self.done.set()

    def _failed(self, exc: HelperError) -> None:
        if exc.kind == "configured":
            return self._taken()
        if exc.kind == "invalid":
            return self._show_form(400, str(exc))
        if self.helper.owner_known():            # it was applied, only the answer is missing
            self._send(503, NO_ANSWER)
            return self.done.set()
        return self._show_form(503, "The setup helper could not apply this. This box is not set up yet: try again, "
                                    "or set up on the box screen.")

    def do_GET(self):
        path = self.path.split("?")[0]
        # Only the page itself may fetch the answer: a browser also asks for /favicon.ico, which would use up the token.
        if path in ("/", "/setup") and (job := self._my_job()):
            return self._follow(job, 0)
        if self._refuse_lan():
            return
        if path == "/healthz":
            # the box screen asks from loopback; the LAN learns nothing from this box before the code
            return self._send(200 if self._local() else 403, "setup" if self._local() else "forbidden")
        self._show_form(200)

    def do_POST(self):
        if self.path != "/setup" + self._marker():   # the marker is the only query a form is given
            return self._send(404, "not found")
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_BODY:
            return self._send(413, "too large")
        form = {k: v[0] for k, v in parse_qs(self.rfile.read(n).decode("utf-8", "replace")).items()}
        mine = self._my_job()
        if mine and mine.error is None:          # sent twice (a reload): follow the first one
            return self._follow(mine, PAGE_WAIT_S)
        if self._refuse_lan():
            return
        configured = self._configured()
        if configured is None:
            return self._send(503, "<p>The setup helper is not answering. Try again in a moment.</p>")
        if configured:
            return self._taken()
        if not self._local() and not self.gate.check(form.get("code", "")):
            wait = self.gate.locked()
            msg = (f"Too many wrong codes. Wait {int(wait) + 1} seconds, or set up on the box screen."
                   if wait else "Wrong setup code. Read it on the box screen.")
            return self._show_form(429 if wait else 403, msg)
        try:
            cfg = fb.validate({k: form.get(k, "") for k in fb.WIZARD_KEYS})
        except fb.ConfigError as exc:
            return self._show_form(400, str(exc))
        ticket = self._ticket()
        with Wizard.job_lock:
            running = Wizard.job is not None and not Wizard.job.finished.is_set()
            if not running:
                Wizard.job = Job(self.helper, cfg, ticket)
            job = Wizard.job
        if running and job is not self._my_job():
            return self._taken("This box is being set up from another page. The result, with the owner token, is "
                               "shown there.")
        self._follow(job, PAGE_WAIT_S if ticket else None)

    def _done_page(self, role: str, reply: dict) -> str:
        token, nxt = "", "This page stops answering in a few seconds."
        if role == "hub":
            t = reply.get("token")
            if isinstance(t, str) and t:          # the helper hands it over once and deletes its copy
                token = ("<p>Your <strong>owner token</strong>. Copy it now: it is shown once and only its "
                         f"sha256 is kept.</p><p><code>{html.escape(t)}</code></p>" + MASK)
            else:
                token = "<p>The owner token was shown on the box's screen.</p>"
            nxt = "Reload this address in a minute for the dashboard."
        else:
            nxt = ("It now asks the hub to join: approve it on the hub's dashboard (Approvals) after checking "
                   "that the code shown there matches the one on this box's console. This page stops answering "
                   "in a few seconds.")
        cont = CONTINUE if role == "hub" and self._local() else ""
        return DONE.format(style=STYLE, role=role, token=token, next=nxt, cont=cont)


def wait_to_leave(helper: Helper, done: threading.Event) -> None:
    """Return when this page has to give its port to the gateway: once the answer was shown (`done`), or HANDOVER_S
    after the box got its owner. Without the second rule an answer nobody fetched kept the port until a restart."""
    since = None
    while not done.wait(1.0):
        job = Wizard.job
        if helper.owner_known() and (job is None or job.finished.is_set()):
            since = time.monotonic() if since is None else since
            if time.monotonic() - since >= HANDOVER_S:
                return


def main() -> int:
    Wizard.helper = Helper(os.environ.get("ONEMIND_SETUP_HELPER", HELPER_SOCK))
    try:
        if Wizard.helper.configured():
            print("onemind-setup: already configured; nothing to do")
            return 0
        # the helper writes it to /run/onemind/setup-code for the box screen and shows it on the screen's terminals
        Wizard.gate.new(Wizard.helper.publish_code)
    except HelperError as exc:
        print(f"onemind-setup: {exc}", file=sys.stderr, flush=True)
        return 1                                   # Restart=on-failure tries again
    port = int(os.environ.get("ONEMIND_SETUP_PORT", "8080"))
    srv = ThreadingHTTPServer((os.environ.get("ONEMIND_SETUP_BIND", "0.0.0.0"), port), Wizard)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    print(f"onemind-setup: waiting on :{port}", flush=True)
    wait_to_leave(Wizard.helper, Wizard.done)
    srv.shutdown()
    srv.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
