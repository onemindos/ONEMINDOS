# SPDX-License-Identifier: Apache-2.0
"""The "OneMind is starting" page (onemind_starting.py): it answers 503 over HTTPS, shares the port with the
gateway (SO_REUSEPORT), hands over without a gap and without lingering beside a ready gateway (no fixed
grace: it leaves once the gateway answers on every HTTPS port, and never binds beside a gateway that already
answers), and the units are ordered so the gateway no longer waits
for the network. Whole-boot proof is test/qemu F11 (CRITERIA-FIRSTBOOT.md section 7; renumbered from F10 on release/next)."""
from pathlib import Path
import importlib.util, os, socket, ssl, sys, tempfile, threading, time, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LIB = os.path.join(ROOT, "os", "rootfs", "layers", "onemind", "usr", "lib")
sys.path.insert(1, os.path.join(ROOT, "core"))
spec = importlib.util.spec_from_file_location("onemind_starting", os.path.join(LIB, "onemind", "onemind_starting.py"))
st = importlib.util.module_from_spec(spec)
spec.loader.exec_module(st)


def read(*p):
    with open(os.path.join(ROOT, *p)) as f:
        return f.read()


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def fetch(port, method="GET"):
    ctx = ssl.create_default_context()
    ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE   # loopback test with a throw-away CA
    with socket.create_connection(("127.0.0.1", port), 3) as raw, ctx.wrap_socket(raw) as s:
        s.sendall(f"{method} /anything HTTP/1.1\r\nHost: x\r\n\r\n".encode())
        buf = b""
        while chunk := s.recv(4096):
            buf += chunk
    return buf.decode()


class Units(unittest.TestCase):
    def test_gateway_does_not_wait_for_the_network_or_nats(self):
        unit = read("os", "rootfs", "layers", "onemind", "usr", "lib", "systemd", "system", "onemind-gateway.service")
        active = [l for l in unit.splitlines() if l.startswith(("After=", "Wants=", "Requires="))]
        self.assertTrue(active)
        for l in active:
            self.assertNotIn("network-online", l)
        self.assertFalse([l for l in active if l.startswith("After=") and "onemind-nats" in l])
        self.assertTrue([l for l in active if l.startswith("After=") and "onemind-starting.service" in l])

    def test_starting_unit(self):
        unit = read("os", "rootfs", "layers", "onemind", "usr", "lib", "systemd", "system", "onemind-starting.service")
        for want in ("Type=notify", "User=onemind", "AmbientCapabilities=CAP_NET_BIND_SERVICE",
                     "ExecStart=/usr/lib/onemind/onemind-starting", "After=onemind-firstboot.service"):
            self.assertIn(want, unit)
        self.assertNotIn("network-online", unit)
        wrapper = os.path.join(LIB, "onemind", "onemind-starting")
        self.assertTrue(os.access(wrapper, os.X_OK))
        self.assertIn("onemind_starting.py", read("os", "rootfs", "layers", "onemind", "usr", "lib", "onemind", "onemind-starting"))

    def test_hub_firstboot_starts_it_first_and_workers_do_not(self):
        spec2 = importlib.util.spec_from_file_location("fb", os.path.join(LIB, "onemind", "onemind_firstboot.py"))
        fb = importlib.util.module_from_spec(spec2)
        spec2.loader.exec_module(fb)
        self.assertEqual(fb.ROLE_UNITS["hub"][0], "onemind-starting.service")
        for role in ("worker", "leaf"):
            self.assertNotIn("onemind-starting.service", fb.ROLE_UNITS[role])


class Page(unittest.TestCase):
    def test_503_with_marker_and_never_200(self):
        self.assertIn(b"503 Service Unavailable", st.RESPONSE)
        self.assertIn(b"X-OneMind-Starting: 1", st.RESPONSE)
        self.assertIn(b"no-store", st.RESPONSE)
        self.assertIn(b"OneMind is starting", st.PAGE_BYTES)
        self.assertIn(b"Content-Length: " + str(len(st.PAGE_BYTES)).encode(), st.RESPONSE)

    def test_no_tls_means_nothing_to_hold(self):
        self.assertEqual(st.run({}), 0)


try:
    from onemind_core.ca import BoxCA
    from cryptography import x509
    # ca.py reads Certificate.not_valid_after_utc (cryptography >= 42). An older system cryptography (41.x on
    # GitHub's ubuntu-24.04 runners) imports fine but fails at issue time, so check the attribute too. The gateway
    # venv run of this file (ci.yml, gateway Python step) still exercises it with the pinned cryptography.
    HAVE_CA = hasattr(x509.Certificate, "not_valid_after_utc")
except Exception:                       # a system cryptography older than the gateway venv's: CI image job runs it
    HAVE_CA = False


class GatewayGate(unittest.TestCase):
    """When the page counts the gateway as up (portable: fake health check and probe)."""

    def test_healthz_alone_is_not_enough(self):
        calls = []
        probe = lambda h, p: calls.append(p) or False
        self.assertFalse(st.gateway_answers("0.0.0.0", [443, 8443], "u", lambda _u: True, probe))
        self.assertEqual(sorted(set(calls)), [443, 8443])

    def test_no_probe_while_healthz_fails(self):
        calls = []
        self.assertFalse(st.gateway_answers("0.0.0.0", [443], "u", lambda _u: False, lambda h, p: calls.append(p) or True))
        self.assertEqual(calls, [])

    def test_every_port_must_answer_and_proven_ports_are_kept(self):
        seen, up = set(), {443}
        probe = lambda h, p: p in up
        self.assertFalse(st.gateway_answers("0.0.0.0", [443, 8443], "u", lambda _u: True, probe, seen))
        self.assertEqual(seen, {443})
        up = {8443}                       # 443 is not probed again once proven
        self.assertTrue(st.gateway_answers("0.0.0.0", [443, 8443], "u", lambda _u: True, probe, seen))

    def test_probe_targets_loopback_for_a_wildcard(self):
        self.assertEqual(st.probe_host("0.0.0.0"), "127.0.0.1")
        self.assertEqual(st.probe_host("::"), "::1")
        self.assertEqual(st.probe_host("192.0.2.7"), "192.0.2.7")

    def test_no_fixed_grace_overlap(self):
        # A fixed grace after /healthz kept both listeners for seconds: about half the requests to a ready box got 503.
        self.assertFalse(hasattr(st, "GRACE_S"))
        self.assertNotIn("grace", st.run.__code__.co_varnames)


class FakeGateway:
    """A listener like the gateway's (SO_REUSEPORT, same port, TLS) that answers every request with 200, no marker."""

    def __init__(self, port, cert):
        self.ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.ctx.load_cert_chain(str(cert.cert_path), str(cert.key_path))
        self.sock = st.bind("127.0.0.1", port)
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._serve, daemon=True)
        self.thread.start()

    def _serve(self):
        self.sock.settimeout(0.1)
        while not self.stop.is_set():
            try:
                conn, _ = self.sock.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            threading.Thread(target=self._answer, args=(conn,), daemon=True).start()

    def _answer(self, conn):
        try:
            conn.settimeout(5)
            with self.ctx.wrap_socket(conn, server_side=True) as s:
                data = b""
                while b"\r\n\r\n" not in data:
                    chunk = s.recv(2048)
                    if not chunk:
                        break
                    data += chunk
                s.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok")
        except (OSError, ssl.SSLError):
            pass

    def close(self):
        self.stop.set()
        self.thread.join(2)
        self.sock.close()


@unittest.skipUnless(HAVE_CA, "onemind_core.ca needs the gateway's cryptography")
class Handover(unittest.TestCase):
    def env(self, d, port):
        return {"ONEMIND_NET_TLS": "1", "ONEMIND_NET_TLS_DIR": d, "ONEMIND_NET_BOX_NAME": "testbox",
                "ONEMIND_NET_HTTPS_HOST": "127.0.0.1", "ONEMIND_NET_HTTPS_PORTS": str(port)}

    def test_probe_tells_the_page_from_the_gateway(self):
        with tempfile.TemporaryDirectory() as d:
            cert = BoxCA(Path(d), "testbox").ensure_https_cert()
            port = free_port()
            self.assertFalse(st.answered_by_gateway("127.0.0.1", port, 1))     # nobody listens
            gw = FakeGateway(port, cert)
            try:
                self.assertTrue(st.answered_by_gateway("127.0.0.1", port, 3))
            finally:
                gw.close()

    def test_serves_then_hands_the_port_to_the_gateway_and_stops_listening(self):
        with tempfile.TemporaryDirectory() as d:
            port = free_port()
            cert = BoxCA(Path(d), "testbox").ensure_https_cert()   # the CA exists as firstboot makes it
            healthy = threading.Event()
            result = []
            t = threading.Thread(target=lambda: result.append(
                st.run(self.env(d, port), ready=lambda _u: healthy.is_set(), poll=0.05)))
            t.start()
            for _ in range(100):
                try:
                    out = fetch(port)
                    break
                except OSError:
                    time.sleep(0.05)
            else:
                self.fail("the starting page never answered")
            self.assertTrue(out.startswith("HTTP/1.1 503"))
            self.assertIn("X-OneMind-Starting: 1", out)
            self.assertTrue(fetch(port, "HEAD").startswith("HTTP/1.1 503"))
            # /healthz on loopback says 200 but nothing of the gateway listens on the HTTPS port yet: keep holding it.
            healthy.set()
            time.sleep(0.5)
            self.assertTrue(t.is_alive())
            self.assertIn("X-OneMind-Starting: 1", fetch(port))
            gw = FakeGateway(port, cert)          # the gateway now listens on the port too
            try:
                refused = 0
                t0 = time.time()
                while t.is_alive() and time.time() - t0 < 10:
                    try:
                        fetch(port)
                    except ConnectionRefusedError:
                        refused += 1
                    except OSError:
                        pass
                    time.sleep(0.02)
                t.join(8)
                self.assertFalse(t.is_alive(), "the page did not leave once the gateway answered")
                self.assertEqual(result, [0])
                self.assertEqual(refused, 0)
                # After the hand-over only the gateway holds the port: no answer carries the page's marker.
                answers = [fetch(port) for _ in range(20)]
                self.assertEqual([a for a in answers if "X-OneMind-Starting" in a], [])
                self.assertTrue(all(a.startswith("HTTP/1.1 200") for a in answers))
            finally:
                gw.close()

    def test_started_beside_a_running_gateway_it_does_not_bind(self):
        # onemind-gateway.service Wants= the page, so a gateway restart starts it while the old gateway still answers.
        with tempfile.TemporaryDirectory() as ca_dir, tempfile.TemporaryDirectory() as d:
            port = free_port()
            gw = FakeGateway(port, BoxCA(Path(ca_dir), "testbox").ensure_https_cert())
            try:
                t0 = time.time()
                self.assertEqual(st.run(self.env(d, port), ready=lambda _u: True, poll=0.05), 0)
                self.assertLess(time.time() - t0, 10)
                self.assertEqual(os.listdir(d), [])       # never got as far as its certificate, let alone a bind
                answers = [fetch(port) for _ in range(20)]
                self.assertEqual([a for a in answers if "X-OneMind-Starting" in a], [])
            finally:
                gw.close()


class NoResetAtHandover(unittest.TestCase):
    """Image run 47237676914 (F11): one probe got ECONNRESET when the page closed its listener. Queued connections are
    answered before the close, and the kernel is told to move any that are left to the gateway's listener."""

    def test_queued_connections_get_their_page_not_a_reset(self):
        port = free_port()
        lst = st.bind("127.0.0.1", port)
        clients = [socket.create_connection(("127.0.0.1", port), 3) for _ in range(3)]   # queued, never accepted
        for c in clients:
            c.sendall(b"GET / HTTP/1.1\r\nHost: x\r\n\r\n")
        answering = []
        st.drain_and_close([lst], None, answering)
        self.assertEqual(lst.fileno(), -1)                   # the listener is closed
        for t in answering:
            t.join(3)
        self.assertEqual(len(answering), 3)
        for c in clients:
            buf = b""
            with c:
                while chunk := c.recv(4096):
                    buf += chunk
            self.assertTrue(buf.startswith(b"HTTP/1.1 503"))
            self.assertIn(st.MARKER, buf.lower())

    def test_the_image_moves_queued_connections_to_the_gateway(self):
        conf = read("os", "rootfs", "layers", "base", "etc", "sysctl.d", "93-onemind-reuseport-handover.conf")
        self.assertRegex(conf, r"(?m)^net\.ipv4\.tcp_migrate_req = 1$")
        with tempfile.TemporaryDirectory() as d:
            on, off = os.path.join(d, "on"), os.path.join(d, "off")
            Path(on).write_text("1\n")
            Path(off).write_text("0\n")
            self.assertTrue(st.migrate_on(on))
            self.assertFalse(st.migrate_on(off))
            self.assertFalse(st.migrate_on(os.path.join(d, "missing")))


class Wiring(unittest.TestCase):
    def test_f11_probe_compiles_and_budget_has_the_key(self):
        import ast, json, re as _re
        src = read("test", "qemu", "firstboot.py")
        ast.parse(src)
        probe = _re.search(r"F11_PY = r'''(.*?)'''", src, _re.S).group(1)
        compile(probe, "f11-probe", "exec")
        self.assertIn("f11(vm", src)
        self.assertIn("time_to_dashboard_s", json.loads(read("test", "perf", "budget.json")))

    def test_perf_check_reads_the_dashboard_report(self):
        pspec = importlib.util.spec_from_file_location("perf", os.path.join(ROOT, "test", "perf", "perf.py"))
        perf = importlib.util.module_from_spec(pspec)
        pspec.loader.exec_module(perf)
        m = perf.measured([{"kind": "dashboard", "time_to_dashboard_s": 42.0}])
        self.assertEqual(m, {"time_to_dashboard_s": 42.0})
        _, ok = perf.check({"time_to_dashboard_s": 90}, m, ["time_to_dashboard_s"])
        self.assertTrue(ok)
        _, ok = perf.check({"time_to_dashboard_s": 30}, m, ["time_to_dashboard_s"])
        self.assertFalse(ok)

    def test_criteria_section_is_preregistered(self):
        import hashlib
        h = hashlib.sha256(open(os.path.join(ROOT, "test", "qemu", "CRITERIA-FIRSTBOOT.md"), "rb").read()).hexdigest()
        self.assertIn(h, read("test", "qemu", "PREREGISTRATION.sha256"))


class GatewayBind(unittest.TestCase):
    def test_gateway_binds_with_reuseport(self):
        self.assertIn("SO_REUSEPORT", read("core", "onemind_core", "serve.py"))
        try:
            from onemind_core import serve
        except Exception as e:      # uvicorn not installed in this interpreter
            self.skipTest(str(e))
        port = free_port()
        a = serve._bind("127.0.0.1", port)
        try:
            b = st.bind("127.0.0.1", port)   # would raise EADDRINUSE without SO_REUSEPORT on both
            b.close()
        finally:
            a.close()


if __name__ == "__main__":
    unittest.main()
