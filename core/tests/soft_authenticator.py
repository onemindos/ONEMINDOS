# SPDX-License-Identifier: Apache-2.0
"""Software WebAuthn authenticator shared by gateway and image tests."""

import hashlib
import json
import os
import struct

import cbor2
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec

from onemind_core.identity.crypto import b64url

ORIGIN, RP_ID = "http://localhost", "localhost"


class SoftAuthenticator:
    """A software passkey (ES256, attestation "none") so tests run the real WebAuthn verification."""

    def __init__(self, rp_id: str = RP_ID, origin: str = ORIGIN):
        self.rp_id, self.origin = rp_id, origin
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.cred_id = os.urandom(16)
        self.counter = 0

    def _client_data(self, typ: str, challenge: str) -> bytes:
        return json.dumps({"type": typ, "challenge": challenge, "origin": self.origin, "crossOrigin": False}).encode()

    def register(self, options: dict) -> dict:
        nums = self.key.public_key().public_numbers()
        cose = cbor2.dumps({1: 2, 3: -7, -1: 1, -2: nums.x.to_bytes(32, "big"), -3: nums.y.to_bytes(32, "big")})
        auth_data = (hashlib.sha256(self.rp_id.encode()).digest() + bytes([0x45]) + struct.pack(">I", 0)
                     + bytes(16) + struct.pack(">H", len(self.cred_id)) + self.cred_id + cose)
        att = cbor2.dumps({"fmt": "none", "attStmt": {}, "authData": auth_data})
        cd = self._client_data("webauthn.create", options["publicKey"]["challenge"])
        return {"id": b64url(self.cred_id), "rawId": b64url(self.cred_id), "type": "public-key",
                "response": {"clientDataJSON": b64url(cd), "attestationObject": b64url(att), "transports": ["internal"]}}

    def assert_(self, challenge: str, flat: bool = False) -> dict:
        self.counter += 1
        auth_data = hashlib.sha256(self.rp_id.encode()).digest() + bytes([0x05]) + struct.pack(">I", self.counter)
        cd = self._client_data("webauthn.get", challenge)
        sig = self.key.sign(auth_data + hashlib.sha256(cd).digest(), ec.ECDSA(hashes.SHA256()))
        body = {"clientDataJSON": b64url(cd), "authenticatorData": b64url(auth_data), "signature": b64url(sig)}
        if flat:  # the §12.4 flat shape
            return {"id": b64url(self.cred_id), **body}
        return {"id": b64url(self.cred_id), "rawId": b64url(self.cred_id), "type": "public-key", "response": body}

# ---- a proven (attested) test key: moved from test_identity_levels.py so the boot smoke can use it too ----
from datetime import UTC, datetime, timedelta  # noqa: E402

from cryptography import x509  # noqa: E402
from cryptography.hazmat.primitives import serialization  # noqa: E402
from cryptography.x509.oid import NameOID  # noqa: E402

BIO_AAGUID = "a1b2c3d4-0000-4000-8000-00000000b10e"  # a made-up model id for the test root
PIN_AAGUID = "a1b2c3d4-0000-4000-8000-0000000000a1"
AAGUID_OID = x509.ObjectIdentifier("1.3.6.1.4.1.45724.1.1.4")


def _name(cn: str, ou: str | None = None) -> x509.Name:
    attrs = [x509.NameAttribute(NameOID.COUNTRY_NAME, "US"), x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Test")]
    if ou:
        attrs.append(x509.NameAttribute(NameOID.ORGANIZATIONAL_UNIT_NAME, ou))
    return x509.Name([*attrs, x509.NameAttribute(NameOID.COMMON_NAME, cn)])


class FakeRoot:
    """A test attestation CA standing in for a vendor root from FIDO MDS."""

    def __init__(self, cn: str = "Test Attestation Root"):
        self.key = ec.generate_private_key(ec.SECP256R1())
        now = datetime.now(UTC)
        self.cert = (x509.CertificateBuilder().subject_name(_name(cn)).issuer_name(_name(cn))
                     .public_key(self.key.public_key()).serial_number(x509.random_serial_number())
                     .not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=30))
                     .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
                     .sign(self.key, hashes.SHA256()))
        self.pem = self.cert.public_bytes(serialization.Encoding.PEM).decode()

    def leaf(self, key, aaguid: str) -> bytes:
        now = datetime.now(UTC)
        ext = x509.UnrecognizedExtension(AAGUID_OID, b"\x04\x10" + bytes.fromhex(aaguid.replace("-", "")))
        cert = (x509.CertificateBuilder().subject_name(_name("Test Key", "Authenticator Attestation"))
                .issuer_name(self.cert.subject).public_key(key.public_key())
                .serial_number(x509.random_serial_number())
                .not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=30))
                .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
                .add_extension(ext, critical=False).sign(self.key, hashes.SHA256()))
        return cert.public_bytes(serialization.Encoding.DER)


class AttestedAuthenticator(SoftAuthenticator):
    """A software security key that sends "packed" attestation signed by a test root."""

    def __init__(self, root: FakeRoot | None, aaguid: str = BIO_AAGUID, synced: bool = False,
                 fmt: str = "packed", claimed_aaguid: str | None = None):
        super().__init__()
        self.root, self.aaguid, self.synced, self.fmt = root, aaguid, synced, fmt
        self.claimed = claimed_aaguid or aaguid  # the AAGUID written into authenticatorData
        self.att_key = ec.generate_private_key(ec.SECP256R1())

    def register(self, options: dict) -> dict:
        nums = self.key.public_key().public_numbers()
        cose = cbor2.dumps({1: 2, 3: -7, -1: 1, -2: nums.x.to_bytes(32, "big"), -3: nums.y.to_bytes(32, "big")})
        flags = 0x45 | (0x18 if self.synced else 0)  # UP, UV, AT (+ BE, BS when synced)
        auth_data = (hashlib.sha256(self.rp_id.encode()).digest() + bytes([flags]) + struct.pack(">I", 0)
                     + bytes.fromhex(self.claimed.replace("-", "")) + struct.pack(">H", len(self.cred_id))
                     + self.cred_id + cose)
        cd = self._client_data("webauthn.create", options["publicKey"]["challenge"])
        if self.fmt == "packed":
            stmt: dict = {"alg": -7}
            if self.root is None:  # self attestation: signed by the credential key, proves no model
                stmt["sig"] = self.key.sign(auth_data + hashlib.sha256(cd).digest(), ec.ECDSA(hashes.SHA256()))
            else:
                stmt["sig"] = self.att_key.sign(auth_data + hashlib.sha256(cd).digest(), ec.ECDSA(hashes.SHA256()))
                stmt["x5c"] = [self.root.leaf(self.att_key, self.aaguid)]
        else:  # a format py_webauthn does not know (e.g. a newer one): it must still enrol, at L1
            stmt = {"whatever": b"\x00"}
        att = cbor2.dumps({"fmt": self.fmt, "attStmt": stmt, "authData": auth_data})
        return {"id": b64url(self.cred_id), "rawId": b64url(self.cred_id), "type": "public-key",
                "response": {"clientDataJSON": b64url(cd), "attestationObject": b64url(att), "transports": ["usb"]}}

    def assert_(self, challenge: str, flat: bool = False) -> dict:
        out = super().assert_(challenge, flat)
        if self.synced:  # keep BE/BS on every assertion, as a synced passkey does
            body = out if flat else out["response"]
            from onemind_core.identity.crypto import unb64url

            ad = bytearray(unb64url(body["authenticatorData"]))
            ad[32] |= 0x18
            cd = unb64url(body["clientDataJSON"])
            body["authenticatorData"] = b64url(bytes(ad))
            body["signature"] = b64url(self.key.sign(bytes(ad) + hashlib.sha256(cd).digest(), ec.ECDSA(hashes.SHA256())))
        return out
