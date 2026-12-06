# SPDX-License-Identifier: Apache-2.0
"""#1719 (live bug): two boxes on one LAN. Each box has its own name (onemind-<id>, set at first boot by
`onemindd host apply-hostname --seed`), and its pairing QR and HTTPS certificate name that box and its LAN
address, never the shared onemind.local, which answers from whichever box claimed it first."""

from __future__ import annotations

import ipaddress
import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.x509 import verification

from conftest import OWNER, make_client
from onemind_core import ca as ca_mod
from onemind_core import netconf
from onemind_core.ca import BoxCA
from onemind_core.fabric import parse_join_qr
from onemind_core.netconf import FabricSettings, NetSettings
from onemind_core.serve import https_cert

BOXES = (("onemind-7k2m9q", "192.168.1.20"), ("onemind-3vx8hd", "192.168.1.21"))


@pytest.fixture(autouse=True)
def no_kernel_route(monkeypatch):
    """The boxes' LAN addresses come from their settings here, not from this test machine's own routes or
    interfaces (each box's subnet is then the /24 around its address)."""
    monkeypatch.setattr(netconf, "route_lan_addr", lambda: None)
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
    moved = replace(s.sections["net"], lan_addr="192.168.1.99")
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
    moved = replace(net, lan_addr="10.0.0.5")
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
    box.ensure_https_cert(lan_ips=["192.168.1.99"])
    assert sans(first.cert_path)[1] == {"192.168.1.99"} and box.https_ips() == ("192.168.1.99",)
    # Public and documentation addresses are never put in a LAN certificate.
    box.ensure_https_cert(lan_ips=["203.0.113.7", "192.168.1.99"])
    assert sans(first.cert_path)[1] == {"192.168.1.99"}


def test_lan_addresses_are_the_setting_and_the_route_and_only_private(monkeypatch):
    monkeypatch.setattr(netconf, "route_lan_addr", lambda: "10.0.0.5")
    assert NetSettings(lan_addr="192.168.1.20").lan_addrs() == ("192.168.1.20", "10.0.0.5")
    assert NetSettings(lan_addr="10.0.0.5").lan_addrs() == ("10.0.0.5",)
    monkeypatch.setattr(netconf, "route_lan_addr", lambda: "203.0.113.7")
    assert NetSettings().lan_addrs() == ()
