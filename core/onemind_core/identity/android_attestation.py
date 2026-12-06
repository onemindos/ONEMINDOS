# SPDX-License-Identifier: Apache-2.0
"""Android Key Attestation for the phone approver key (#1697, the "design PR 18b" path in levels.py).

When the OneMind app makes its approval key, it asks the Android Keystore to attest it with a nonce the
box issued. The phone's secure hardware (TEE or StrongBox) then signs a certificate for the new public key
that states how the key was made and what it is allowed to do; the chain above it ends at a Google root.
Here the gateway checks that chain against the bundled Google roots and reads the statement:

- the key was generated inside secure hardware (TEE or StrongBox), never imported, so it cannot be copied;
- every single use needs a fresh user authentication, and that authentication includes a strong
  biometric (fingerprint or face). Biometric only, with no PIN fallback, is level L3; with a PIN as well
  it is L2 (D-028, D-034);
- the challenge in the statement is the one-time nonce this box issued for this enrolment;
- the phone booted a verified operating system with a locked bootloader;
- the key belongs to the OneMind app (by package name).

What is kept: a digest of the chain, the security level (tee or strongbox), the attested model when the
phone shares it, and the level. Never the hardware's unique id, the boot key, or anything biometric.

Pure functions; the nonce, state and audit live in service.py. The roots and the revocation snapshot are
public data shipped in the signed OS image (android-attestation-roots.json, android-attestation-status.json),
so this works offline (sovereignty check: no outside account, no call home).
"""

from __future__ import annotations

import hashlib
import hmac
import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from cryptography import x509
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
from pyasn1.codec.ber.decoder import decode as ber_decode
from pyasn1.codec.der.encoder import encode as der_encode
from pyasn1.error import PyAsn1Error
from pyasn1.type.namedtype import NamedType, NamedTypes
from pyasn1.type.univ import Integer, OctetString, Sequence, SetOf
from pyasn1_modules import rfc5280
# The KeyDescription schema (source.android.com/docs/security/features/keystore/attestation#schema), as the
# pinned py_webauthn already ships it for WebAuthn's android-key format: no new dependency.
from webauthn.helpers.asn1.android_key import KeyDescription

OID_KEY_DESCRIPTION = x509.ObjectIdentifier("1.3.6.1.4.1.11129.2.1.17")
SHIPPED_ROOTS = Path(__file__).resolve().parent / "android-attestation-roots.json"
SHIPPED_STATUS = Path(__file__).resolve().parent / "android-attestation-status.json"
# The OneMind phone app (mobile/app.json android.package).
DEFAULT_PACKAGES = ("com.onemindos.mobile",)
MAX_CHAIN = 10  # leaf, a few intermediates, the root
MAX_CERT_BYTES = 8192

# Keymaster / KeyMint values (hardware/interfaces/security/keymint, Tag.aidl and friends).
SECURITY_LEVELS = {1: "tee", 2: "strongbox"}  # 0 = software
PURPOSE_SIGN = 2
ALGORITHM_EC = 3
CURVE_P256 = 1
ORIGIN_GENERATED = 0
AUTH_PASSWORD = 1  # HardwareAuthenticatorType: PIN, pattern or password
AUTH_BIOMETRIC = 2  # FINGERPRINT: every Class 3 (strong) biometric, face included
BOOT_VERIFIED = 0
# Signature algorithms a certificate in the chain may use (OID -> key type, hash).
SIG_ALGS = {"1.2.840.10045.4.3.2": ("ec", hashes.SHA256), "1.2.840.10045.4.3.3": ("ec", hashes.SHA384),
            "1.2.840.10045.4.3.4": ("ec", hashes.SHA512), "1.2.840.113549.1.1.11": ("rsa", hashes.SHA256),
            "1.2.840.113549.1.1.12": ("rsa", hashes.SHA384), "1.2.840.113549.1.1.13": ("rsa", hashes.SHA512)}
MIN_ATTESTATION_VERSION = 3  # Keymaster 3 (Android 8): rootOfTrust and the app id in the statement


class AttestationError(ValueError):
    """The chain does not prove what the phone claims; `reason` is a stable code for the audit and the app."""

    def __init__(self, reason: str, message: str):
        super().__init__(message)
        self.reason = reason


class _PackageInfo(Sequence):
    componentType = NamedTypes(NamedType("package_name", OctetString()), NamedType("version", Integer()))


class _ApplicationId(Sequence):
    """AttestationApplicationId: the app(s) that own the key and their signing certificate digests."""

    componentType = NamedTypes(NamedType("package_infos", SetOf(componentType=_PackageInfo())),
                               NamedType("signature_digests", SetOf(componentType=OctetString())))


@dataclass(frozen=True)
class Root:
    name: str
    spki: bytes  # SubjectPublicKeyInfo DER: a root is trusted by its key, as Google's own verifier does


@dataclass(frozen=True)
class Attested:
    """What a verified chain proves; only these facts are stored."""

    chain_sha256: str
    security_level: str  # tee | strongbox
    level: str  # L2 | L3
    level_reason: str  # attested | attested_biometric_only
    model: str | None  # attested brand and model, only when the phone shares them
    root: str
    attestation_version: int
    # #1706: every certificate's serial (hex, leaf first), kept so the key is checked against a newer
    # revocation snapshot each time it is used. Serials are public numbers of Google's and the phone maker's
    # certificates, not the person's.
    serials: tuple[str, ...] = ()


@dataclass(frozen=True)
class _Leaf:
    """The phone-made certificate, read leniently: some Keymaster versions encode it in ways a strict X.509
    parser refuses (Google's own StrongBox test vector does), so only what is checked is taken out of it."""

    tbs: bytes  # the signed bytes exactly as sent
    sig_alg: str
    signature: bytes
    spki: bytes
    serial: int
    key_description: bytes


def _tlv(buf: bytes, pos: int) -> tuple[int, int, int]:
    """(tag, content start, end) of the definite-length BER element at pos."""
    if pos + 2 > len(buf):
        raise AttestationError("malformed", "the attested certificate is truncated")
    tag, first = buf[pos], buf[pos + 1]
    start = pos + 2
    if first < 0x80:
        length = first
    else:
        n = first & 0x7F
        if n == 0 or n > 4 or start + n > len(buf):
            raise AttestationError("malformed", "the attested certificate has a bad length")
        length = int.from_bytes(buf[start:start + n], "big")
        start += n
    if start + length > len(buf):
        raise AttestationError("malformed", "the attested certificate is truncated")
    return tag, start, start + length


def _parse_leaf(der: bytes) -> _Leaf:
    tag, content, end = _tlv(der, 0)
    tbs_tag, _, tbs_end = _tlv(der, content)
    if tag != 0x30 or end != len(der) or tbs_tag != 0x30:
        raise AttestationError("malformed", "the attested certificate is not an X.509 certificate")
    try:
        cert, rest = ber_decode(der, asn1Spec=rfc5280.Certificate())
    except PyAsn1Error as exc:
        raise AttestationError("malformed", "the attested certificate is not an X.509 certificate") from exc
    if rest:
        raise AttestationError("malformed", "the attested certificate has trailing bytes")
    tbs = cert["tbsCertificate"]
    found = [bytes(e["extnValue"]) for e in (tbs["extensions"] if tbs["extensions"].hasValue() else [])
             if str(e["extnID"]) == OID_KEY_DESCRIPTION.dotted_string]
    if len(found) != 1:
        raise AttestationError("malformed", "the first certificate must hold exactly one key attestation statement")
    return _Leaf(tbs=der[content:tbs_end], sig_alg=str(cert["signatureAlgorithm"]["algorithm"]),
                 signature=cert["signature"].asOctets(), spki=der_encode(tbs["subjectPublicKeyInfo"]),
                 serial=int(tbs["serialNumber"]), key_description=found[0])


def _verify_signed(issuer: x509.Certificate, tbs: bytes, sig_alg: str, signature: bytes) -> None:
    kind, digest = SIG_ALGS.get(sig_alg, (None, None))
    key = issuer.public_key()
    try:
        if kind == "ec" and isinstance(key, ec.EllipticCurvePublicKey):
            key.verify(signature, tbs, ec.ECDSA(digest()))
        elif kind == "rsa" and isinstance(key, rsa.RSAPublicKey):
            key.verify(signature, tbs, padding.PKCS1v15(), digest())
        else:
            raise AttestationError("chain_untrusted", "a certificate uses a signature algorithm this box does not accept")
    except InvalidSignature as exc:
        raise AttestationError("chain_untrusted", "the attestation chain's signatures do not link up") from exc


def _spki(key) -> bytes:
    return key.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)


def load_roots(path: Path = SHIPPED_ROOTS) -> tuple[Root, ...]:
    doc = json.loads(path.read_text())
    out = []
    for r in doc.get("roots") or []:
        cert = x509.load_pem_x509_certificate(str(r["pem"]).encode())
        out.append(Root(str(r.get("name") or cert.subject.rfc4514_string())[:100], _spki(cert.public_key())))
    return tuple(out)


def load_revoked(path: Path = SHIPPED_STATUS) -> frozenset[str]:
    """Revoked serial numbers, lowercase hex. A missing or broken file is an error, never an empty list."""
    from .approver_keys import load_revoked as _load  # one reader for enrolment and for each use (#1706)

    return _load(path)


def _serial_keys(cert: x509.Certificate) -> set[str]:
    # Google publishes lowercase hex; a few early entries look decimal, so both spellings are checked.
    return {format(cert.serial_number, "x"), str(cert.serial_number)}


def _has(alist, name: str) -> bool:
    return alist[name].hasValue()


def _int(alist, name: str) -> int | None:
    v = alist[name]
    return int(v) if v.hasValue() else None


def _ints(alist, name: str) -> set[int]:
    v = alist[name]
    return {int(x) for x in v} if v.hasValue() else set()


def _text(alist, name: str) -> str | None:
    v = alist[name]
    if not v.hasValue():
        return None
    return bytes(v).decode("utf-8", "replace").strip()[:50] or None


def _packages(sw) -> set[str]:
    raw = sw["attestationApplicationId"]
    if not raw.hasValue():
        return set()
    try:
        app, rest = ber_decode(bytes(raw), asn1Spec=_ApplicationId())
    except PyAsn1Error as exc:
        raise AttestationError("malformed", "the attested app id is malformed") from exc
    if rest:
        raise AttestationError("malformed", "the attested app id has trailing bytes")
    return {bytes(p["package_name"]).decode("utf-8", "replace") for p in app["package_infos"]}


def _check_chain(leaf: _Leaf, certs: list[x509.Certificate], roots: tuple[Root, ...], revoked: frozenset[str],
                 now: datetime) -> str:
    """The leaf is signed by certs[0], each CA certificate by the next, and the last carries a bundled root key;
    returns the root's name. The leaf's validity dates are not checked: Android sets fixed placeholders there
    (1970 to 2106 in Google's own test vectors); its key and statement are checked by the caller."""
    if {format(leaf.serial, "x"), str(leaf.serial)} & revoked:
        raise AttestationError("revoked", "a certificate in this phone's attestation chain was revoked by Google")
    for i, cert in enumerate(certs):
        if _serial_keys(cert) & revoked:
            raise AttestationError("revoked", "a certificate in this phone's attestation chain was revoked by Google")
        try:
            ca = cert.extensions.get_extension_for_class(x509.BasicConstraints).value.ca
        except x509.ExtensionNotFound:
            ca = False
        if not ca:
            # Stops a key the phone legitimately attested from signing a second, forged "leaf" for itself.
            raise AttestationError("chain_untrusted", "a certificate that signs another one is not a CA certificate")
        try:
            cert.extensions.get_extension_for_oid(OID_KEY_DESCRIPTION)
            raise AttestationError("chain_untrusted", "the attestation statement may only sit in the first certificate")
        except x509.ExtensionNotFound:
            pass
        if i < len(certs) - 1 and not (cert.not_valid_before_utc <= now <= cert.not_valid_after_utc):
            # The root is trusted by its key (Google reissued it with new dates and phones send old copies),
            # so only the intermediates expire here.
            raise AttestationError("chain_untrusted", "a certificate in the chain is expired or not yet valid")
    _verify_signed(certs[0], leaf.tbs, leaf.sig_alg, leaf.signature)
    for child, issuer in zip(certs, certs[1:], strict=False):
        try:
            child.verify_directly_issued_by(issuer)
        except (ValueError, TypeError, InvalidSignature) as exc:
            raise AttestationError("chain_untrusted", "the attestation chain's signatures do not link up") from exc
    top = _spki(certs[-1].public_key())
    for root in roots:
        if hmac.compare_digest(top, root.spki):
            return root.name
    raise AttestationError("unknown_root", "the attestation chain does not end at a trusted Google root")


def verify_android(chain: list[bytes], *, challenge: bytes, public_key_der: bytes, roots: tuple[Root, ...],
                   revoked: frozenset[str], now: datetime, packages: tuple[str, ...] = DEFAULT_PACKAGES) -> Attested:
    """Raises AttestationError unless `chain` (leaf first, DER) proves a hardware-bound, biometric-per-use
    P-256 signing key for `public_key_der`, made for `challenge` by the OneMind app on a verified phone."""
    if not 2 <= len(chain) <= MAX_CHAIN or any(not c or len(c) > MAX_CERT_BYTES for c in chain):
        raise AttestationError("malformed", f"send the attestation chain as 2 to {MAX_CHAIN} certificates")
    if not roots:
        raise AttestationError("unknown_root", "this box has no trusted attestation roots")
    leaf = _parse_leaf(chain[0])
    try:
        certs = [x509.load_der_x509_certificate(c) for c in chain[1:]]
    except ValueError as exc:
        raise AttestationError("malformed", "a certificate in the chain is not DER X.509") from exc
    root_name = _check_chain(leaf, certs, roots, revoked, now)

    try:
        key = serialization.load_der_public_key(leaf.spki)
    except (ValueError, TypeError) as exc:
        raise AttestationError("wrong_key", "the attested key is unreadable") from exc
    if not isinstance(key, ec.EllipticCurvePublicKey) or not isinstance(key.curve, ec.SECP256R1):
        raise AttestationError("wrong_key", "the attested key is not an EC P-256 key")
    if not hmac.compare_digest(_spki(key), public_key_der):
        raise AttestationError("wrong_key", "the attestation is for another key than the one being registered")
    try:
        kd, rest = ber_decode(leaf.key_description, asn1Spec=KeyDescription())
    except PyAsn1Error as exc:
        # Includes a newer statement with fields this gateway does not know: refused until an update reads them.
        raise AttestationError("malformed", "this box cannot read the phone's key attestation statement") from exc
    if rest:
        raise AttestationError("malformed", "the key attestation statement has trailing bytes")

    version = int(kd["attestationVersion"])
    if version < MIN_ATTESTATION_VERSION:
        raise AttestationError("too_old", "this phone's key attestation is too old to prove where the key lives")
    att_level, km_level = int(kd["attestationSecurityLevel"]), int(kd["keymasterSecurityLevel"])
    if att_level not in SECURITY_LEVELS or km_level not in SECURITY_LEVELS:
        raise AttestationError("software_key", "the key is not kept in the phone's secure hardware")
    if not hmac.compare_digest(bytes(kd["attestationChallenge"]), challenge):
        raise AttestationError("wrong_challenge", "the attestation was made for another enrolment")

    hw, sw = kd["teeEnforced"], kd["softwareEnforced"]  # only what the secure hardware enforces counts
    if _int(hw, "origin") != ORIGIN_GENERATED:
        raise AttestationError("exportable", "the key was not generated inside the phone's secure hardware "
                                             "(an imported key may exist elsewhere)")
    if PURPOSE_SIGN not in _ints(hw, "purpose") or _int(hw, "algorithm") != ALGORITHM_EC \
            or _int(hw, "ecCurve") not in (None, CURVE_P256):
        raise AttestationError("wrong_key", "the attested key is not a P-256 signing key")
    if _has(hw, "allApplications") or _has(sw, "allApplications"):
        raise AttestationError("wrong_key", "the attested key is shared with every app")
    if _has(hw, "noAuthRequired") or _has(sw, "noAuthRequired") or _int(hw, "userAuthType") is None:
        raise AttestationError("no_user_auth", "the key can sign without a fingerprint, face or PIN")
    if _has(hw, "authTimeout") or _has(sw, "authTimeout"):
        raise AttestationError("no_user_auth", "one unlock lets the key sign for a while; it must ask every time")
    auth = _int(hw, "userAuthType") or 0
    if not auth & AUTH_BIOMETRIC:
        raise AttestationError("no_biometric", "the key does not ask for a fingerprint or face")
    rot = hw["rootOfTrust"]
    if not rot.hasValue():
        raise AttestationError("boot_unverified", "the attestation does not say how the phone booted")
    if int(rot["verifiedBootState"]) != BOOT_VERIFIED or not bool(rot["deviceLocked"]):
        raise AttestationError("boot_unverified", "the phone did not boot a verified system with a locked bootloader")
    owners = _packages(sw)
    if not owners or not owners & set(packages):
        raise AttestationError("wrong_app", "the key was not made by the OneMind app")

    biometric_only = auth == AUTH_BIOMETRIC
    brand, model = _text(hw, "attestationIdBrand"), _text(hw, "attestationIdModel")
    digest = hashlib.sha256()
    for c in chain:
        digest.update(len(c).to_bytes(4, "big") + c)
    return Attested(chain_sha256="sha256:" + digest.hexdigest(), security_level=SECURITY_LEVELS[km_level],
                    level="L3" if biometric_only else "L2",
                    level_reason="attested_biometric_only" if biometric_only else "attested",
                    model=" ".join(x for x in (brand, model) if x) or None, root=root_name,
                    attestation_version=version,
                    serials=(format(leaf.serial, "x"), *(format(c.serial_number, "x") for c in certs)))
