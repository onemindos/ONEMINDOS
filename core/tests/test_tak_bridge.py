# SPDX-License-Identifier: Apache-2.0
"""D-032: the TAK Server link (core/onemind_core/tak/bridge.py, routers/tak.py, tak/enroll.py).

A stand-in TAK Server runs in this test only: a TLS listener on loopback with its own CA that asks for a client
certificate and trusts the box CA, like a TAK Server whose admin added the box CA to its truststore. It sends an ATAK
position report and a tasking message and records what the box sends. The enrollment API is answered by an httpx
mock in the shape TAK Server's CertManagerApi answers (enroll.py has the source reference).
"""

import base64
import json
import socket
import ssl
import threading
import time
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import NameOID
from fastapi.testclient import TestClient

from conftest import ADULT, AGENT, OWNER, OWNER_BOUND, owner_approve
from onemind_core.app import create_app
from onemind_core.routers.position import ADDR_ENV
from onemind_core.tak import cot, enroll

T0 = datetime(2026, 11, 11, 22, 0, 0, tzinfo=UTC)  # the conftest Clock's start


def _ts(t: datetime) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%S.000Z")


def pli(uid: str, typ: str, lat: float, t: datetime = T0) -> bytes:
    return (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><event version="2.0" uid="{uid}" type="{typ}" how="h-e" '
            f'time="{_ts(t)}" start="{_ts(t)}" stale="{_ts(t + timedelta(minutes=6))}"><point lat="{lat}" lon="-77.0365" '
            f'hae="23.4" ce="4.9" le="9999999.0"/><detail><contact callsign="HAWK" endpoint="*:-1:stcp"/>'
            f'<__group name="Cyan" role="Team Lead"/><status battery="71"/></detail></event>').encode()


def make_ca(cn: str):
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)])
    now = datetime.now(UTC)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - timedelta(days=1))
            .not_valid_after(now + timedelta(days=30))
            .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True).sign(key, hashes.SHA256()))
    return key, cert


def sign(ca_key, ca_cert, public_key, subject: x509.Name, *, san=None, server=False):
    now = datetime.now(UTC)
    b = (x509.CertificateBuilder().subject_name(subject).issuer_name(ca_cert.subject).public_key(public_key)
         .serial_number(x509.random_serial_number()).not_valid_before(now - timedelta(days=1))
         .not_valid_after(now + timedelta(days=30))
         .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True))
    if san:
        b = b.add_extension(x509.SubjectAlternativeName(san), critical=False)
    return b.sign(ca_key, hashes.SHA256())


def pem(*certs) -> str:
    return "".join(c.public_bytes(serialization.Encoding.PEM).decode() for c in certs)


class FakeTakServer:
    """TLS on loopback, client certificate required and checked against `client_ca_pem`."""

    def __init__(self, tmp_path, client_ca_pem: str, send: list[bytes]):
        import ipaddress
        self.ca_key, self.ca = make_ca("Fake TAK CA")
        key = ec.generate_private_key(ec.SECP256R1())
        cert = sign(self.ca_key, self.ca, key.public_key(), x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "takserver")]),
                    san=[x509.DNSName("localhost"), x509.IPAddress(ipaddress.ip_address("127.0.0.1"))])
        (tmp_path / "srv.crt").write_text(pem(cert))
        (tmp_path / "srv.key").write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                                             serialization.NoEncryption()))
        self.ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.ctx.load_cert_chain(tmp_path / "srv.crt", tmp_path / "srv.key")
        self.ctx.verify_mode = ssl.CERT_REQUIRED
        self.ctx.load_verify_locations(cadata=client_ca_pem)
        self.sock = socket.create_server(("127.0.0.1", 0))
        self.port = self.sock.getsockname()[1]
        self.send = send
        self.got = b""
        self.connections = 0
        self.peer_cn: str | None = None
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self):
        while True:
            try:
                raw, _ = self.sock.accept()
            except OSError:
                return
            self.connections += 1
            try:
                conn = self.ctx.wrap_socket(raw, server_side=True)
            except (ssl.SSLError, OSError):
                raw.close()
                continue
            der = conn.getpeercert(binary_form=True)
            self.peer_cn = x509.load_der_x509_certificate(der).subject.get_attributes_for_oid(NameOID.COMMON_NAME)[0].value
            for msg in self.send:
                conn.sendall(msg)
            conn.settimeout(0.2)
            deadline = time.monotonic() + 8
            while time.monotonic() < deadline:
                try:
                    chunk = conn.recv(65536)
                except TimeoutError:
                    continue
                except OSError:
                    break
                if not chunk:
                    break
                self.got += chunk
            conn.close()

    def close(self):
        self.sock.close()


def wait_for(cond, timeout=10.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.05)
    return False


@pytest.fixture
def web(settings, clock, executor, monkeypatch):
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    monkeypatch.setenv(ADDR_ENV, f"127.0.0.1:{s.getsockname()[1]}")  # no gpsd: the box has no receiver
    s.close()
    app = create_app(settings, clock=clock, executor=executor)
    with TestClient(app) as c:
        c.tak = app.state.tak
        c.gw = app.state.gateway
        yield c
        app.state.tak.shutdown()


def give_position(c, cls: str, aid: str, lat: float, t: datetime = T0, rev: int = 1):
    key = f"{cls}.{aid}.position"
    dp = {"schema": "onemind.datapoint/v1", "nats_subject": f"onemind.asset.{key}", "time": t.isoformat(),
          "quality": "live", "source": {"kind": "node", "id": "n1"}, "position": {"lat": lat, "lon": -74.0, "accuracy_m": 3.0}}
    assert c.gw.assets.ingest(key, rev, dp) is not None


def connect_body(server, **over):
    return {"host": "127.0.0.1", "port": server.port, "server_ca_pem": pem(server.ca), "share": ["machine.m1"],
            "share_box": True, "callsign": "HOME", "interval_s": 5, **over}


# ---- the full path -------------------------------------------------------------------------------------------------
def test_nothing_connects_before_the_owner_approves_then_positions_go_out_and_markers_come_in(web, tmp_path):
    cert = web.post("/v1/tak/bridge/certificate", headers=OWNER, json={"source": "box_ca"})
    assert cert.status_code == 200, cert.text
    assert cert.json()["source"] == "box_ca" and "CN=onemind-" in cert.json()["subject"]
    server = FakeTakServer(tmp_path, web.tak.box_ca.ca_pem().decode(),
                           [pli("ANDROID-589520ccfcd20f01", "a-f-G-U-C", 38.8977),
                            pli("task-1", "t-k-d", 38.9), pli("onemind-other-machine-x", "a-f-G-E", 38.7),
                            b"<event version='2.0'><junk/></event>"])
    try:
        give_position(web, "machine", "m1", 40.7)
        r = web.put("/v1/tak/bridge", headers=OWNER, json=connect_body(server))
        assert r.status_code == 202, r.text
        a = r.json()
        assert a["type"] == "tak.bridge.connect" and a["state"] == "awaiting_approval"
        assert "Everyone on that server sees the positions of: this box, machine.m1" in a["params"]["summary"]
        time.sleep(0.3)
        assert server.connections == 0 and web.get("/v1/tak/bridge", headers=OWNER).json()["state"] == "off"

        done = owner_approve(web, a["id"], headers=OWNER_BOUND)
        assert done.status_code == 200, done.text
        assert wait_for(lambda: b'uid="onemind-' in server.got), server.got
        assert server.peer_cn.startswith("onemind-")
        ev = cot.decode(server.got.split(b"</event>")[0] + b"</event>")
        assert (ev.type, ev.how, ev.callsign, ev.lat) == ("a-f-G-E", "m-g", "machine m1", 40.7)
        assert b"a-f-G-I" not in server.got  # share_box, but the box has no GNSS fix: nothing invented

        assert wait_for(lambda: web.get("/v1/tak/markers", headers=OWNER).json()["markers"])
        (m,) = web.get("/v1/tak/markers", headers=OWNER).json()["markers"]
        assert (m["uid"], m["callsign"], m["asset"], m["group"]) == ("ANDROID-589520ccfcd20f01", "HAWK",
                                                                    "tak.ANDROID-589520ccfcd20f01", "Cyan")
        # The marker arrives before the tasking and both rejected frames. Wait for the last rejection.
        v = {}

        def batch_processed():
            nonlocal v
            v = web.get("/v1/tak/bridge", headers=OWNER).json()
            return v["counters"]["refused"] >= 2

        assert wait_for(batch_processed), v
        assert v["enabled"] is True and v["state"] == "connected" and v["markers"] == 1
        assert v["counters"]["tasking_ignored"] == 1  # never acted on
        assert v["counters"]["refused"] == 2           # the echo of a OneMind uid and the broken event
        assert v["counters"]["sent"] >= 1 and v["server"]["host"] == "127.0.0.1"

        off = web.delete("/v1/tak/bridge", headers=OWNER)
        assert off.status_code == 200 and off.json()["enabled"] is False and off.json()["state"] == "off"
        audit = (web.gw.settings.audit_path).read_text()
        assert "tak.bridge.started" in audit and "tak.bridge.stopped" in audit and "tak.cert.saved" in audit
    finally:
        server.close()


def test_an_approved_link_comes_back_after_a_restart_and_off_stays_off(settings, clock, executor, tmp_path, monkeypatch):
    monkeypatch.setenv(ADDR_ENV, "127.0.0.1:9")
    app = create_app(settings, clock=clock, executor=executor)
    with TestClient(app) as c:
        c.post("/v1/tak/bridge/certificate", headers=OWNER, json={"source": "box_ca"})
        server = FakeTakServer(tmp_path, app.state.tak.box_ca.ca_pem().decode(), [])
        r = c.put("/v1/tak/bridge", headers=OWNER, json=connect_body(server, share=[], share_box=False))
        assert owner_approve(c, r.json()["id"]).status_code == 200
        assert wait_for(lambda: server.connections == 1)
    app.state.tak.shutdown()
    app2 = create_app(settings, clock=clock, executor=executor)
    with TestClient(app2) as c2:
        assert wait_for(lambda: server.connections == 2)  # the owner's approval still holds
        c2.delete("/v1/tak/bridge", headers=OWNER)
    app2.state.tak.shutdown()
    app3 = create_app(settings, clock=clock, executor=executor)
    with TestClient(app3) as c3:
        time.sleep(0.5)
        assert server.connections == 2 and c3.get("/v1/tak/bridge", headers=OWNER).json()["enabled"] is False
    server.close()


# ---- who may do what ---------------------------------------------------------------------------------------------
def test_only_the_owner_reads_or_asks_and_an_agent_never_can(web):
    body = {"host": "tak.example.org", "server_ca_pem": "x"}
    for who in (ADULT, AGENT):
        assert web.get("/v1/tak/bridge", headers=who).status_code == 403
        assert web.put("/v1/tak/bridge", headers=who, json=body).status_code == 403
        assert web.delete("/v1/tak/bridge", headers=who).status_code == 403
        assert web.post("/v1/tak/bridge/certificate", headers=who, json={"source": "box_ca"}).status_code == 403
    assert web.get("/v1/tak/markers", headers=ADULT).status_code == 200
    # An agent cannot file the type through the generic queue either: owners only.
    r = web.post("/v1/actions", headers=AGENT, json={"type": "tak.bridge.connect", "params": {},
                                                    "idempotency_key": "k", "expires_at": "2026-11-12T22:00:00Z"})
    assert r.status_code in (403, 422)
    assert web.get("/v1/actions", headers=OWNER).json() == []


def test_people_and_tak_markers_are_never_shared_and_a_cert_comes_first(web, tmp_path):
    _, ca = make_ca("Some TAK CA")
    body = {"host": "tak.example.org", "server_ca_pem": pem(ca)}
    r = web.put("/v1/tak/bridge", headers=OWNER, json=body)
    assert r.status_code == 409 and r.json()["reason"] == "no_client_cert"
    web.post("/v1/tak/bridge/certificate", headers=OWNER, json={"source": "box_ca"})
    for ref, reason in (("person.alex", "person_not_shareable"), ("phone.p1", "person_not_shareable"),
                        ("tak.ANDROID-1", "echo_not_shareable"), ("machine", "bad_share")):
        r = web.put("/v1/tak/bridge", headers=OWNER, json={**body, "share": [ref]})
        assert r.status_code == 422 and r.json()["reason"] == reason, (ref, r.text)
    leaf_key = ec.generate_private_key(ec.SECP256R1())
    ca_key, ca2 = make_ca("Another CA")
    leaf = sign(ca_key, ca2, leaf_key.public_key(), x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "srv")]))
    r = web.put("/v1/tak/bridge", headers=OWNER, json={**body, "server_ca_pem": pem(leaf)})
    assert r.status_code == 422 and r.json()["reason"] == "bad_ca"  # the server's own cert, not its CA
    for bad in ("bad host!", "-x.example"):
        assert web.put("/v1/tak/bridge", headers=OWNER, json={**body, "host": bad}).status_code == 422
    assert web.get("/v1/actions", headers=OWNER).json() == []


def test_a_new_certificate_after_the_request_makes_the_approval_stale(web, tmp_path):
    _, ca = make_ca("Some TAK CA")
    web.post("/v1/tak/bridge/certificate", headers=OWNER, json={"source": "box_ca"})
    r = web.put("/v1/tak/bridge", headers=OWNER, json={"host": "tak.example.org", "server_ca_pem": pem(ca)})
    web.post("/v1/tak/bridge/certificate", headers=OWNER, json={"source": "box_ca"})
    done = owner_approve(web, r.json()["id"])
    assert done.status_code == 409, done.text
    assert web.get("/v1/tak/bridge", headers=OWNER).json()["enabled"] is False


def test_people_are_dropped_at_send_time_too(web):
    """Defence in depth: a stored config that somehow lists a person (an older row, a hand edit) still sends nothing."""
    give_position(web, "person", "alex", 40.7)
    give_position(web, "machine", "m1", 40.8)
    give_position(web, "machine", "old", 40.9, t=T0 - timedelta(minutes=5))
    sent = web.tak.positions({"share": ["person.alex", "tak.x", "machine.m1", "machine.old"], "share_box": False})
    assert [p.id for p in sent] == ["machine-m1"]


# ---- certificates ------------------------------------------------------------------------------------------------
def test_a_p12_from_a_tak_admin_is_imported_and_a_wrong_password_is_refused(web):
    ca_key, ca = make_ca("TAK Admin CA")
    key = ec.generate_private_key(ec.SECP256R1())
    cert = sign(ca_key, ca, key.public_key(), x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "onemind-box")]))
    blob = pkcs12.serialize_key_and_certificates(b"onemind-box", key, cert, [ca],
                                                 serialization.BestAvailableEncryption(b"atakatak"))
    b64 = base64.b64encode(blob).decode()
    bad = web.post("/v1/tak/bridge/certificate", headers=OWNER, json={"source": "p12", "p12_base64": b64, "password": "nope"})
    assert bad.status_code == 422 and bad.json()["reason"] == "bad_p12"
    ok = web.post("/v1/tak/bridge/certificate", headers=OWNER, json={"source": "p12", "p12_base64": b64, "password": "atakatak"})
    assert ok.status_code == 200 and ok.json()["subject"] == "CN=onemind-box" and ok.json()["source"] == "p12"
    key_file = web.tak.store.key_path
    assert oct(key_file.stat().st_mode & 0o777) == "0o600" and oct(key_file.parent.stat().st_mode & 0o777) == "0o700"


CONFIG_XML = (b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><ns2:certificateConfig xmlns:ns2="com.bbn.marti.config">'
              b'<nameEntries><nameEntry name="O" value="TAK"/><nameEntry name="OU" value="TAK"/></nameEntries>'
              b'<validityDays>30</validityDays></ns2:certificateConfig>')


def enrollment_server(ca_key, ca, *, user="zeus", password="s3cret", bare=True):
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        auth = request.headers.get("authorization", "")
        if auth != "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode():
            return httpx.Response(401)
        if request.url.path == "/Marti/api/tls/config":
            return httpx.Response(200, content=CONFIG_XML)
        assert request.url.path == "/Marti/api/tls/signClient/v2"
        seen["params"] = dict(request.url.params)
        csr = x509.load_pem_x509_csr(request.content)
        seen["subject"] = csr.subject.rfc4514_string()
        signed = sign(ca_key, ca, csr.public_key(), csr.subject)

        def out(c):
            der = c.public_bytes(serialization.Encoding.DER)
            return base64.b64encode(der).decode() if bare else pem(c)
        return httpx.Response(200, json={"signedCert": out(signed), "ca0": out(ca)})

    return httpx.MockTransport(handler), seen


@pytest.mark.parametrize("bare", [True, False])
def test_enrollment_follows_the_tak_server_api(bare):
    ca_key, ca = make_ca("TAK CA")
    transport, seen = enrollment_server(ca_key, ca, bare=bare)
    key, cert, chain = enroll.enroll("tak.example.org", 8446, "zeus", "s3cret", [ca], True, "onemind-home", "OneMind OS",
                                     transport=transport)
    assert seen["subject"] == "CN=zeus,OU=TAK,O=TAK"  # CN = the user name, plus the server's required parts
    assert seen["params"] == {"clientUid": "onemind-home", "version": "OneMind OS"}
    assert cert.subject.rfc4514_string() == "CN=zeus,OU=TAK,O=TAK" and chain == [ca]
    with pytest.raises(enroll.CertError) as e:
        enroll.enroll("tak.example.org", 8446, "zeus", "wrong", [ca], True, "u", "v", transport=transport)
    assert e.value.reason == "enroll_refused"


def test_enrollment_waits_for_approval_and_never_stores_the_password(web, monkeypatch):
    ca_key, ca = make_ca("TAK CA")
    transport, seen = enrollment_server(ca_key, ca)
    real = enroll.enroll
    monkeypatch.setattr(enroll, "enroll", lambda *a, **k: real(*a, **k, transport=transport))
    r = web.post("/v1/tak/bridge/enroll", headers=OWNER, json={"host": "tak.example.org", "username": "zeus",
                                                              "password": "s3cret", "server_ca_pem": pem(ca)})
    assert r.status_code == 202, r.text
    assert "s3cret" not in json.dumps(r.json()) and not seen  # nothing sent before approval
    assert "s3cret" not in web.gw.settings.audit_path.read_text()
    done = owner_approve(web, r.json()["id"])
    assert done.status_code == 200, done.text
    assert wait_for(lambda: web.get(f"/v1/actions/{r.json()['id']}", headers=OWNER).json()["state"] == "succeeded")
    assert web.get("/v1/tak/bridge", headers=OWNER).json()["client_cert"]["source"] == "enroll"
    assert web.tak._held == {}
    for path in web.tak.store.dir.iterdir():
        assert b"s3cret" not in path.read_bytes()


def test_a_denied_enrollment_drops_the_password(web):
    _, ca = make_ca("TAK CA")
    r = web.post("/v1/tak/bridge/enroll", headers=OWNER, json={"host": "tak.example.org", "username": "zeus",
                                                              "password": "s3cret", "server_ca_pem": pem(ca)})
    assert len(web.tak._held) == 1
    web.post(f"/v1/actions/{r.json()['id']}/deny", headers=OWNER_BOUND, json={"reason": "not now"})
    assert web.tak._held == {}


def test_the_box_ca_client_certificate_is_for_clients_only_and_inside_the_name_constraints(tmp_path):
    from cryptography.x509.oid import ExtendedKeyUsageOID

    from onemind_core.ca import BoxCA

    ca = BoxCA(tmp_path / "tls", "home")
    key, cert = ca.issue_client("onemind-home", "tak.home.local")
    eku = cert.extensions.get_extension_for_class(x509.ExtendedKeyUsage).value
    assert list(eku) == [ExtendedKeyUsageOID.CLIENT_AUTH]
    assert cert.subject.rfc4514_string() == "CN=onemind-home"
    assert cert.public_key().public_numbers() == key.public_key().public_numbers()
    with pytest.raises(ValueError, match="name constraints"):
        ca.issue_client("onemind-home", "tak.example.org")
    assert not list((tmp_path / "tls").glob("*onemind-home*"))  # the key is handed back, never written by the CA
