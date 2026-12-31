# SPDX-License-Identifier: Apache-2.0
"""Per-box certificate authority (H-05; NETWORKING.md §9.4).

Mounted by routers/net.py (CORE-NET-8): the CA is created when something needs it (the mesh is
turned on, HTTPS, a join ticket, the CA download), never as a side effect of reading the mesh view.

The first time it is needed the box creates its own CA under the data dir (ECDSA P-256, 10 years) and issues
the server certificates the box presents on the LAN and the mesh:

- the gateway certificate: onemind.local, <box>.local, hub/control/join.onemind.internal;
- the apps wildcard: *.onemind.local, *.<box>.local, *.apps.onemind.internal;
- the HTTPS listener's certificate: both of the above plus the box's LAN IPv4 address(es) (#1719), so the
  phone and the desktop app can dial the address from the join QR and still check the name.

The CA certificate carries X.509 name constraints (RFC 5280 §4.2.1.10) that permit only the
box's own names, the mesh address ranges and the box's own LAN subnet(s) at the time the CA is made, so a phone
that trusts it cannot be fooled for any public site, nor for another device's address on some other private
network, even if the key leaked (founder 2026-12-06; CAs made between #1719 and that change permit every RFC 1918
range and keep doing so until a CA rotation). The CA private key is written 0600 in a 0700 directory and
there is no function that returns it: only the CA *certificate* is exported (PEM/DER + sha256
fingerprint) for phones and laptops to install.
"""

from __future__ import annotations

import hashlib
import ipaddress
import json
import logging
import os
import re
import shutil
import stat
import subprocess
import threading
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

CA_VALIDITY = timedelta(days=3652)
LEAF_VALIDITY = timedelta(days=365)
NODE_VALIDITY = timedelta(days=365)  # renewal (POST /v1/fabric/nodes/{id}/renew) is a follow-up
RENEW_BEFORE = timedelta(days=30)
CLOCK_SKEW = timedelta(minutes=5)  # backdate notBefore so a slightly slow phone clock still accepts
BOX_RE = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")
NODE_ID_RE = re.compile(r"^[a-z0-9]{1,32}$")
LAN_DOMAIN = "onemind.local"
MESH_DOMAIN = "onemind.internal"
# Mesh address ranges (Headscale defaults, NETWORKING §3).
MESH_NETS = (ipaddress.ip_network("100.64.0.0/10"), ipaddress.ip_network("fd7a:115c:a1e0::/48"))
# The private IPv4 ranges a home or office LAN uses (RFC 1918). #1719: a box's HTTPS certificate names its LAN
# address, because two boxes cannot share one .local name and a phone often cannot resolve .local at all. A CA
# made before #1719 does not permit these (name constraints are fixed for a CA's life): its certificates carry
# no LAN address and its clients keep using <box>.local.
# Founder 2026-12-06: a new CA permits only the box's own subnet(s) inside these ranges (lan_subnets), never all
# of them. A CA made between #1719 and that change permits all three; it stays valid until a CA rotation.
LAN_NETS = (ipaddress.ip_network("10.0.0.0/8"), ipaddress.ip_network("172.16.0.0/12"),
            ipaddress.ip_network("192.168.0.0/16"))
# The prefix assumed for a LAN address whose interface prefix cannot be read (no iproute2, the address is not on
# an interface yet): a /24 is what home routers hand out, and it errs narrow; a wider real network only means
# a later address outside it is served by name.
DEFAULT_LAN_PREFIX = 24

log = logging.getLogger(__name__)

CA_KEY, CA_CERT = "ca.key", "ca.crt"


def _utcnow() -> datetime:
    return datetime.now(UTC)


def interface_prefixes() -> dict[str, int]:
    """{IPv4 address: prefix length} for the addresses on this machine's interfaces, from iproute2's JSON output
    (`ip -j -4 addr show`, Debian's own tool, in the base image). Empty when it cannot be read: callers then
    assume DEFAULT_LAN_PREFIX."""
    ip = shutil.which("ip") or next((p for p in ("/usr/sbin/ip", "/sbin/ip") if os.access(p, os.X_OK)), None)
    if ip is None:
        return {}
    try:
        out = subprocess.run([ip, "-j", "-4", "addr", "show"], capture_output=True, text=True, timeout=5, check=True)
        links = json.loads(out.stdout or "[]")
    except (OSError, subprocess.SubprocessError, ValueError):
        return {}
    found: dict[str, int] = {}
    for link in links if isinstance(links, list) else []:
        for a in (link.get("addr_info") or []) if isinstance(link, dict) else []:
            if isinstance(a, dict) and isinstance(a.get("local"), str) and isinstance(a.get("prefixlen"), int):
                found.setdefault(a["local"], a["prefixlen"])
    return found


def lan_subnets(addresses: Iterable[str], prefixes: dict[str, int] | None = None) -> tuple[ipaddress.IPv4Network, ...]:
    """The LAN subnets a new box CA may vouch for: the network of each private IPv4 address in `addresses` (its
    interface prefix, else DEFAULT_LAN_PREFIX), never wider than the RFC 1918 block it sits in. Public, IPv6 and
    unparsable addresses are left out. Founder 2026-12-06: the box's own network, not all private space."""
    nets: list[ipaddress.IPv4Network] = []
    for a in addresses:
        try:
            ip = ipaddress.ip_address(str(a).strip())
        except ValueError:
            continue
        block = next((n for n in LAN_NETS if ip.version == 4 and ip in n), None)
        if block is None:
            continue
        if prefixes is None:
            prefixes = interface_prefixes()
        net = ipaddress.ip_network(f"{ip}/{prefixes.get(str(ip), DEFAULT_LAN_PREFIX)}", strict=False)
        assert isinstance(net, ipaddress.IPv4Network) and isinstance(block, ipaddress.IPv4Network)
        nets.append(net if net.subnet_of(block) else block)
    return tuple(ipaddress.collapse_addresses(nets))


@dataclass(frozen=True)
class IssuedCert:
    name: str
    cert_path: Path
    key_path: Path
    not_after: datetime
    dns_names: tuple[str, ...]


class BoxCA:
    """The box CA and the server certificates it issues. One instance per tls directory."""

    def __init__(self, tls_dir: Path, box_name: str, *, clock: Callable[[], datetime] = _utcnow,
                 lan_addrs: Callable[[], Iterable[str]] | None = None):
        """`lan_addrs`: the box's LAN addresses now, asked only if this instance is the one that creates the CA
        (its subnets become the CA's LAN constraints). A caller that knows them better passes them to ensure()."""
        if not BOX_RE.match(box_name):
            raise ValueError("box name must be a lowercase DNS label")
        self.dir = tls_dir
        self.box = box_name
        self.clock = clock
        self._lan_addrs = lan_addrs
        self._lock = threading.Lock()
        self._https_lock = threading.Lock()
        self._key: ec.EllipticCurvePrivateKey | None = None
        self._cert: x509.Certificate | None = None

    # ---- names -------------------------------------------------------------------------------
    @property
    def box_domain(self) -> str:
        return f"{self.box}.local"

    def permitted_domains(self) -> tuple[str, ...]:
        # A DNS name constraint covers the name and every name under it.
        return (LAN_DOMAIN, self.box_domain, MESH_DOMAIN)

    def gateway_names(self) -> tuple[str, ...]:
        # The box's own name first: a certificate's subject CN is its first name, and since #1719 every box has its
        # own name while onemind.local belongs to whichever box claimed it first on the LAN (lan.py).
        names = (self.box_domain, LAN_DOMAIN, f"hub.{MESH_DOMAIN}", f"control.{MESH_DOMAIN}", f"join.{MESH_DOMAIN}")
        return tuple(dict.fromkeys(names))

    def wildcard_names(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys((f"*.{self.box_domain}", f"*.{LAN_DOMAIN}", f"*.apps.{MESH_DOMAIN}")))

    # ---- files -------------------------------------------------------------------------------
    def _path(self, name: str) -> Path:
        return self.dir / name

    def _prepare_dir(self) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        os.chmod(self.dir, 0o700)

    @staticmethod
    def _write(path: Path, data: bytes, mode: int) -> None:
        tmp = path.with_name(f".{path.name}.tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
        try:
            os.write(fd, data)
            os.fsync(fd)
        finally:
            os.close(fd)
        os.chmod(tmp, mode)
        os.replace(tmp, path)

    @staticmethod
    def _check_private(path: Path) -> None:
        if stat.S_IMODE(path.stat().st_mode) & 0o077:
            raise PermissionError(f"{path.name} must not be readable by group or others (expected 0600)")

    # ---- CA ----------------------------------------------------------------------------------
    def started(self) -> bool:
        """Whether the CA exists already (loaded, or on disk). Never creates it."""
        return self._cert is not None or self._path(CA_CERT).exists()

    def ensure(self, lan_addrs: Iterable[str] | None = None) -> x509.Certificate:
        """Load the CA, creating it on first start. Never replaces an existing CA. `lan_addrs`: the box's LAN
        addresses now; used only when the CA is created here, to permit their subnets (and nothing else private)."""
        with self._lock:
            if self._cert is not None:
                return self._cert
            key_path, cert_path = self._path(CA_KEY), self._path(CA_CERT)
            if key_path.exists() or cert_path.exists():
                if not (key_path.exists() and cert_path.exists()):
                    raise RuntimeError("box CA is incomplete (one of ca.key / ca.crt is missing); refusing to replace it")
                self._check_private(key_path)
                key = serialization.load_pem_private_key(key_path.read_bytes(), password=None)
                cert = x509.load_pem_x509_certificate(cert_path.read_bytes())
                if not isinstance(key, ec.EllipticCurvePrivateKey) or key.public_key() != cert.public_key():
                    raise RuntimeError("box CA key does not match its certificate")
            else:
                self._prepare_dir()
                key, cert = self._new_ca(self._creation_subnets(lan_addrs))
                # Key first: a crash between the writes leaves an incomplete CA, which is refused
                # above rather than silently replaced.
                self._write(key_path, key.private_bytes(
                    serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
                ), 0o600)
                self._write(cert_path, cert.public_bytes(serialization.Encoding.PEM), 0o644)
            self._key, self._cert = key, cert
            return cert

    def _creation_subnets(self, lan_addrs: Iterable[str] | None) -> tuple[ipaddress.IPv4Network, ...]:
        if lan_addrs is None:
            lan_addrs = self._lan_addrs() if self._lan_addrs is not None else ()
        return lan_subnets(lan_addrs)

    def _new_ca(self, lan_nets: Iterable[ipaddress.IPv4Network] = ()) -> tuple[ec.EllipticCurvePrivateKey, x509.Certificate]:
        key = ec.generate_private_key(ec.SECP256R1())
        now = self.clock()
        name = x509.Name([
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "OneMind box"),
            x509.NameAttribute(NameOID.COMMON_NAME, f"OneMind {self.box} CA"),
        ])
        constraints = x509.NameConstraints(
            permitted_subtrees=[x509.DNSName(d) for d in self.permitted_domains()]
            + [x509.IPAddress(n) for n in (*MESH_NETS, *lan_nets)],
            excluded_subtrees=None,
        )
        ski = x509.SubjectKeyIdentifier.from_public_key(key.public_key())
        cert = (
            x509.CertificateBuilder()
            .subject_name(name).issuer_name(name)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - CLOCK_SKEW).not_valid_after(now + CA_VALIDITY)
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .add_extension(x509.KeyUsage(
                digital_signature=False, content_commitment=False, key_encipherment=False,
                data_encipherment=False, key_agreement=False, key_cert_sign=True, crl_sign=True,
                encipher_only=False, decipher_only=False,
            ), critical=True)
            .add_extension(constraints, critical=True)
            .add_extension(ski, critical=False)
            .sign(key, hashes.SHA256())
        )
        return key, cert

    # ---- export (certificate only) --------------------------------------------------------------
    def ca_pem(self) -> bytes:
        return self.ensure().public_bytes(serialization.Encoding.PEM)

    def ca_der(self) -> bytes:
        """DER form, served as application/x-x509-ca-cert for phone install pages."""
        return self.ensure().public_bytes(serialization.Encoding.DER)

    def ca_fingerprint(self) -> str:
        """sha256 of the DER certificate, lowercase hex (shown in the pairing QR, pinned by nodes)."""
        return hashlib.sha256(self.ca_der()).hexdigest()

    # ---- server certificates --------------------------------------------------------------------
    def _check_names(self, dns_names: Iterable[str]) -> tuple[str, ...]:
        names = tuple(dns_names)
        if not names:
            raise ValueError("a certificate needs at least one name")
        # The CA on disk decides, not this instance's box name: after a rename a new BoxCA must not issue names
        # the existing CA's (critical) name constraints exclude, because strict clients reject the whole chain.
        allowed = self._ca_permitted_domains()
        for n in names:
            bare = n[2:] if n.startswith("*.") else n
            if not any(bare == d or bare.endswith("." + d) for d in allowed):
                raise ValueError(f"{n!r} is outside the box CA's name constraints")
        return names

    def _ca_permitted_domains(self) -> tuple[str, ...]:
        if not self.started():
            return self.permitted_domains()
        cert = self.ensure()
        try:
            nc = cert.extensions.get_extension_for_class(x509.NameConstraints).value
        except x509.ExtensionNotFound:
            return self.permitted_domains()
        return tuple(t.value for t in (nc.permitted_subtrees or []) if isinstance(t, x509.DNSName))

    def _ca_permitted_nets(self) -> tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...]:
        """The address ranges the CA on disk may vouch for (its IP name constraints), as _ca_permitted_domains."""
        if not self.started():
            return (*MESH_NETS, *self._creation_subnets(None))
        cert = self.ensure()
        try:
            nc = cert.extensions.get_extension_for_class(x509.NameConstraints).value
        except x509.ExtensionNotFound:
            return MESH_NETS
        return tuple(t.value for t in (nc.permitted_subtrees or []) if isinstance(t, x509.IPAddress))

    def lan_ips(self, candidates: Iterable[str]) -> tuple[str, ...]:
        """The LAN addresses among `candidates` this CA may put in a certificate: private IPv4 (LAN_NETS) inside
        the CA's own constraints, in order, without repeats. Anything else (public, IPv6, a CA from before #1719)
        is left out, never an error: the box then stays reachable by name. That includes an address outside the
        subnet(s) the CA was made on (the box moved networks): the CA is never widened to cover it."""
        allowed = self._ca_permitted_nets()
        out: list[str] = []
        for c in candidates:
            try:
                ip = ipaddress.ip_address(str(c).strip())
            except ValueError:
                continue
            if (ip.version == 4 and any(ip in n for n in LAN_NETS) and any(ip in n for n in allowed if n.version == 4)
                    and str(ip) not in out):
                out.append(str(ip))
        return tuple(out)

    def issue(self, name: str, dns_names: Iterable[str], *, ip_addresses: Iterable[str] = ()) -> IssuedCert:
        """Issue (or re-issue) a server certificate; key and cert land in <tls_dir>/<name>.{key,crt}."""
        if not BOX_RE.match(name):
            raise ValueError("certificate name must be a lowercase DNS label")
        names = self._check_names(dns_names)
        ips = tuple(ipaddress.ip_address(i) for i in ip_addresses)
        allowed = self._ca_permitted_nets() if ips else ()
        for ip in ips:
            if not any(ip.version == n.version and ip in n for n in allowed):
                raise ValueError(f"{ip} is outside the box CA's address constraints")
        ca_cert = self.ensure()
        with self._lock:
            assert self._key is not None
            key = ec.generate_private_key(ec.SECP256R1())
            now = self.clock()
            not_after = min(now + LEAF_VALIDITY, ca_cert.not_valid_after_utc)
            san = [x509.DNSName(n) for n in names] + [x509.IPAddress(i) for i in ips]
            cert = (
                x509.CertificateBuilder()
                .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, names[0])]))
                .issuer_name(ca_cert.subject)
                .public_key(key.public_key())
                .serial_number(x509.random_serial_number())
                .not_valid_before(now - CLOCK_SKEW).not_valid_after(not_after)
                .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
                .add_extension(x509.KeyUsage(
                    digital_signature=True, content_commitment=False, key_encipherment=False,
                    data_encipherment=False, key_agreement=False, key_cert_sign=False, crl_sign=False,
                    encipher_only=False, decipher_only=False,
                ), critical=True)
                .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
                .add_extension(x509.SubjectAlternativeName(san), critical=False)
                .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
                .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(self._key.public_key()), critical=False)
                .sign(self._key, hashes.SHA256())
            )
            key_path, cert_path = self._path(f"{name}.key"), self._path(f"{name}.crt")
            self._write(key_path, key.private_bytes(
                serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
            ), 0o600)
            # The chain file holds leaf + CA so TLS servers can present the full chain.
            self._write(cert_path, cert.public_bytes(serialization.Encoding.PEM)
                        + ca_cert.public_bytes(serialization.Encoding.PEM), 0o644)
        return IssuedCert(name, cert_path, key_path, cert.not_valid_after_utc, names)

    def ensure_cert(self, name: str, dns_names: Iterable[str], *, ip_addresses: Iterable[str] = ()) -> IssuedCert:
        """Keep a certificate current: re-issue when missing, near expiry, or the names changed."""
        names = self._check_names(dns_names)
        ips = sorted(str(ipaddress.ip_address(i)) for i in ip_addresses)
        ca_cert = self.ensure()
        cert_path, key_path = self._path(f"{name}.crt"), self._path(f"{name}.key")
        if cert_path.exists() and key_path.exists():
            try:
                self._check_private(key_path)
                cert = x509.load_pem_x509_certificate(cert_path.read_bytes())
                san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
                have = tuple(san.get_values_for_type(x509.DNSName))
                have_ips = sorted(str(i) for i in san.get_values_for_type(x509.IPAddress))
                fresh = cert.not_valid_after_utc - self.clock() > RENEW_BEFORE
                # The main name too (#1719): a certificate made when onemind.local came first is re-issued once.
                cn = [a.value for a in cert.subject.get_attributes_for_oid(NameOID.COMMON_NAME)]
                if (fresh and sorted(have) == sorted(names) and have_ips == ips and cert.issuer == ca_cert.subject
                        and cn == [names[0]]):
                    return IssuedCert(name, cert_path, key_path, cert.not_valid_after_utc, names)
            except (ValueError, x509.ExtensionNotFound, PermissionError):
                pass  # unreadable, wrong or too open: re-issue
        return self.issue(name, names, ip_addresses=ips)

    def https_names(self) -> tuple[str, ...]:
        """One certificate for the gateway's HTTPS listener: the box names and every app name."""
        return self.gateway_names() + self.wildcard_names()

    def ensure_https_cert(self, lan_ips: Iterable[str] | None = None) -> IssuedCert:
        """The HTTPS listener's certificate. `lan_ips`: the box's LAN addresses now (the gateway passes them as it
        starts, first boot passes the one it found); the certificate is re-issued when they changed. None keeps the
        addresses the certificate already has, so a caller that does not know them never takes them away."""
        with self.https_credentials(lan_ips) as cert:
            return cert

    @contextmanager
    def https_credentials(self, lan_ips: Iterable[str] | None) -> Iterator[IssuedCert]:
        """Keep the leaf and its key together while a TLS listener loads them or /v1/tls reads them."""
        with self._https_lock:
            if lan_ips is None:
                ips = self.https_ips()
            else:
                lan_ips = tuple(lan_ips)
                self.ensure(lan_ips)  # a CA made now permits these addresses' subnets
                ips = self.lan_ips(lan_ips)
                outside = [a for a in self.lan_ips_outside(lan_ips) if a not in ips]
                if outside:
                    # The box moved to another network after its CA was made. The CA is never widened: the certificate
                    # leaves the address out, pinned clients keep reaching the box by name, and the join QR offers the
                    # name (fabric.join_addresses). Covering the new network takes a CA rotation (owner-approved).
                    log.warning("LAN address(es) %s are outside the box CA's subnets; serving by name only",
                                ", ".join(outside))
            yield self.ensure_cert("https", self.https_names(), ip_addresses=self.lan_ips(ips))

    def lan_ips_outside(self, candidates: Iterable[str]) -> tuple[str, ...]:
        """The private LAN IPv4 addresses among `candidates` that the CA's constraints do not cover (the box moved
        networks since the CA was made). Never creates the CA."""
        out: list[str] = []
        for c in candidates:
            try:
                ip = ipaddress.ip_address(str(c).strip())
            except ValueError:
                continue
            if ip.version == 4 and any(ip in n for n in LAN_NETS) and str(ip) not in out:
                out.append(str(ip))
        if not out or not self.started():
            return ()
        kept = set(self.lan_ips(out))
        return tuple(a for a in out if a not in kept)

    def https_ips(self) -> tuple[str, ...]:
        """The LAN addresses the HTTPS certificate on disk names (what the join QR may offer as the hub)."""
        try:
            cert = x509.load_pem_x509_certificate(self._path("https.crt").read_bytes())
            san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        except (OSError, ValueError, x509.ExtensionNotFound):
            return ()
        return tuple(str(i) for i in san.get_values_for_type(x509.IPAddress))

    def ensure_nats_cert(self, hub_mesh_ip: str) -> IssuedCert:
        """The hub's NATS leaf listener: nodes dial tls://<hub mesh ip>:7422, so the IP is a SAN."""
        return self.ensure_cert("nats", (f"hub.{MESH_DOMAIN}",), ip_addresses=(hub_mesh_ip,))

    def ensure_control_cert(self) -> IssuedCert:
        """Headscale's own TLS listener (control.onemind.internal) until onemind-edge fronts it."""
        return self.ensure_cert("control", (f"control.{MESH_DOMAIN}",))

    # ---- node certificates (contract §12.11) ------------------------------------------------------
    def sign_node_csr(self, csr_pem: bytes | str, node_id: str, *, validity: timedelta = NODE_VALIDITY) -> x509.Certificate:
        """Sign a joining node's CSR after the owner approved node.join.

        Only the CSR's public key is used: the subject and names are the box's choice
        (CN=node-<id>, SAN node-<id>.onemind.internal), never what the node asked for. The node's
        private key never leaves the node. The certificate is for TLS client and server use (the
        NATS leaf link presents it; FABRIC §3).
        """
        if not NODE_ID_RE.match(node_id):
            raise ValueError("node id must be lowercase letters and digits")
        if isinstance(csr_pem, str):
            csr_pem = csr_pem.encode()
        try:
            csr = x509.load_pem_x509_csr(csr_pem)
        except ValueError:
            raise ValueError("csr_pem is not a PEM certificate request") from None
        if not csr.is_signature_valid:
            raise ValueError("the certificate request's signature does not verify")
        pub = csr.public_key()
        if not isinstance(pub, ec.EllipticCurvePublicKey) or pub.curve.name != "secp256r1":
            raise ValueError("node keys must be ECDSA P-256")
        ca_cert = self.ensure()
        with self._lock:
            assert self._key is not None
            now = self.clock()
            name = f"node-{node_id}"
            cert = (
                x509.CertificateBuilder()
                .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)]))
                .issuer_name(ca_cert.subject)
                .public_key(pub)
                .serial_number(x509.random_serial_number())
                .not_valid_before(now - CLOCK_SKEW)
                .not_valid_after(min(now + validity, ca_cert.not_valid_after_utc))
                .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
                .add_extension(x509.KeyUsage(
                    digital_signature=True, content_commitment=False, key_encipherment=False,
                    data_encipherment=False, key_agreement=False, key_cert_sign=False, crl_sign=False,
                    encipher_only=False, decipher_only=False,
                ), critical=True)
                .add_extension(x509.ExtendedKeyUsage(
                    [ExtendedKeyUsageOID.CLIENT_AUTH, ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
                .add_extension(x509.SubjectAlternativeName([x509.DNSName(f"{name}.{MESH_DOMAIN}")]), critical=False)
                .add_extension(x509.SubjectKeyIdentifier.from_public_key(pub), critical=False)
                .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(self._key.public_key()), critical=False)
                .sign(self._key, hashes.SHA256())
            )
        return cert

    def issue_client(self, common_name: str, dns_name: str, *, validity: timedelta = LEAF_VALIDITY
                     ) -> tuple[ec.EllipticCurvePrivateKey, x509.Certificate]:
        """A TLS *client* certificate (clientAuth only) for a link this box opens to someone else's server, such as
        the TAK Server link (D-032). The key is made here and returned, never written by this method; the one name
        must sit inside the CA's name constraints, so the certificate cannot vouch for any other host."""
        (name,) = self._check_names([dns_name])
        if not BOX_RE.match(common_name):
            raise ValueError("common name must be a lowercase DNS label")
        ca_cert = self.ensure()
        with self._lock:
            assert self._key is not None
            key = ec.generate_private_key(ec.SECP256R1())
            now = self.clock()
            cert = (
                x509.CertificateBuilder()
                .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, common_name)]))
                .issuer_name(ca_cert.subject)
                .public_key(key.public_key())
                .serial_number(x509.random_serial_number())
                .not_valid_before(now - CLOCK_SKEW)
                .not_valid_after(min(now + validity, ca_cert.not_valid_after_utc))
                .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
                .add_extension(x509.KeyUsage(
                    digital_signature=True, content_commitment=False, key_encipherment=False,
                    data_encipherment=False, key_agreement=False, key_cert_sign=False, crl_sign=False,
                    encipher_only=False, decipher_only=False,
                ), critical=True)
                .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.CLIENT_AUTH]), critical=False)
                .add_extension(x509.SubjectAlternativeName([x509.DNSName(name)]), critical=False)
                .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
                .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(self._key.public_key()), critical=False)
                .sign(self._key, hashes.SHA256())
            )
        return key, cert

    def ensure_gateway_cert(self) -> IssuedCert:
        return self.ensure_cert("gateway", self.gateway_names())

    def ensure_wildcard_cert(self) -> IssuedCert:
        return self.ensure_cert("apps-wildcard", self.wildcard_names())


def existing_box_name(tls_dir: Path) -> str | None:
    """The box name the CA in tls_dir was created with (its CN is "OneMind <box> CA"), or None.

    The CA's name constraints are fixed for its life and name only that box (RFC 5280 §4.2.1.10), so
    server certificates keep using it after the owner renames the box (P-05). A rename changes the
    host name, never the names the box presents over TLS; https://<new>.local needs a CA rotation.
    """
    try:
        cert = x509.load_pem_x509_certificate((tls_dir / CA_CERT).read_bytes())
        cn = cert.subject.get_attributes_for_oid(NameOID.COMMON_NAME)[0].value
    except (OSError, ValueError, IndexError):
        return None
    m = re.fullmatch(r"OneMind (.+) CA", str(cn))
    return m.group(1) if m and BOX_RE.match(m.group(1)) else None


def box_name_from_hostname(hostname: str | None) -> str:
    """A DNS label for <box>.local from a hostname: lower case, [a-z0-9-], at most 63, never empty."""
    label = re.sub(r"[^a-z0-9-]+", "-", (hostname or "").split(".")[0].lower()).strip("-")[:63].strip("-")
    return label or "onemind"


def main(argv: list[str] | None = None) -> int:
    """`python -m onemind_core.ca`: what the installer runs (as the gateway's user) before NATS,
    Headscale and the gateway start, so their certificates exist. Prints the CA fingerprint."""
    import argparse

    ap = argparse.ArgumentParser(prog="python -m onemind_core.ca")
    ap.add_argument("--dir", required=True, type=Path, help="tls directory (the box CA lives here)")
    ap.add_argument("--box", required=True, help="box name (DNS label): <box>.local")
    ap.add_argument("--nats-ip", help="hub mesh IPv4: also issue the NATS leaf listener certificate")
    ap.add_argument("--control", action="store_true", help="also issue Headscale's control.onemind.internal certificate")
    ap.add_argument("--lan-ip", action="append", default=[],
                    help="the box's LAN IPv4 (repeatable); default: the address the default route uses now. A new CA "
                         "permits only these addresses' subnets")
    args = ap.parse_args(argv)
    lan = list(args.lan_ip)
    if not lan:
        from .netconf import route_lan_addr  # lazy: netconf imports this module
        lan = [a for a in (route_lan_addr(),) if a]
    box = BoxCA(args.dir, args.box)
    box.ensure_https_cert(lan_ips=lan or None)  # none found: keep what an existing certificate names
    if args.nats_ip:
        box.ensure_nats_cert(args.nats_ip)
    if args.control:
        box.ensure_control_cert()
    print(box.ca_fingerprint())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
