# SPDX-License-Identifier: Apache-2.0
"""ca.py: the per-box CA is created once, constrained to the box's names, and keeps its key private."""

from __future__ import annotations

import ipaddress
import os
import stat
from datetime import UTC, datetime, timedelta

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509 import verification
from cryptography.x509.oid import NameOID

from onemind_core import ca as ca_mod
from onemind_core.ca import BoxCA


class Clock:
    def __init__(self):
        self.now = datetime(2026, 11, 12, 9, 0, tzinfo=UTC)

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture(autouse=True)
def no_host_interfaces(monkeypatch):
    """Subnet prefixes come from each test, never from this test machine's own interfaces."""
    monkeypatch.setattr(ca_mod, "interface_prefixes", lambda: {})


@pytest.fixture
def box(tmp_path, clock):
    return BoxCA(tmp_path / "tls", "box1", clock=clock)


def mode(path):
    return stat.S_IMODE(path.stat().st_mode)


def verify_chain(box: BoxCA, cert_path, hostname: str, when: datetime):
    pems = x509.load_pem_x509_certificates(cert_path.read_bytes())
    store = verification.Store([x509.load_pem_x509_certificate(box.ca_pem())])
    verifier = verification.PolicyBuilder().store(store).time(when).build_server_verifier(
        verification.DNSName(hostname))
    return verifier.verify(pems[0], pems[1:])


def test_created_once_with_private_key(box, tmp_path):
    cert = box.ensure()
    key_path, dir_ = tmp_path / "tls" / "ca.key", tmp_path / "tls"
    assert mode(key_path) == 0o600 and mode(dir_) == 0o700
    assert isinstance(cert.public_key(), ec.EllipticCurvePublicKey)
    assert cert.public_key().curve.name == "secp256r1"
    bc = cert.extensions.get_extension_for_class(x509.BasicConstraints)
    assert bc.critical and bc.value.ca and bc.value.path_length == 0
    assert (cert.not_valid_after_utc - cert.not_valid_before_utc) >= timedelta(days=3650)
    # a second instance (restart) loads the same CA, never a new one
    again = BoxCA(tmp_path / "tls", "box1").ensure()
    assert again.fingerprint(hashes.SHA256()) == cert.fingerprint(hashes.SHA256())


def test_name_constraints(box):
    nc = box.ensure().extensions.get_extension_for_class(x509.NameConstraints)
    assert nc.critical
    dns = sorted(n.value for n in nc.value.permitted_subtrees if isinstance(n, x509.DNSName))
    ips = sorted(str(n.value) for n in nc.value.permitted_subtrees if isinstance(n, x509.IPAddress))
    assert dns == ["box1.local", "onemind.internal", "onemind.local"]
    # A CA made without knowing the box's LAN address permits only the mesh ranges: never all private space
    # (founder 2026-12-06; #1719 had permitted every RFC 1918 range).
    assert ips == ["100.64.0.0/10", "fd7a:115c:a1e0::/48"]


def ca_ips(cert):
    nc = cert.extensions.get_extension_for_class(x509.NameConstraints).value
    return sorted(str(n.value) for n in nc.permitted_subtrees if isinstance(n, x509.IPAddress))


def test_a_ca_made_on_a_lan_permits_only_that_subnet(box):
    """Founder 2026-12-06: the box CA vouches for the box's own network, not every private range."""
    assert ca_ips(box.ensure(["192.168.1.20"])) == ["100.64.0.0/10", "192.168.1.0/24", "fd7a:115c:a1e0::/48"]
    assert box.issue("lan", ["box1.local"], ip_addresses=["192.168.1.77"]).dns_names == ("box1.local",)
    for other in ("10.0.0.5", "192.168.2.5", "172.16.0.9"):
        with pytest.raises(ValueError, match="address constraints"):
            box.issue("bad", ["box1.local"], ip_addresses=[other])
    assert box.lan_ips(["192.168.1.30", "10.0.0.5"]) == ("192.168.1.30",)
    assert box.lan_ips_outside(["192.168.1.30", "10.0.0.5", "203.0.113.7"]) == ("10.0.0.5",)


def test_the_constraint_holds_even_with_the_ca_key(box, tmp_path, clock):
    """The leak case for addresses: a certificate for a device on another private network, signed with the CA key
    itself, fails the name constraints in a verifier that trusts the CA."""
    import ipaddress
    box.ensure(["192.168.1.20"])
    ca_key = serialization.load_pem_private_key((tmp_path / "tls" / "ca.key").read_bytes(), None)
    ca_cert = x509.load_pem_x509_certificate(box.ca_pem())

    def signed_for(ip: str):
        key = ec.generate_private_key(ec.SECP256R1())
        return (
            x509.CertificateBuilder()
            .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "box1.local")]))
            .issuer_name(ca_cert.subject).public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(clock.now).not_valid_after(clock.now + timedelta(days=30))
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address(ip))]), critical=False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), critical=False)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
            .add_extension(x509.ExtendedKeyUsage([x509.oid.ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .sign(ca_key, hashes.SHA256())
        )

    store = verification.Store([ca_cert])
    when = clock.now + timedelta(days=1)

    def verify(ip):
        verification.PolicyBuilder().store(store).time(when).build_server_verifier(
            verification.IPAddress(ipaddress.ip_address(ip))).verify(signed_for(ip), [])

    verify("192.168.1.77")
    with pytest.raises(verification.VerificationError) as exc:
        verify("10.0.0.5")
    assert "constraint" in str(exc.value).lower()


def test_lan_subnets_use_the_interface_prefix_within_rfc1918():
    assert ca_mod.lan_subnets(["10.1.2.3"], {"10.1.2.3": 16}) == (ipaddress.ip_network("10.1.0.0/16"),)
    # Never wider than the private block the address sits in, and never anything public or IPv6.
    assert ca_mod.lan_subnets(["10.1.2.3"], {"10.1.2.3": 4}) == (ipaddress.ip_network("10.0.0.0/8"),)
    assert ca_mod.lan_subnets(["203.0.113.7", "fd00::1", "nope", "8.8.8.8"], {}) == ()
    # Unknown prefix: a /24; two addresses on one network give one subnet.
    assert ca_mod.lan_subnets(["192.168.1.20", "192.168.1.21"], {}) == (ipaddress.ip_network("192.168.1.0/24"),)


def test_interface_prefixes_reads_iproute2_json(monkeypatch):
    import subprocess
    out = ('[{"ifname":"lo","addr_info":[{"family":"inet","local":"127.0.0.1","prefixlen":8}]},'
           '{"ifname":"eth0","addr_info":[{"family":"inet","local":"192.168.1.20","prefixlen":23}]}]')
    calls = []

    def run(argv, **kw):
        calls.append(argv)
        return subprocess.CompletedProcess(argv, 0, stdout=out, stderr="")

    monkeypatch.undo()  # the real function, with a fake `ip`
    monkeypatch.setattr(ca_mod.shutil, "which", lambda name: "/usr/sbin/ip")
    monkeypatch.setattr(ca_mod.subprocess, "run", run)
    assert ca_mod.interface_prefixes() == {"127.0.0.1": 8, "192.168.1.20": 23}
    assert calls == [["/usr/sbin/ip", "-j", "-4", "addr", "show"]]
    monkeypatch.setattr(ca_mod.subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(OSError("no ip")))
    assert ca_mod.interface_prefixes() == {}


def test_a_box_that_moved_networks_is_served_by_name(box, clock, caplog):
    """The CA was made on 192.168.1.0/24; the box now has 10.0.0.5. The CA is not widened: the HTTPS certificate
    leaves the address out (the join QR then offers the name), still verifies for the box's name, and the gateway
    says why in its log."""
    box.ensure_https_cert(lan_ips=["192.168.1.20"])
    assert box.https_ips() == ("192.168.1.20",)
    with caplog.at_level("WARNING", logger="onemind_core.ca"):
        moved = box.ensure_https_cert(lan_ips=["10.0.0.5"])
    assert box.https_ips() == ()
    assert "10.0.0.5" in caplog.text and "outside the box CA" in caplog.text
    verify_chain(box, moved.cert_path, "box1.local", clock.now + timedelta(days=1))
    assert ca_ips(x509.load_pem_x509_certificate(box.ca_pem())) == [
        "100.64.0.0/10", "192.168.1.0/24", "fd7a:115c:a1e0::/48"]


def test_a_ca_from_before_the_narrowing_keeps_every_private_range(tmp_path, monkeypatch):
    """A CA made between #1719 and 2026-12-06 permits all of RFC 1918. Its constraints are fixed for its life, so it
    stays valid and keeps issuing for any private address; narrowing it takes a CA rotation."""
    tls = tmp_path / "tls"
    with monkeypatch.context() as m:
        m.setattr(ca_mod, "lan_subnets", lambda addrs, prefixes=None: ca_mod.LAN_NETS)
        BoxCA(tls, "box1").ensure()
    box = BoxCA(tls, "box1")
    assert box.ensure_https_cert(lan_ips=["10.0.0.5"]) and box.https_ips() == ("10.0.0.5",)


def test_installer_cli_seeds_the_ca_with_the_given_lan(tmp_path, capsys):
    assert ca_mod.main(["--dir", str(tmp_path / "tls"), "--box", "box1", "--lan-ip", "192.168.1.20"]) == 0
    box = BoxCA(tmp_path / "tls", "box1")
    assert capsys.readouterr().out.strip() == box.ca_fingerprint()
    assert ca_ips(box.ensure()) == ["100.64.0.0/10", "192.168.1.0/24", "fd7a:115c:a1e0::/48"]
    assert box.https_ips() == ("192.168.1.20",)


def test_export_is_certificate_only(box):
    pem, der = box.ca_pem(), box.ca_der()
    assert pem.startswith(b"-----BEGIN CERTIFICATE-----") and b"PRIVATE" not in pem
    assert x509.load_der_x509_certificate(der).fingerprint(hashes.SHA256()).hex() == box.ca_fingerprint()
    assert not any("key" in n and n.startswith(("ca_", "export")) for n in dir(box))


def test_gateway_and_wildcard_certs_verify(box, clock):
    gw = box.ensure_gateway_cert()
    wc = box.ensure_wildcard_cert()
    assert mode(gw.key_path) == 0o600 and mode(wc.key_path) == 0o600
    when = clock.now + timedelta(days=1)
    for host in ("onemind.local", "box1.local", "hub.onemind.internal", "control.onemind.internal"):
        verify_chain(box, gw.cert_path, host, when)
    for host in ("uptime-kuma.onemind.local", "whoami.box1.local", "notes.apps.onemind.internal"):
        verify_chain(box, wc.cert_path, host, when)
    with pytest.raises(verification.VerificationError):
        verify_chain(box, wc.cert_path, "example.com", when)


def test_the_https_certificate_is_named_after_its_own_box(box):
    """#1719: every box has its own name since first boot, so its certificate's main name (the subject CN, which
    browsers and `openssl x509 -subject` show) is <box>.local, not the shared onemind.local another box may hold.
    onemind.local stays among the names: the box still answers to it when it is the first box on the LAN."""
    https = box.ensure_https_cert()
    cert = x509.load_pem_x509_certificates(https.cert_path.read_bytes())[0]
    assert cert.subject.get_attributes_for_oid(NameOID.COMMON_NAME)[0].value == "box1.local"
    assert https.dns_names[0] == "box1.local" and "onemind.local" in https.dns_names
    gw = box.ensure_gateway_cert()
    assert gw.dns_names[0] == "box1.local"


def test_a_certificate_named_after_onemind_local_is_reissued_once(box):
    """A box set up before the fix has CN=onemind.local with the same names: the next start re-issues it once."""
    old = box.issue("https", ("onemind.local",) + tuple(n for n in box.https_names() if n != "onemind.local"))
    assert old.dns_names[0] == "onemind.local"
    new = box.ensure_https_cert()
    cert = x509.load_pem_x509_certificates(new.cert_path.read_bytes())[0]
    assert cert.subject.get_attributes_for_oid(NameOID.COMMON_NAME)[0].value == "box1.local"
    before = new.cert_path.read_bytes()
    assert box.ensure_https_cert().cert_path.read_bytes() == before      # and only once


def test_ca_cannot_vouch_for_other_sites(box, tmp_path, clock):
    """Even with the CA key (the leak case), a cert for another site fails the name constraints."""
    box.ensure()
    ca_key = serialization.load_pem_private_key((tmp_path / "tls" / "ca.key").read_bytes(), None)
    ca_cert = x509.load_pem_x509_certificate(box.ca_pem())
    key = ec.generate_private_key(ec.SECP256R1())
    rogue = (
        x509.CertificateBuilder()
        .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "bank.example")]))
        .issuer_name(ca_cert.subject).public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(clock.now).not_valid_after(clock.now + timedelta(days=30))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName("bank.example")]), critical=False)
        .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), critical=False)
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
        .add_extension(x509.ExtendedKeyUsage([x509.oid.ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
        .sign(ca_key, hashes.SHA256())
    )
    path = tmp_path / "rogue.crt"
    path.write_bytes(rogue.public_bytes(serialization.Encoding.PEM))
    with pytest.raises(verification.VerificationError) as exc:
        verify_chain(box, path, "bank.example", clock.now + timedelta(days=1))
    assert "constraint" in str(exc.value).lower()


def test_issue_refuses_names_outside_constraints(box):
    box.ensure(["192.168.1.5"])  # the box's own LAN, 192.168.1.0/24
    for names in (["example.com"], ["*.local"], ["onemind.local.example.com"], []):
        with pytest.raises(ValueError):
            box.issue("bad", names)
    with pytest.raises(ValueError):
        box.issue("bad", ["onemind.local"], ip_addresses=["192.0.2.10"])
    ok = box.issue("mesh", ["hub.onemind.internal"], ip_addresses=["100.64.0.1"])
    assert ok.dns_names == ("hub.onemind.internal",)
    for public in ("8.8.8.8", "203.0.113.7", "2001:db8::1", "fd00::1"):
        with pytest.raises(ValueError):
            box.issue("bad", ["onemind.local"], ip_addresses=[public])
    assert box.issue("lan", ["box1.local"], ip_addresses=["192.168.1.5"]).dns_names == ("box1.local",)
    with pytest.raises(ValueError):
        box.issue("bad", ["box1.local"], ip_addresses=["10.0.0.5"])


def test_renewal(box, clock):
    first = box.ensure_gateway_cert()
    serial = x509.load_pem_x509_certificate(first.cert_path.read_bytes()).serial_number
    assert box.ensure_gateway_cert().cert_path.read_bytes() == first.cert_path.read_bytes()  # fresh: kept
    clock.now += timedelta(days=340)  # inside the 30-day renewal window
    renewed = box.ensure_gateway_cert()
    assert x509.load_pem_x509_certificate(renewed.cert_path.read_bytes()).serial_number != serial
    assert renewed.not_after > first.not_after


def test_loose_key_permissions_refused(box, tmp_path):
    box.ensure()
    os.chmod(tmp_path / "tls" / "ca.key", 0o644)
    with pytest.raises(PermissionError):
        BoxCA(tmp_path / "tls", "box1").ensure()


def test_incomplete_ca_is_not_replaced(box, tmp_path):
    box.ensure()
    (tmp_path / "tls" / "ca.crt").unlink()
    with pytest.raises(RuntimeError):
        BoxCA(tmp_path / "tls", "box1").ensure()
    assert (tmp_path / "tls" / "ca.key").exists()


def test_box_name_validated(tmp_path):
    for bad in ("Box", "a.b", "-x", ""):
        with pytest.raises(ValueError):
            BoxCA(tmp_path, bad)
    assert ca_mod.LAN_DOMAIN == "onemind.local"
