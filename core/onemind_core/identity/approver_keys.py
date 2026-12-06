# SPDX-License-Identifier: Apache-2.0
"""Device-bound approver keys (#702): a P-256 key held by the owner's phone signs an approval.

The phone keeps the private key in its keystore (Android Keystore / StrongBox, iOS Secure Enclave)
behind a biometric prompt; the gateway keeps only the public key. Signing reuses the §12.4
approve-options challenge, so expiry and single use are the same rows a passkey uses. Pure
functions here; state and audit live in service.py.

Why a domain-separated payload rather than the bare challenge: the key may only ever produce a
signature that says "approve action X with plan Y", so a signature can never be lifted into
another protocol, and the phone can show exactly what it is signing.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
from pathlib import Path
from typing import Literal

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
from pydantic import BaseModel, Field

# hardware-attested: a verified Android Key Attestation chain (android_attestation.py, #1697) proves the key
#   was made in secure hardware, needs a biometric on every use and belongs to the OneMind app; it earns L2,
#   or L3 when only a biometric unlocks it;
# hardware-reported: the phone app says the key is in secure hardware, unverified (L1);
# software: the key lives in app storage (L1).
KEY_KINDS = ("hardware-attested", "hardware-reported", "software")
KeyKind = Literal["hardware-attested", "hardware-reported", "software"]
PAYLOAD_TAG = "onemind-approve-v1"
# Approve and remember from the phone (permissions follow-up to #1684): its own tag, so a signature over a
# plain approval can never be lifted into making a standing rule, and the reverse.
REMEMBER_TAG = "onemind-approve-remember-v1"
MAX_ACTIVE_PER_USER = 10
# The revocation snapshot android_attestation.py checks at enrolment; read here too (stdlib only, so the gateway
# does not load the attestation parser at start-up) to check an enrolled key again each time it is used (#1706).
STATUS_FILE = Path(__file__).resolve().parent / "android-attestation-status.json"
LEVEL_RANK = {"L1": 1, "L2": 2, "L3": 3}


def load_revoked(path: Path = STATUS_FILE) -> frozenset[str]:
    """The revoked certificate serials in Google's attestation status snapshot (lower-case, as listed)."""
    doc = json.loads(path.read_text())
    return frozenset(str(s).strip().lower() for s in doc["revoked"])


def serials_text(serials: tuple[str, ...] | list[str]) -> str | None:
    """What the row keeps: the chain's serials, hex, comma-separated (None when there are none)."""
    return ",".join(serials) or None


def revoked_serial(att_serials: str | None, revoked: frozenset[str]) -> bool:
    """A serial of this chain is on the revocation list, in hex or decimal (Google lists both forms)."""
    for s in (att_serials or "").split(","):
        s = s.strip().lower()
        if not s:
            continue
        try:
            dec = str(int(s, 16))
        except ValueError:
            return True  # a row this code did not write: never trust it above L1
        if s in revoked or dec in revoked:
            return True
    return False


def acting_level(key_kind: str, level: str | None, att_serials: str | None, revoked: frozenset[str]) -> tuple[int, str | None]:
    """(the level a phone key acts at now, why it was lowered or None). A key acts above L1 only when a verified
    Android Key Attestation recorded L2 or L3 (#1697), its chain's serials were kept (v9) and none of them is on
    the current revocation snapshot (#1706). Keys enrolled before v9 have no serials: L1 until enrolled again."""
    have = LEVEL_RANK.get(level or "", 1)
    if have < 2 or key_kind != "hardware-attested":
        return 1, None
    if not att_serials:
        return 1, "enrol_again"
    if revoked_serial(att_serials, revoked):
        return 1, "revoked"
    return have, None


class ApproverKeyError(ValueError):
    """The public key or signature is malformed or does not verify."""


class DeviceSignature(BaseModel):
    """An approver key's ECDSA P-256 / SHA-256 signature over approve-options' `device_payload`."""

    key_id: str = Field(max_length=40)
    challenge: str = Field(max_length=128, description="The approve-options challenge (base64url) that was signed.")
    signature: str = Field(max_length=200, description="base64url; ASN.1 DER (Android, iOS) or raw r||s (64 bytes).")


def _unb64(value: str) -> bytes:
    s = value.strip().replace("+", "-").replace("/", "_").rstrip("=")
    try:
        return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))
    except (binascii.Error, ValueError) as exc:
        raise ApproverKeyError("not base64") from exc


def unb64(value: str) -> bytes:
    """base64url (or base64) to bytes; ApproverKeyError on anything else."""
    return _unb64(value)


def legacy_reason(key_kind: str) -> str:
    """Why a key without a verified attestation is L1 (shown with the key)."""
    return "software" if key_kind == "software" else "not_attested"


def parse_public_key(value: str) -> tuple[bytes, str]:
    """(SubjectPublicKeyInfo DER, "sha256:<hex>" fingerprint) of a base64 P-256 public key."""
    der = _unb64(value)
    try:
        key = serialization.load_der_public_key(der)
    except (ValueError, TypeError) as exc:
        raise ApproverKeyError("public_key must be a SubjectPublicKeyInfo (DER, base64url)") from exc
    if not isinstance(key, ec.EllipticCurvePublicKey) or not isinstance(key.curve, ec.SECP256R1):
        raise ApproverKeyError("public_key must be an EC P-256 key")
    canon = key.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    return canon, "sha256:" + hashlib.sha256(canon).hexdigest()


def signing_payload(challenge: str, action_id: str, action_sha256: str, plan_sha256: str | None) -> bytes:
    """What the phone signs (UTF-8): tag, action id, action hash, plan hash ("-" when none), challenge."""
    return "\n".join((PAYLOAD_TAG, action_id, action_sha256, plan_sha256 or "-", challenge)).encode()


def remember_payload(challenge: str, action_id: str, action_sha256: str, plan_sha256: str | None,
                     rule_sha256: str, summary_sha256: str) -> bytes:
    """What the phone signs to approve AND remember (UTF-8): the plain payload's lines plus the hash of the rule
    the gateway built and the hash of the exact summary text the phone showed before the biometric prompt."""
    return "\n".join((REMEMBER_TAG, action_id, action_sha256, plan_sha256 or "-", rule_sha256, summary_sha256,
                      challenge)).encode()


def verify(public_key_der: bytes, payload: bytes, signature: str) -> None:
    """Raises ApproverKeyError unless `signature` is a valid ECDSA SHA-256 signature of payload."""
    sig = _unb64(signature)
    key = serialization.load_der_public_key(public_key_der)
    if not isinstance(key, ec.EllipticCurvePublicKey):
        raise ApproverKeyError("stored approver key is not an EC key")
    candidates = [sig]
    if len(sig) == 64:  # WebCrypto / raw r||s
        candidates.append(encode_dss_signature(int.from_bytes(sig[:32], "big"), int.from_bytes(sig[32:], "big")))
    for der in candidates:
        try:
            key.verify(der, payload, ec.ECDSA(hashes.SHA256()))
            return
        except (InvalidSignature, ValueError):
            continue
    raise ApproverKeyError("device signature does not verify")
