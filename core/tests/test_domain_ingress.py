# SPDX-License-Identifier: Apache-2.0
"""NET-DOM-01 on a real TLS listener with disposable keys and an isolated upstream."""

from __future__ import annotations

import http.client
import json
import socket
import ssl
import threading
import time
from contextlib import closing
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
import uvicorn
import yaml
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID
from fastapi.testclient import TestClient
from websockets.exceptions import ConnectionClosedError
from websockets.sync.client import connect as ws_connect

from conftest import ADULT, OWNER, make_client
from onemind_core.domain_tls import DomainCertificates
from onemind_core.domains import DomainSettings
from onemind_core.netconf import NetSettings
from onemind_core.serve import configure_live_box_tls, configure_public_domains, https_cert, pinned_path_app
from test_domains import FakeDns, verified
from test_proxy import upstream_port  # noqa: F401 (pytest fixture)

HOST = "whoami.example.org"


def certificate(directory, *, san=HOST, starts=None, expires=None):
    directory.mkdir(exist_ok=True)
    key = ec.generate_private_key(ec.SECP256R1())
    now = datetime.now(UTC)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, HOST)])
    leaf = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(starts or now - timedelta(days=90))
            .not_valid_after(expires or now + timedelta(days=2))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName(san)]), critical=False)
            .sign(key, hashes.SHA256()))
    cert, secret = directory / f"{HOST}.crt", directory / f"{HOST}.key"
    cert.write_bytes(leaf.public_bytes(serialization.Encoding.PEM))
    secret.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                        serialization.NoEncryption()))
    secret.chmod(0o600)
    return cert, secret


def test_certificate_requires_an_exact_live_san_and_safe_file(tmp_path):
    certs = DomainCertificates(tmp_path, lambda: datetime.now(UTC))
    cert, secret = certificate(tmp_path)
    assert certs.context(HOST) is not None
    secret.chmod(0o644)
    assert certs.context(HOST) is None
    certificate(tmp_path, san="*.example.org")
    assert certs.context(HOST) is None
    certificate(tmp_path, expires=datetime.now(UTC) - timedelta(days=1))
    assert certs.context(HOST) is None
    certificate(tmp_path)
    elsewhere = tmp_path / "outside.crt"
    cert.rename(elsewhere)
    cert.symlink_to(elsewhere)
    assert certs.context(HOST) is None
    assert certs.context("../whoami.example.org") is None


def test_approved_ingress_selects_tls_and_keeps_proxy_boundaries(settings, clock, tmp_path, upstream_port):  # noqa: F811
    cert, _ = certificate(tmp_path / "public-certs")
    hostname_file = tmp_path / "hostname"
    hostname_file.write_text("renamed-box")
    net = NetSettings(tls=True, tls_dir=tmp_path / "tls", hostname_file=hostname_file, path_routes=True)
    domains = DomainSettings(enabled=True, cert_dir=cert.parent)
    settings = replace(settings, public_url="https://box.example.net", agent_url="https://agent.example.net",
                       sections={**settings.sections, "domains": domains, "net": net})
    manifest_path = settings.apps_dir / "whoami" / "onemind.app.yaml"
    manifest = yaml.safe_load(manifest_path.read_text())
    manifest["spec"]["web"] = {"port": upstream_port, "access": "owner"}
    manifest_path.write_text(yaml.safe_dump(manifest))
    dns = FakeDns()

    with make_client(settings, clock) as c, socket.socket() as listener:
        svc = c.app.state.domains
        svc.resolver = dns
        c.app.state.repo.set_app_state("whoami", "installed", clock.now)
        c.app.state.app_proxy.resolve_service = lambda *_: "127.0.0.1"
        verified(c, dns)
        request = c.post("/v1/domains/example.org/hosts", headers=OWNER, json={"app_id": "whoami"})
        assert request.status_code == 201 and request.json()["public"] is False
        approve_path = f"/v1/domains/hosts/{HOST}/approve"
        certfile, keyfile = https_cert(settings, net)
        config = uvicorn.Config(c.app, lifespan="off", ssl_certfile=certfile, ssl_keyfile=keyfile, proxy_headers=False)
        configure_public_domains(config, svc)
        configure_live_box_tls(config, c.app.state.fabric)
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        server = uvicorn.Server(config)
        worker = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        worker.start()

        anchors = cert.read_text() + (net.tls_dir / "ca.crt").read_text()
        context = ssl.create_default_context(cadata=anchors)

        def connect(name, tls_context=context):
            raw = socket.create_connection(("127.0.0.1", port), timeout=2)
            try:
                tls = tls_context.wrap_socket(raw, server_hostname=name)
            except BaseException:
                raw.close()
                raise
            connection = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
            connection.sock = tls
            return connection

        def get(connection, host=HOST, headers=None, path="/echo"):
            connection.request("GET", path, headers={"Host": host, **(headers or {})})
            response = connection.getresponse()
            return response.status, response.read()

        try:
            deadline = time.monotonic() + 5
            while not server.started and worker.is_alive() and time.monotonic() < deadline:
                time.sleep(0.02)
            assert server.started
            with pytest.raises(ssl.SSLError):
                connect(HOST)
            proof = dns.records.pop("_onemind-challenge.example.org")
            assert c.post("/v1/domains/example.org/check", headers=OWNER).json()["proof_found"] is False
            assert c.post(approve_path, headers=OWNER, json={"confirm": HOST}).json()["reason"] == "domain_unverified"
            dns.records["_onemind-challenge.example.org"] = proof
            assert c.post("/v1/domains/example.org/check", headers=OWNER).json()["proof_found"] is True
            approved = c.post(approve_path, headers=OWNER, json={"confirm": HOST})
            assert approved.status_code == 200 and approved.json()["public"] is False
            with pytest.raises(ssl.SSLError):
                connect(HOST)  # an approved name cannot override the app's private exposure
            c.app.state.appstore.repo.set_exposure("whoami", "public", None, clock.now)
            assert c.get("/v1/domains", headers=OWNER).json()["domains"][0]["hosts"][0]["public"] is True
            onion = TestClient(pinned_path_app(c.app, "tor"), base_url="http://fixture.onion")
            assert onion.get("/apps/whoami/echo", headers=OWNER).status_code == 200
            with closing(connect(HOST)) as connection:
                assert get(connection)[0] == 401
                assert get(connection, headers=ADULT)[0] == 403
                assert get(connection, host="onemind.local", headers=OWNER, path="/healthz")[0] == 404
                connection.request("POST", "/v1/auth/app-session", headers={"Host": HOST, **OWNER})
                session = connection.getresponse()
                assert session.status == 204
                cookie = session.getheader("Set-Cookie")
                assert "HttpOnly" in cookie and "Secure" in cookie and "Domain=" not in cookie
                session.read()
                status, body = get(connection, headers={"Cookie": cookie.split(";", 1)[0]})
                assert status == 200
                seen = json.loads(body)["headers"]
                assert seen["x-forwarded-host"] == HOST and "authorization" not in seen and "cookie" not in seen
                with ws_connect(f"wss://{HOST}/ws", sock=socket.create_connection(("127.0.0.1", port), timeout=2),
                                ssl=context, additional_headers=OWNER, proxy=None) as websocket:
                    assert json.loads(websocket.recv(timeout=2))["principal"] == "person:owner"
                    assert c.delete(f"/v1/domains/hosts/{HOST}", headers=OWNER).status_code == 204
                    assert get(connection, headers=OWNER)[0] == 404
                    with pytest.raises(ConnectionClosedError) as closed:
                        websocket.recv(timeout=3)
                    assert closed.value.rcvd.code == 1008
            with pytest.raises(ssl.SSLError):
                connect(HOST)
            with closing(connect("onemind.local")) as local:
                assert get(local, host=HOST, headers=OWNER)[0] == 404
                assert get(local, host="onemind.local", path="/healthz")[0] == 200
            for local_name in ("renamed-box.local", "hub.onemind.internal"):
                with closing(connect(local_name)) as local:
                    assert get(local, host=local_name, path="/healthz")[0] == 200
            # Explicit gateway URLs keep using the default box context. A separately provisioned
            # certificate at their existing external edge is responsible for those names.
            box_context = ssl.create_default_context(cadata=anchors)
            box_context.check_hostname = False
            for alias in ("box.example.net", "agent.example.net"):
                with closing(connect(alias, box_context)) as local:
                    assert ("DNS", "onemind.local") in local.sock.getpeercert()["subjectAltName"]
                    assert get(local, host=alias, path="/healthz")[0] == 200
            with pytest.raises(ssl.SSLError):
                connect("unregistered.example.net", box_context)
        finally:
            server.should_exit = True
            worker.join(5)
            assert not worker.is_alive()
