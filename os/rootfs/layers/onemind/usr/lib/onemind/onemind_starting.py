# SPDX-License-Identifier: Apache-2.0
"""The "OneMind is starting" page: answers on the gateway's HTTPS ports until the gateway is ready, then leaves.

Why it exists: the hub's gateway needs a while after power-on (Python start, database, NATS retry), and a
browser that visits earlier gets "connection refused", which looks like a broken box. This tiny process starts
first, holds :443 and :8443 with the box's own certificate, and answers every request with HTTP 503 and a page
that reloads itself every few seconds. 503 (not 200) so nothing mistakes it for the dashboard: the health gate
and monitors keep waiting for the real /healthz.

Hand-over: the page and the gateway both bind with SO_REUSEPORT (core/onemind_core/serve.py _bind), same user.
A bound socket that does not listen() gets no connections, so the gateway takes traffic only when it really
listens (after its own startup finished). While both listen, the kernel spreads new connections over the two,
so every moment the page stays after the gateway is ready is a moment where about half the requests to a
ready box get 503. So the page leaves as soon as the gateway is proven to answer, not after a fixed grace:
the gateway's loopback /healthz answers 200 AND, on every HTTPS port, a probe connection was answered by the
gateway itself (an HTTP response without the X-OneMind-Starting header). The gateway then listens on every
port, so closing the page's sockets leaves no connection with nobody to take it.

No reset at the hand-over (image run 47237676914, F11: one probe of 108 got ECONNRESET). With SO_REUSEPORT each
listener has its own accept queue, and the kernel picks the listener when the SYN arrives. Closing a listener
used to reset every connection still waiting in its queue (or half-way through the handshake). Two things stop
that: the image sets net.ipv4.tcp_migrate_req = 1 (base etc/sysctl.d/93-onemind-reuseport-handover.conf, Linux
5.14+), so the kernel moves those connections to the gateway's listener in the same group when the page closes;
and the page itself, once it stops, first accepts and answers whatever is already queued, then closes at once,
so the window is as short as user space can make it even where that setting is missing.

Started again while the gateway already answers (onemind-gateway.service Wants= this unit, so every start or
restart of the gateway, such as the hub's mesh setup rewriting gateway.env, starts the page too, and systemd
starts it before the gateway's restart job runs): the page then does not bind at all and exits at once. Before
this check it bound beside the healthy gateway and kept answering 503 to about half the requests for its
grace period (the cloud battery's C3 saw unauth=503 and no dashboard right after a 200 from /healthz).

Stdlib plus onemind_core.ca (the same code the gateway uses to make its HTTPS certificate). Tied to
unit onemind-starting.service; test: test/unit/test_starting.py; battery: test/qemu F10.
"""
from __future__ import annotations

import os
import socket
import ssl
import sys
import threading
import time
import urllib.request
from pathlib import Path

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="refresh" content="3"><title>OneMind is starting</title>
<style>:root{color-scheme:light dark;--bg:#fff;--fg:#14171f;--mut:#5b6472;--ac:#4f46e5}
@media (prefers-color-scheme:dark){:root{--bg:#0e1118;--fg:#eef0f5;--mut:#9aa3b2;--ac:#818cf8}}
body{margin:0;min-height:100vh;display:grid;place-items:center;background:var(--bg);color:var(--fg);
font:16px/1.5 system-ui,sans-serif}main{padding:0 16px;max-width:30rem;text-align:center}
h1{font-size:1.5rem;margin:1rem 0 .25rem}p{color:var(--mut);margin:.25rem 0}
.d{width:2.5rem;height:2.5rem;margin:auto;border-radius:50%;border:3px solid var(--mut);border-top-color:var(--ac);
animation:s 1s linear infinite}@keyframes s{to{transform:rotate(1turn)}}
@media (prefers-reduced-motion:reduce){.d{animation:none}}</style></head>
<body><main><div class="d" role="img" aria-label="Loading"></div><h1>OneMind is starting</h1>
<p>Your box is waking up. This page reloads by itself and the dashboard appears when it is ready.</p>
<p>This usually takes about a minute after power-on.</p></main></body></html>
"""
PAGE_BYTES = PAGE.encode()
RESPONSE = (b"HTTP/1.1 503 Service Unavailable\r\nContent-Type: text/html; charset=utf-8\r\n"
            b"Content-Length: " + str(len(PAGE_BYTES)).encode() + b"\r\nRetry-After: 3\r\nCache-Control: no-store\r\n"
            b"X-OneMind-Starting: 1\r\nConnection: close\r\n\r\n")
HEAD_RESPONSE = RESPONSE
MARKER = b"x-onemind-starting: 1"
MIGRATE_REQ = "/proc/sys/net/ipv4/tcp_migrate_req"
POLL_S = 0.25          # while the gateway is not up yet
PROBES = 4             # per port and round once /healthz is 200: each lands on the gateway with p ~ 1/2 (or 1 on BSD)
PROBE_TIMEOUT_S = 2.0
_ANSWERING_LOCK = threading.Lock()


def bind(host: str, port: int) -> socket.socket:
    """Same options as the gateway's _bind (SO_REUSEPORT is what lets the two share the port)."""
    sock = socket.socket(socket.AF_INET6 if ":" in host else socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
    sock.bind((host, port))
    sock.listen(128)
    return sock


def answer(conn: socket.socket, ctx: ssl.SSLContext | None) -> None:
    try:
        conn.settimeout(5)
        if ctx is not None:
            conn = ctx.wrap_socket(conn, server_side=True)
        data = b""
        while b"\r\n\r\n" not in data and len(data) < 8192:
            chunk = conn.recv(2048)
            if not chunk:
                break
            data += chunk
        conn.sendall(HEAD_RESPONSE if data.startswith(b"HEAD ") else RESPONSE + PAGE_BYTES)
    except (OSError, ssl.SSLError):
        pass
    finally:
        try:
            conn.close()
        except OSError:
            pass


def serve(sock: socket.socket, ctx: ssl.SSLContext | None, stop: threading.Event,
          answering: list[threading.Thread] | None = None) -> None:
    sock.settimeout(0.2)
    while not stop.is_set():
        try:
            conn, _ = sock.accept()
        except socket.timeout:
            continue
        except OSError:
            return
        t = threading.Thread(target=answer, args=(conn, ctx), daemon=True)
        t.start()
        if answering is not None:
            with _ANSWERING_LOCK:            # two ports, two serve threads; finished answers are dropped
                answering[:] = [x for x in answering if x.is_alive()] + [t]


def gateway_ready(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=2) as r:  # loopback only
            return r.status == 200
    except (OSError, ValueError):
        return False


def probe_host(host: str) -> str:
    """Where a local probe connects for a listener bound to `host` (a wildcard means loopback)."""
    if host in ("", "0.0.0.0"):
        return "127.0.0.1"
    if host == "::":
        return "::1"
    return host


def answered_by_gateway(host: str, port: int, timeout: float = PROBE_TIMEOUT_S) -> bool:
    """One HTTPS request to host:port; True when the answer is an HTTP response that is not this page's
    (no X-OneMind-Starting header): the gateway itself accepted that connection, so it listens on the port.
    Any status counts (the request is unauthenticated; only who answered matters)."""
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE   # loopback; only the response header is read
    try:
        with socket.create_connection((probe_host(host), port), timeout) as raw, ctx.wrap_socket(raw) as s:
            s.sendall(b"GET /healthz HTTP/1.1\r\nHost: onemind.local\r\nConnection: close\r\n\r\n")
            head = b""
            while b"\r\n\r\n" not in head and len(head) < 16384:
                chunk = s.recv(4096)
                if not chunk:
                    break
                head += chunk
    except (OSError, ssl.SSLError, ValueError):
        return False
    head = head.split(b"\r\n\r\n", 1)[0].lower()
    return head.startswith(b"http/") and MARKER not in head


def gateway_answers(host: str, ports: list[int], url: str, ready=gateway_ready, probe=answered_by_gateway,
                    seen: set[int] | None = None, tries: int = PROBES) -> bool:
    """The gateway is up and listening on every HTTPS port: /healthz is 200 and each port (not yet in `seen`)
    gave one answer from the gateway within `tries` probes. `seen` keeps the ports already proven across rounds."""
    seen = set() if seen is None else seen
    if not ready(url):
        return False
    for port in ports:
        if port not in seen and any(probe(host, port) for _ in range(tries)):
            seen.add(port)
    return all(p in seen for p in ports)


def migrate_on(path: str = MIGRATE_REQ) -> bool:
    """The kernel moves queued connections to the gateway's listener when the page closes (see the docstring)."""
    try:
        with open(path, encoding="ascii") as f:
            return f.read().strip() == "1"
    except (OSError, ValueError):
        return False


def drain_and_close(socks: list[socket.socket], ctx: ssl.SSLContext | None,
                    answering: list[threading.Thread]) -> None:
    """Accept and answer every connection already queued on the page's listeners, then close them straight away
    (closing a listener with connections still in its queue resets them unless the kernel migrates them)."""
    for sock in socks:
        try:
            sock.setblocking(False)
            while True:
                conn, _ = sock.accept()
                conn.setblocking(True)
                t = threading.Thread(target=answer, args=(conn, ctx), daemon=True)
                t.start()
                answering.append(t)
        except (BlockingIOError, InterruptedError):
            pass
        except OSError:
            pass
        finally:
            sock.close()


def notify(state: str) -> None:
    """sd_notify without libsystemd: Type=notify makes the gateway wait (After=) until the page listens."""
    path = os.environ.get("NOTIFY_SOCKET", "")
    if not path:
        return
    s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    try:
        s.sendto(state.encode(), "\0" + path[1:] if path.startswith("@") else path)
    except OSError:
        pass
    finally:
        s.close()


def run(env: dict[str, str], ready=gateway_ready, poll: float = POLL_S, probe=answered_by_gateway) -> int:
    if env.get("ONEMIND_NET_TLS") != "1":       # no HTTPS on this box: nothing to hold
        notify("READY=1")
        return 0
    host = env.get("ONEMIND_NET_HTTPS_HOST", "0.0.0.0")
    ports = [int(p) for p in env.get("ONEMIND_NET_HTTPS_PORTS", "443,8443").split(",") if p.strip()]
    url = f"http://127.0.0.1:{env.get('ONEMIND_PORT', '8080')}/healthz"
    # Started beside a gateway that already answers (a gateway restart pulls this unit in through Wants=): there
    # is nothing to cover, and binding now would only send part of the traffic to a page saying "starting".
    if gateway_answers(host, ports, url, ready, probe):
        notify("READY=1")
        return 0
    from onemind_core.ca import BoxCA          # the gateway venv
    tls_dir = env.get("ONEMIND_NET_TLS_DIR") or os.path.join(env.get("ONEMIND_DATA_DIR", "."), "tls")
    from onemind_core.ca import existing_box_name
    # The CA's own box name wins over ONEMIND_NET_BOX_NAME (the first-boot name) so this stays in step with the gateway.
    box = existing_box_name(Path(tls_dir)) or env.get("ONEMIND_NET_BOX_NAME") or "onemind"
    cert = BoxCA(Path(tls_dir), box).ensure_https_cert()
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(str(cert.cert_path), str(cert.key_path))
    if not migrate_on():
        print(f"onemind-starting: {MIGRATE_REQ} is not 1; a connection queued at the hand-over could be reset",
              file=sys.stderr)
    socks = [bind(host, p) for p in ports]
    stop = threading.Event()
    answering: list[threading.Thread] = []
    threads = [threading.Thread(target=serve, args=(s, ctx, stop, answering), daemon=True) for s in socks]
    for t in threads:
        t.start()
    notify("READY=1")
    seen: set[int] = set()
    while not gateway_answers(host, ports, url, ready, probe, seen):
        time.sleep(poll)
    stop.set()                                   # the gateway listens on every port: leave now, no overlap
    for t in threads:
        t.join(1)
    with _ANSWERING_LOCK:
        drain_and_close(socks, ctx, answering)   # queued connections get their page, then the listeners go
    end = time.monotonic() + 6                  # let the pages already accepted finish (answer() times out at 5 s)
    for t in list(answering):
        t.join(max(0.0, end - time.monotonic()))
    return 0


if __name__ == "__main__":
    sys.exit(run(dict(os.environ)))
