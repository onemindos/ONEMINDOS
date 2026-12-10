# SPDX-License-Identifier: Apache-2.0
"""#1719 (live bug): two boxes on one LAN. Each box has its own name (onemind-<id>, set at first boot by
`onemindd host apply-hostname --seed`), and its pairing QR and HTTPS certificate name that box and its LAN
address, never the shared onemind.local, which answers from whichever box claimed it first."""

from __future__ import annotations

import asyncio
import ipaddress
import ssl
import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import uvicorn
from cryptography import x509
from cryptography.x509 import verification

from conftest import OWNER, make_client
from onemind_core import ca as ca_mod
from onemind_core import netconf, serve
from onemind_core.ca import BoxCA
from onemind_core.fabric import parse_join_qr
from onemind_core.netconf import FabricSettings, NetSettings, physical_lan_addrs
from onemind_core.serve import https_cert

BOXES = (("onemind-7k2m9q", "192.168.1.20"), ("onemind-3vx8hd", "192.168.1.21"))

RENEWED_IP = "192.168.1.99"
OTHER_SUBNET_IP = "10.0.0.5"


@pytest.fixture(autouse=True)
def no_kernel_route(monkeypatch):
    """Use the fixture LAN interfaces and prefixes in place of the test host network."""
    monkeypatch.setattr(netconf, "route_lan_addr", lambda destination=None: destination)
    monkeypatch.setattr(netconf, "physical_lan_addrs", lambda: ())
    monkeypatch.setattr(ca_mod, "interface_prefixes", lambda: {})


def box_settings(settings, tmp_path, name: str, ip: str):
    d = tmp_path / name
    d.mkdir()
    net = NetSettings(box_name=name, lan_addr=ip, tls=True, tls_dir=d / "tls", hostname_file=d / "hostname")
    fab = FabricSettings(hub_url=f"https://{name}.local", screen_pairing_file=d / "phone.json")
    return replace(settings, audit_path=d / "audit.jsonl", db_url=f"sqlite:///{d / 'onemind.db'}",
                   sections={**settings.sections, "net": net, "fabric": fab}), net


def sans(cert_path):
    cert = x509.load_pem_x509_certificates(cert_path.read_bytes())[0]
    san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    return set(san.get_values_for_type(x509.DNSName)), {str(i) for i in san.get_values_for_type(x509.IPAddress)}


def verifies_for(cert_path, ca_pem: bytes, subject, when) -> bool:
    pems = x509.load_pem_x509_certificates(cert_path.read_bytes())
    store = verification.Store([x509.load_pem_x509_certificate(ca_pem)])
    try:
        verification.PolicyBuilder().store(store).time(when).build_server_verifier(subject).verify(pems[0], pems[1:])
    except verification.VerificationError:
        return False
    return True


def start_box(settings, clock, tmp_path, name, ip):
    s, net = box_settings(settings, tmp_path, name, ip)
    cert, _key = https_cert(s, net)  # what the gateway does as it starts its HTTPS listener
    return s, net, Path(cert)


def test_two_boxes_pair_each_to_itself(settings, clock, tmp_path):
    seen = []
    for name, ip in BOXES:
        s, net, cert_path = start_box(settings, clock, tmp_path, name, ip)
        dns, ips = sans(cert_path)
        # The certificate names this box and its LAN address, so the phone and the desktop app can dial either.
        assert f"{name}.local" in dns and ip in ips, (dns, ips)
        ca_pem = (net.tls_dir / "ca.crt").read_bytes()
        when = datetime.now(UTC) + timedelta(days=1)  # https_cert, like the gateway, issues on the real clock
        assert verifies_for(cert_path, ca_pem, verification.DNSName(f"{name}.local"), when)
        assert verifies_for(cert_path, ca_pem, verification.IPAddress(ipaddress.ip_address(ip)), when)
        with make_client(s, clock) as c:
            out = c.post("/v1/fabric/join-tickets", json={"role": "phone"}, headers=OWNER)
            assert out.status_code == 201, out.text
            qr = parse_join_qr(out.json()["qr_payload_v2"])
            fp = c.get("/v1/tls", headers=OWNER).json()["ca_sha256"]
        # Box 2's QR names box 2 and its address, and pins box 2's CA: nothing in it points at box 1.
        assert qr.hub == f"https://{ip}" and qr.mdns == f"{name}.local" and qr.ca == fp
        assert "onemind.local" not in (qr.hub, qr.alt, qr.mdns)
        seen.append((qr.hub, qr.mdns, qr.ca))
    assert len({h for h, _, _ in seen}) == 2 and len({m for _, m, _ in seen}) == 2 and len({f for _, _, f in seen}) == 2


def test_the_box_screen_qr_names_this_box(settings, clock, tmp_path):
    """The QR on the box's own monitor used to say https://onemind.local on every box."""
    name, ip = BOXES[1]
    s, net, _ = start_box(settings, clock, tmp_path, name, ip)
    path = tmp_path / name / "phone.json"
    with make_client(s, clock, peer=("127.0.0.1", 50000)) as local:
        assert local.post("http://127.0.0.1:8080/v1/fabric/phone-pairings/display", headers=OWNER).status_code == 200
        qr = parse_join_qr(json.loads(path.read_text())["payload"])
    assert qr.kind == "phone" and qr.hub == f"https://{ip}" and qr.mdns == f"{name}.local"


def test_machine_joins_keep_the_hub_name(settings, clock, tmp_path):
    """Workers keep the box's own (now unique) name as hub: they remember it after the join, and a LAN address
    can change. The mdns field names the same box."""
    name, ip = BOXES[0]
    s, _, _ = start_box(settings, clock, tmp_path, name, ip)
    with make_client(s, clock) as c:
        out = c.post("/v1/fabric/join-tickets", json={"role": "worker"}, headers=OWNER).json()
    qr = parse_join_qr(out["qr_payload_v2"])
    assert qr.hub == f"https://{name}.local" and qr.mdns == f"{name}.local"


def test_an_address_the_certificate_does_not_name_is_never_put_in_the_qr(settings, clock, tmp_path):
    """The LAN address moved after the gateway started (DHCP): the served certificate does not name the new one,
    so the QR's hub stays the box's .local name instead of an address the phone would refuse."""
    name, ip = BOXES[0]
    s, _, _ = start_box(settings, clock, tmp_path, name, ip)
    moved = replace(s.sections["net"], lan_addr=RENEWED_IP)
    s = replace(s, sections={**s.sections, "net": moved})
    with make_client(s, clock) as c:
        out = c.post("/v1/fabric/join-tickets", json={"role": "phone"}, headers=OWNER).json()
    qr = parse_join_qr(out["qr_payload_v2"])
    assert qr.hub == f"https://{name}.local" and qr.mdns == f"{name}.local"


def test_a_box_that_moved_to_another_network_pairs_by_name(settings, clock, tmp_path):
    """Founder 2026-12-06: the box CA permits only the subnet the box was on when the CA was made. The box restarts
    on another network (10.0.0.5): the CA is not widened, its certificate leaves the new address out, and the join
    QR offers the box's name; the certificate still verifies for that name."""
    name, ip = BOXES[0]
    s, net, _ = start_box(settings, clock, tmp_path, name, ip)
    ca_pem = (net.tls_dir / "ca.crt").read_bytes()
    nc = x509.load_pem_x509_certificate(ca_pem).extensions.get_extension_for_class(x509.NameConstraints).value
    assert sorted(str(t.value) for t in nc.permitted_subtrees if isinstance(t, x509.IPAddress)) == [
        "100.64.0.0/10", "192.168.1.0/24", "fd7a:115c:a1e0::/48"]
    moved = replace(net, lan_addr=OTHER_SUBNET_IP)
    s = replace(s, sections={**s.sections, "net": moved})
    cert, _ = https_cert(s, moved)  # the gateway restarts on the new network
    assert sans(Path(cert))[1] == set()
    assert (moved.tls_dir / "ca.crt").read_bytes() == ca_pem  # same CA, never widened
    when = datetime.now(UTC) + timedelta(days=1)
    assert verifies_for(Path(cert), ca_pem, verification.DNSName(f"{name}.local"), when)
    with make_client(s, clock) as c:
        out = c.post("/v1/fabric/join-tickets", json={"role": "phone"}, headers=OWNER).json()
    qr = parse_join_qr(out["qr_payload_v2"])
    assert qr.hub == f"https://{name}.local" and qr.mdns == f"{name}.local"


def test_a_box_whose_ca_predates_lan_addresses_keeps_working(settings, clock, tmp_path, monkeypatch):
    """A CA made before #1719 permits only the mesh ranges (its name constraints are fixed for its life), so its
    certificate cannot carry a LAN address: the certificate is issued without it and the QR uses the name."""
    name, ip = BOXES[0]
    s, net = box_settings(settings, tmp_path, name, ip)
    with monkeypatch.context() as m:
        m.setattr(ca_mod, "LAN_NETS", ())
        BoxCA(net.tls_dir, name).ensure()
    cert_path, _ = https_cert(s, net)
    dns, ips = sans(Path(cert_path))
    assert f"{name}.local" in dns and ips == set()
    with make_client(s, clock) as c:
        out = c.post("/v1/fabric/join-tickets", json={"role": "phone"}, headers=OWNER).json()
    qr = parse_join_qr(out["qr_payload_v2"])
    assert qr.hub == f"https://{name}.local" and qr.mdns == f"{name}.local"


def test_the_https_certificate_follows_the_lan_address(settings, clock, tmp_path):
    """Re-issued when the address set changes (checked as the gateway starts), kept as it is otherwise; a caller
    that does not know the addresses (the CA download, the starting page) keeps the ones the certificate has."""
    name, ip = BOXES[0]
    s, net = box_settings(settings, tmp_path, name, ip)
    box = BoxCA(net.tls_dir, name)
    first = box.ensure_https_cert(lan_ips=[ip])
    serial = x509.load_pem_x509_certificates(first.cert_path.read_bytes())[0].serial_number
    assert box.ensure_https_cert().cert_path == first.cert_path
    assert x509.load_pem_x509_certificates(first.cert_path.read_bytes())[0].serial_number == serial
    assert box.https_ips() == (ip,)
    box.ensure_https_cert(lan_ips=[RENEWED_IP])
    assert sans(first.cert_path)[1] == {RENEWED_IP} and box.https_ips() == (RENEWED_IP,)
    # Public and documentation addresses are never put in a LAN certificate.
    box.ensure_https_cert(lan_ips=["203.0.113.7", RENEWED_IP])
    assert sans(first.cert_path)[1] == {RENEWED_IP}


def test_lan_addresses_are_the_setting_and_the_route_and_only_private(monkeypatch):
    monkeypatch.setattr(netconf, "route_lan_addr", lambda destination=None: destination or OTHER_SUBNET_IP)
    assert NetSettings(lan_addr="192.168.1.20").lan_addrs() == ("192.168.1.20", OTHER_SUBNET_IP)
    assert NetSettings(lan_addr=OTHER_SUBNET_IP).lan_addrs() == (OTHER_SUBNET_IP,)
    monkeypatch.setattr(netconf, "route_lan_addr", lambda destination=None: "203.0.113.7")
    assert NetSettings().lan_addrs() == ()


def test_no_default_route_discovers_physical_interfaces_only(tmp_path, monkeypatch):
    (tmp_path / "eth0" / "device").mkdir(parents=True)
    (tmp_path / "cni0").mkdir()
    monkeypatch.setattr(netconf, "interface_ipv4", {"eth0": RENEWED_IP}.__getitem__)
    assert physical_lan_addrs(tmp_path) == (RENEWED_IP,)


@pytest.mark.parametrize("isolated", [False, True])
def test_running_gateway_moves_its_certificate_and_pairing_qrs(settings, clock, tmp_path, monkeypatch, isolated):
    name, old = BOXES[0]
    new = BOXES[1][1]
    clock.now = datetime.now(UTC)
    lease = [old]
    monkeypatch.setattr(netconf, "route_lan_addr", lambda destination=None: None if isolated else lease[0])
    monkeypatch.setattr(netconf, "physical_lan_addrs", lambda: tuple(lease))
    monkeypatch.setattr(ca_mod, "interface_prefixes", lambda: {lease[0]: 24})
    s, net, _ = start_box(settings, clock, tmp_path, name, old)
    with make_client(s, clock, peer=("127.0.0.1", 50000)) as client:
        config = uvicorn.Config(client.app, lifespan="off", ssl_certfile=str(net.tls_dir / "https.crt"),
                                ssl_keyfile=str(net.tls_dir / "https.key"))
        config.load()
        fabric = client.app.state.phone_display.fabric

        def qr():
            reply = client.post("/v1/fabric/join-tickets", json={"role": "phone"}, headers=OWNER)
            return parse_join_qr(reply.json()["qr_payload_v2"])

        initial = qr()
        assert initial.hub == f"https://{old}"
        display = client.post("http://127.0.0.1:8080/v1/fabric/phone-pairings/display", headers=OWNER)
        assert display.status_code == 200
        screen = client.app.state.phone_display
        lease[0] = new
        assert qr().hub == f"https://{name}.local"
        serve.configure_live_box_tls(config, fabric)

        async def exercise_listener():
            async def accept(reader, writer):
                writer.close()
                await writer.wait_closed()

            listener = await asyncio.start_server(accept, "127.0.0.1", 0, ssl=config.ssl)
            port = listener.sockets[0].getsockname()[1]
            trust = ssl.create_default_context(cafile=str(net.tls_dir / "ca.crt"))

            async def handshake(host):
                _, writer = await asyncio.open_connection("127.0.0.1", port, ssl=trust, server_hostname=host)
                ips = {v for k, v in writer.get_extra_info("peercert")["subjectAltName"] if k == "IP Address"}
                writer.close()
                await writer.wait_closed()
                return ips

            async with listener:
                assert await handshake(old) == {old}
                with monkeypatch.context() as m:
                    def fail(*args, **kwargs):
                        raise OSError("simulated TLS context load failure")
                    m.setattr(uvicorn.config, "create_ssl_context", fail)
                    await config.callback_notify()
                assert await handshake(f"{name}.local") == {old}
                assert qr().hub == f"https://{name}.local"
                await config.callback_notify()
                assert await handshake(new) == {new}
                moved = qr()
                assert moved.hub == f"https://{new}" and moved.ca == initial.ca
                screen.tick()
                assert parse_join_qr(json.loads(screen.path.read_text())["payload"]).hub == moved.hub
                lease[0] = OTHER_SUBNET_IP
                await config.callback_notify()
                assert await handshake(f"{name}.local") == set()
                assert qr().hub == f"https://{name}.local"

        asyncio.run(exercise_listener())


def test_running_listener_serves_renewed_leaf_on_a_stable_lease(settings, clock, tmp_path):
    name, ip = BOXES[0]
    clock.now = datetime.now(UTC)
    s, net, cert_path = start_box(settings, clock, tmp_path, name, ip)
    initial = x509.load_pem_x509_certificate(cert_path.read_bytes())
    with make_client(s, clock) as client:
        config = uvicorn.Config(client.app, ssl_certfile=str(cert_path), ssl_keyfile=str(net.tls_dir / "https.key"))
        serve.configure_live_box_tls(config, client.app.state.fabric)

        async def exercise():
            await config.callback_notify()
            clock.now = initial.not_valid_after_utc - ca_mod.RENEW_BEFORE
            reply = client.get("/v1/tls", headers=OWNER)
            assert reply.status_code == 200
            renewed_until = datetime.fromisoformat(reply.json()["not_after"])
            assert renewed_until > initial.not_valid_after_utc
            await config.callback_notify()

            async def accept(reader, writer):
                writer.close()
                await writer.wait_closed()

            listener = await asyncio.start_server(accept, "127.0.0.1", 0, ssl=config.ssl)
            async with listener:
                # The test advances the gateway clock only. Inspect the presented leaf at the simulated time.
                inspect = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
                inspect.check_hostname = False
                inspect.verify_mode = ssl.CERT_NONE
                _, writer = await asyncio.open_connection("127.0.0.1", listener.sockets[0].getsockname()[1],
                                                          ssl=inspect, server_hostname=ip)
                try:
                    leaf = x509.load_der_x509_certificate(writer.get_extra_info("ssl_object").getpeercert(binary_form=True))
                    assert leaf.not_valid_after_utc == renewed_until
                    assert leaf.serial_number != initial.serial_number
                finally:
                    writer.close()
                    await writer.wait_closed()

        asyncio.run(exercise())
