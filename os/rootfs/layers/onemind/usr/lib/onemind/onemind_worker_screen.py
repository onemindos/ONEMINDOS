# SPDX-License-Identifier: Apache-2.0
"""The worker's screen (#2347): what a monitor on a worker or leaf box shows, in the OneMind look.

A hub's monitor shows the dashboard, which the gateway serves on loopback :8080. A worker or leaf runs no gateway,
so its monitor showed the text screen (onemind_screen.py) and, before #1865, "ONEMIND IS STARTING" for good. This
small server takes the gateway's place on loopback :8080 on those boxes only: the screen's browser (onemind-kiosk,
or the PC launcher's kiosk mode) opens http://localhost:8080/?kiosk=1 as on a hub and finds the worker page.

It serves three things and nothing else, to 127.0.0.1 only, for GET only:
  /              the page (/usr/share/onemind/screen/worker.html): self-contained, it asks /status.json every 2 s
  /status.json   the box's name, address, role and live state, from the same facts as the text screen
                 (onemind_screen.gather): joining (with the public match code the owner compares on the hub),
                 connected, or hub unreachable, and the next steps for each
  /healthz       200 "worker", so the browser's wait for the screen's address ends as on a hub

It reads files and probes loopback NATS; it writes nothing and holds no secret: the match code is the public
comparison code the text screen and the hub's Approvals both show. The text screen stays the fallback: on a box
without the compositor, or with the kiosk turned off, nothing here runs. Run by onemind-worker-screen.service.
"""
import http.server, json, os, sys, urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import onemind_screen as screen  # noqa: E402  (same folder; -I does not add it)

PAGE = "/usr/share/onemind/screen/worker.html"
BIND = ("127.0.0.1", 8080)
ROLES = ("worker", "leaf")
HOSTS = {"localhost:8080", "127.0.0.1:8080"}  # a page on another name (DNS rebinding) is refused
MAX_PAGE = 256 * 1024


def status(info):
    """The page's facts from onemind_screen.gather() output (a pure function: the tests call it), or None on a box
    that is not a worker or leaf."""
    role = info.get("role")
    if role not in ROLES:
        return None
    out = {"role": role, "name": info.get("name") or info.get("host") or "this box",
           "address": (info.get("addrs") or [None])[0], "hub": info.get("hub") if info.get("joined") else None}
    if info.get("joined") and info.get("link_up"):
        out.update(state="connected", title="Connected to the hub",
                   steps=["Nothing to do here: this box works for its hub.",
                          f"Manage it from the hub's dashboard{' at ' + out['hub'] if out['hub'] else ''}: Devices."])
    elif info.get("joined"):
        out.update(state="unreachable", title="The hub cannot be reached",
                   steps=["Check this box's network cable or Wi-Fi, and that the hub is on.",
                          "Nothing needs to be done again: the link comes back by itself within a minute of the "
                          "network returning.",
                          "If the hub moved to another network, open Devices on its dashboard."])
    elif info.get("match_code"):
        out.update(state="joining", title="Waiting for the owner's approval", match_code=info["match_code"],
                   steps=["On the hub's dashboard, open Approvals.",
                          f"Check that the request shows the same match code as this screen: {info['match_code']}.",
                          "Approve it there. This screen then says Connected; nothing needs to be typed here."])
    else:
        out.update(state="starting", title="Getting ready to join the hub",
                   steps=["This box is starting its request to join. The match code appears here in a moment.",
                          "If nothing changes within a few minutes, check the network cable or Wi-Fi."])
    if not out["address"]:
        out["steps"] = ["This box has no network address yet: check the cable or Wi-Fi.", *out["steps"]]
    return out


class Handler(http.server.BaseHTTPRequestHandler):
    server_version = "OneMind-worker-screen"
    sys_version = ""
    page = b""
    gather = staticmethod(screen.gather)

    def log_message(self, fmt, *args):  # every 2 s from the page: no journal lines for that
        pass

    def _send(self, code, body, kind):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; "
                         "style-src 'unsafe-inline'; connect-src 'self'; img-src data:; base-uri 'none'; "
                         "form-action 'none'; frame-ancestors 'none'")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_GET(self):  # noqa: N802 (http.server's name)
        if self.headers.get("Host", "") not in HOSTS:
            return self._send(421, b"wrong host\n", "text/plain; charset=utf-8")
        path = urllib.parse.urlsplit(self.path).path
        if path in ("/", "/index.html"):
            return self._send(200, self.page, "text/html; charset=utf-8")
        if path == "/status.json":
            facts = status(self.gather())
            if facts is None:
                return self._send(503, b'{"state":"not-a-worker"}\n', "application/json")
            return self._send(200, (json.dumps(facts) + "\n").encode(), "application/json")
        if path == "/healthz":
            return self._send(200, b"worker\n", "text/plain; charset=utf-8")
        return self._send(404, b"not found\n", "text/plain; charset=utf-8")

    do_HEAD = do_GET

    def _refuse(self):
        self._send(405, b"read only\n", "text/plain; charset=utf-8")

    do_POST = do_PUT = do_DELETE = do_PATCH = do_OPTIONS = _refuse


def is_worker(root="/"):
    """True on a box whose first boot made it a worker or leaf (the unit's ExecCondition)."""
    return screen._read_object(screen.fb.Paths(root).state).get("role") in ROLES


def main(argv):
    if argv == ["check"]:
        return 0 if is_worker() else 1
    if argv != ["serve"]:
        print("Usage: onemind-worker-screen check|serve", file=sys.stderr)
        return 2
    with open(PAGE, "rb") as f:
        Handler.page = f.read(MAX_PAGE)
    with http.server.ThreadingHTTPServer(BIND, Handler) as httpd:
        httpd.daemon_threads = True
        httpd.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
