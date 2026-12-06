# SPDX-License-Identifier: Apache-2.0
"""The TAK link's client certificate and TLS settings (docs/architecture/TAK-NATIVE-COT-BRIDGE.md §6, P3).

A TAK Server's streaming port (8089, TLS) asks every client for a certificate. Three ways to get one, all ending in
the same two files on /data (`client.key` 0600 and `client.crt`, in the bridge's own 0700 folder):

- **box_ca**: the box CA issues a clientAuth-only certificate (CN `onemind-<box>`). The TAK Server's admin adds the
  box CA to the server's truststore. Nothing leaves the box to make it.
- **p12**: the owner uploads the `.p12` a TAK Server admin made for this box (the usual TAK data package file).
- **enroll**: the TAK Server's certificate enrollment API on port 8446 signs a key made here. Checked against TAK
  Server's source (SV src/takserver-core/takserver-war/.../tls/CertManagerApi.java and Service/CertManagerService.java,
  read 2026-12-06, VERIFIED): `GET /Marti/api/tls/config` lists the subject parts the CSR must carry
  (`nameEntries/nameEntry name= value=`); the CSR's CN must equal the signed-in user name; `POST
  /Marti/api/tls/signClient/v2?clientUid=&version=` takes the base64 CSR as the body and, with Accept
  application/json, answers `{"signedCert": ..., "ca0": ..., "ca1": ...}`. The user signs in with HTTP Basic
  (UNVERIFIED from TAK's source here: it is what TAK clients send; the server's security config decides). The
  password is used for these two requests only and never stored.

The server's own certificate is checked against a CA the owner gives (the TAK Server's truststore CA, PEM), never
trust-on-first-use. Hostname checking is on unless the owner turns it off for a server reached by IP whose
certificate has no matching name; the chain is checked against the owner's CA either way.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import ssl
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import httpx
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import NameOID

MAX_CA_CERTS = 10
MAX_PEM_BYTES = 64 * 1024
MAX_P12_BYTES = 64 * 1024
MAX_REPLY_BYTES = 256 * 1024
ENROLL_TIMEOUT_S = 20.0
CONFIG_PATH = "/Marti/api/tls/config"
SIGN_PATH = "/Marti/api/tls/signClient/v2"
_ATTR_OIDS = {"C": NameOID.COUNTRY_NAME, "ST": NameOID.STATE_OR_PROVINCE_NAME, "L": NameOID.LOCALITY_NAME,
              "O": NameOID.ORGANIZATION_NAME, "OU": NameOID.ORGANIZATIONAL_UNIT_NAME}
_DECL_RE = re.compile(rb"<!\s*(DOCTYPE|ENTITY)", re.IGNORECASE)


class CertError(ValueError):
    """`reason`: bad_ca, bad_p12, enroll_refused, enroll_unreachable, enroll_bad_reply, no_client_cert."""

    def __init__(self, reason: str, message: str):
        super().__init__(message)
        self.reason = reason


def fingerprint(cert: x509.Certificate) -> str:
    return "sha256:" + cert.fingerprint(hashes.SHA256()).hex()


def parse_ca_pem(pem: str | bytes) -> list[x509.Certificate]:
    """The TAK Server's CA certificate(s), PEM. Refuses an empty or oversized bundle and a leaf certificate."""
    raw = pem.encode() if isinstance(pem, str) else pem
    if len(raw) > MAX_PEM_BYTES:
        raise CertError("bad_ca", "the CA bundle is larger than 64 KiB")
    try:
        certs = x509.load_pem_x509_certificates(raw)
    except ValueError:
        raise CertError("bad_ca", "server_ca_pem is not a PEM certificate") from None
    if not 1 <= len(certs) <= MAX_CA_CERTS:
        raise CertError("bad_ca", f"give 1 to {MAX_CA_CERTS} CA certificates")
    for c in certs:
        try:
            bc = c.extensions.get_extension_for_class(x509.BasicConstraints).value
        except x509.ExtensionNotFound:
            bc = None
        if bc is not None and not bc.ca:
            raise CertError("bad_ca", f"{c.subject.rfc4514_string()[:120]} is not a CA certificate: give the TAK "
                                      "Server's CA (from its truststore), not the server's own certificate")
    return certs


def bundle_id(certs: list[x509.Certificate]) -> str:
    """One id for a CA bundle: sha256 over the DER certificates in order."""
    h = hashlib.sha256()
    for c in certs:
        h.update(c.public_bytes(serialization.Encoding.DER))
    return h.hexdigest()


def pem_of(certs: list[x509.Certificate]) -> bytes:
    return b"".join(c.public_bytes(serialization.Encoding.PEM) for c in certs)


def describe(certs: list[x509.Certificate]) -> list[dict]:
    return [{"subject": c.subject.rfc4514_string()[:200], "sha256": fingerprint(c),
             "not_after": c.not_valid_after_utc.isoformat().replace("+00:00", "Z")} for c in certs]


@dataclass(frozen=True)
class ClientCert:
    source: str          # box_ca | p12 | enroll
    subject: str
    issuer: str
    sha256: str
    not_after: datetime

    def to_json(self) -> dict:
        return {"source": self.source, "subject": self.subject, "issuer": self.issuer, "sha256": self.sha256,
                "not_after": self.not_after.isoformat().replace("+00:00", "Z")}


class CertStore:
    """The bridge's folder on /data: the client key and certificate, and staged CA bundles by id."""

    def __init__(self, folder: Path):
        self.dir = folder

    def _prepare(self) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        os.chmod(self.dir, 0o700)

    @staticmethod
    def _write(path: Path, data: bytes, mode: int) -> None:
        tmp = path.with_suffix(path.suffix + ".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
        try:
            os.write(fd, data)
            os.fsync(fd)
        finally:
            os.close(fd)
        os.chmod(tmp, mode)
        os.replace(tmp, path)

    @property
    def key_path(self) -> Path:
        return self.dir / "client.key"

    @property
    def cert_path(self) -> Path:
        return self.dir / "client.crt"

    def save(self, key, cert: x509.Certificate, chain: list[x509.Certificate], source: str) -> ClientCert:
        self._prepare()
        self._write(self.key_path, key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                                     serialization.NoEncryption()), 0o600)
        self._write(self.cert_path, pem_of([cert, *chain]), 0o644)
        self._write(self.dir / "client.source", source.encode(), 0o644)
        return self._describe(cert, source)

    @staticmethod
    def _describe(cert: x509.Certificate, source: str) -> ClientCert:
        return ClientCert(source, cert.subject.rfc4514_string()[:200], cert.issuer.rfc4514_string()[:200],
                          fingerprint(cert), cert.not_valid_after_utc)

    def load(self) -> ClientCert | None:
        try:
            certs = x509.load_pem_x509_certificates(self.cert_path.read_bytes())
            source = (self.dir / "client.source").read_text().strip() or "unknown"
        except (OSError, ValueError):
            return None
        if not certs or not self.key_path.exists():
            return None
        return self._describe(certs[0], source)

    def stage_ca(self, certs: list[x509.Certificate]) -> str:
        self._prepare()
        bid = bundle_id(certs)
        self._write(self.dir / f"ca-{bid}.pem", pem_of(certs), 0o644)
        return bid

    def staged_ca(self, bid: str) -> list[x509.Certificate] | None:
        if not re.fullmatch(r"[0-9a-f]{64}", bid):
            return None
        try:
            certs = x509.load_pem_x509_certificates((self.dir / f"ca-{bid}.pem").read_bytes())
        except (OSError, ValueError):
            return None
        return certs if bundle_id(certs) == bid else None  # a changed file is not the bundle the owner approved


def tls_context(store: CertStore | None, ca: list[x509.Certificate], verify_hostname: bool) -> ssl.SSLContext:
    """TLS 1.2 or newer, the server checked against the owner's CA only (never the system store), and the client
    certificate presented when `store` holds one."""
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_verify_locations(cadata=pem_of(ca).decode())
    ctx.check_hostname = verify_hostname
    ctx.verify_mode = ssl.CERT_REQUIRED
    if store is not None:
        if store.load() is None:
            raise CertError("no_client_cert", "the TAK link has no client certificate yet")
        ctx.load_cert_chain(str(store.cert_path), str(store.key_path))
    return ctx


# ---- the three sources --------------------------------------------------------------------------------------------
def from_box_ca(box_ca, box: str):
    """(key, cert, chain) from the box CA: CN onemind-<box>, SAN tak.<box>.local, clientAuth only."""
    key, cert = box_ca.issue_client(f"onemind-{box}"[:63], f"tak.{box_ca.box_domain}")
    return key, cert, [x509.load_pem_x509_certificate(box_ca.ca_pem())]


def from_p12(data: bytes, password: str | None):
    """(key, cert, chain) from a .p12 file. A wrong password, a file without a key, or a non-client cert is refused."""
    if len(data) > MAX_P12_BYTES:
        raise CertError("bad_p12", "the .p12 file is larger than 64 KiB")
    try:
        key, cert, extra = pkcs12.load_key_and_certificates(data, password.encode() if password else None)
    except (ValueError, TypeError):
        raise CertError("bad_p12", "the .p12 file could not be opened: check the file and its password") from None
    if key is None or cert is None:
        raise CertError("bad_p12", "the .p12 file has no private key and certificate")
    return key, cert, list(extra or [])


def _bare_or_pem(text: str) -> x509.Certificate:
    text = text.strip()
    if text.startswith("-----BEGIN"):
        return x509.load_pem_x509_certificate(text.encode())
    return x509.load_der_x509_certificate(base64.b64decode(text, validate=False))


def name_entries(config_xml: bytes) -> list[tuple[str, str]]:
    """The subject parts a TAK Server requires in a CSR, from GET /Marti/api/tls/config (JAXB XML, namespaced)."""
    if len(config_xml) > MAX_REPLY_BYTES or _DECL_RE.search(config_xml):
        raise CertError("enroll_bad_reply", "the TAK Server's certificate config is not usable")
    try:
        root = ET.fromstring(config_xml)
    except ET.ParseError:
        raise CertError("enroll_bad_reply", "the TAK Server's certificate config is not XML") from None
    out = []
    for el in root.iter():
        if el.tag.rsplit("}", 1)[-1] == "nameEntry":
            name, value = (el.get("name") or "").upper(), el.get("value") or ""
            if name in _ATTR_OIDS and value:
                out.append((name, value[:64]))
    return out


def make_csr(username: str, entries: list[tuple[str, str]]):
    """An RSA 2048 key (the key type TAK clients enroll with) and a CSR: CN = the user name, plus the server's
    required subject parts."""
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    attrs = [x509.NameAttribute(_ATTR_OIDS[n], v) for n, v in entries]
    attrs.append(x509.NameAttribute(NameOID.COMMON_NAME, username))
    csr = x509.CertificateSigningRequestBuilder().subject_name(x509.Name(attrs)).sign(key, hashes.SHA256())
    return key, csr


def enroll(host: str, port: int, username: str, password: str, ca: list[x509.Certificate], verify_hostname: bool,
           client_uid: str, version: str, *, transport: httpx.BaseTransport | None = None):
    """(key, cert, chain) signed by a TAK Server's enrollment API. Raises CertError with a plain reason."""
    ctx = tls_context(None, ca, verify_hostname)
    base = f"https://{host}:{port}"
    try:
        with httpx.Client(verify=ctx, auth=(username, password), timeout=ENROLL_TIMEOUT_S, transport=transport,
                          follow_redirects=False) as c:
            r = c.get(base + CONFIG_PATH)
            if r.status_code in (401, 403):
                raise CertError("enroll_refused", "the TAK Server refused the user name or password")
            if r.status_code != 200:
                raise CertError("enroll_refused", f"the TAK Server answered {r.status_code} for its certificate config")
            key, csr = make_csr(username, name_entries(r.content))
            body = csr.public_bytes(serialization.Encoding.PEM).decode()
            r = c.post(base + SIGN_PATH, params={"clientUid": client_uid, "version": version}, content=body,
                       headers={"Accept": "application/json", "Content-Type": "text/plain"})
    except CertError:
        raise
    except (httpx.HTTPError, ssl.SSLError, OSError) as e:
        raise CertError("enroll_unreachable", f"the TAK Server's enrollment port could not be reached securely "
                                              f"({type(e).__name__})") from None
    if r.status_code in (401, 403):
        raise CertError("enroll_refused", "the TAK Server refused the user name or password")
    if r.status_code != 200 or len(r.content) > MAX_REPLY_BYTES:
        raise CertError("enroll_refused", f"the TAK Server did not sign the request (HTTP {r.status_code})")
    try:
        doc = json.loads(r.content)
        cert = _bare_or_pem(doc["signedCert"])
        chain = [_bare_or_pem(doc[k]) for k in sorted((k for k in doc if re.fullmatch(r"ca\d+", k)),
                                                       key=lambda k: int(k[2:]))]
    except (ValueError, KeyError, TypeError):
        raise CertError("enroll_bad_reply", "the TAK Server's signed certificate could not be read") from None
    if cert.public_key().public_numbers() != key.public_key().public_numbers():
        raise CertError("enroll_bad_reply", "the TAK Server returned a certificate for another key")
    return key, cert, chain

