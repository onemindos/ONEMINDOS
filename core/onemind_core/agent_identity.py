# SPDX-License-Identifier: Apache-2.0
"""MH-4: sender identity of the Synadia Agent Protocol (v0.3.1 §13), checked and used by the gateway.

In plain words: a NATS key is an Ed25519 key pair. The seed ("SU...") stays with its holder and the
public half ("U...") is what the owner registers. An agent that implements §13 signs its service
registration (`id_sig`, §13.10) and every heartbeat (the `Agent-Sender` header, §13.11) with its seed.
The gateway checks those signatures against the key the owner registered, so a signal reads as
*verified* only when the key holder made it. Anything else is a *claimed* identity: shown, never
trusted (§13.1: "A receiver MUST NOT grant anything on a claimed identity"). The hub signs every
prompt it sends the same way (§13.5, §13.6), with the gateway's own NATS seed.

The signed inputs and the header are the spec's, byte for byte; core/tests/test_agent_identity.py
checks them against the upstream known-answer vectors (synadia-ai/synadia-agents
test-fixtures/identity). Only form (a) of §13.7.1 is accepted (`sub` equals the arrival subject):
the hub imports agent subjects without renaming them and uses no account_token_position export.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import re
import secrets
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from .natsconf import _crc16, is_user_public_nkey

SENDER_HEADER = "Agent-Sender"
REPLAY_WINDOW = timedelta(seconds=30)  # §13.7 default skew
MAX_NONCES_PER_USER = 256  # signed messages one key may have inside the window; more fail closed
Trust = Literal["verified", "claimed"]

_ACCOUNT = re.compile(r"A[A-Z2-7]{55}|[A-Za-z0-9_-]+|\$G")
_NKEY = re.compile(r"[A-Z2-7]{56}")
_NONCE = re.compile(r"[A-Za-z0-9_-]{1,64}")
_SIG = re.compile(r"[A-Za-z0-9_-]{86}")  # 64 bytes, base64url without padding
_USER, _ACCOUNT_PREFIX = 20 << 3, 0  # nkeys PrefixByteUser, PrefixByteAccount


class SenderRejected(ValueError):
    """§13.7: 400 for a malformed header, 401 for a signature that fails (tampering or replay), 403 for a
    valid signature by a key this receiver does not accept. Never downgraded to a claim."""

    def __init__(self, code: int, reason: str):
        super().__init__(reason)
        self.code = code


@dataclass(frozen=True)
class Sender:
    account: str
    user: str
    trust: Trust


def _public_bytes(nkey: object, prefix: int) -> bytes | None:
    if not isinstance(nkey, str) or not _NKEY.fullmatch(nkey):
        return None
    raw = base64.b32decode(nkey)  # 56 characters = 35 bytes: prefix, 32-byte key, CRC-16
    if raw[0] != prefix or _crc16(raw[:-2]) != int.from_bytes(raw[-2:], "little"):
        return None
    return raw[1:33]


def valid_account(account: object) -> bool:
    """§13.3: an account NKEY, a configuration-file account name, or `$G`. A 56-character name that
    starts with A must pass the NKEY check (prefix byte and CRC)."""
    if not isinstance(account, str) or not _ACCOUNT.fullmatch(account):
        return False
    return not (len(account) == 56 and account[0] == "A") or _public_bytes(account, _ACCOUNT_PREFIX) is not None


def verify(user: object, message: bytes, sig: object) -> bool:
    """An Ed25519 signature (base64url, no padding) by the user NKEY over message."""
    raw = _public_bytes(user, _USER)
    if raw is None or not isinstance(sig, str) or not _SIG.fullmatch(sig):
        return False
    try:
        Ed25519PublicKey.from_public_bytes(raw).verify(base64.urlsafe_b64decode(sig + "=="), message)
    except (InvalidSignature, ValueError, binascii.Error):
        return False
    return True


def sender_input(account: str, user: str, subject: str, ts: str, nonce: str, payload: bytes) -> bytes:
    """§13.6.1: the bytes an Agent-Sender `sig` covers. Never sent."""
    digest = hashlib.sha256(payload).hexdigest()
    return f"AGENT-SENDER-V1\n{account}\n{user}\n{subject}\n{ts}\n{nonce}\n{digest}\n".encode()


def id_input(user: str, account: str, agent: str, owner: str, prompt_subject: str) -> bytes:
    """§13.10: the bytes a registration's `id_sig` covers. Never sent."""
    return f"AGENT-ID-V1\n{user}\n{account}\n{agent}\n{owner}\n{prompt_subject}\n".encode()


def _line(value: object) -> bool:
    return isinstance(value, str) and bool(value) and "\n" not in value


def _ts(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None and parsed.utcoffset() == timedelta(0) else None


def parse_header(value: str) -> dict | None:
    """§13.5.1. None: absent (a header with an unknown `v`). Raises SenderRejected(400) when malformed."""
    try:
        header = json.loads(value)
    except (ValueError, RecursionError):
        raise SenderRejected(400, "Agent-Sender is not JSON") from None
    if not isinstance(header, dict) or type(header.get("v")) is not int:  # v is the number 1, never "1"
        raise SenderRejected(400, "Agent-Sender needs a numeric v")
    if header["v"] != 1:
        return None
    if not valid_account(header.get("account")) or not is_user_public_nkey(header.get("user")):
        raise SenderRejected(400, "Agent-Sender needs an account and a user NKEY")
    shapes = {"name": lambda v: isinstance(v, str), "sub": _line, "ts": lambda v: _ts(v) is not None,
              "nonce": lambda v: isinstance(v, str) and _NONCE.fullmatch(v) is not None,
              "sig": lambda v: isinstance(v, str) and _SIG.fullmatch(v) is not None}
    if any(name in header and not ok(header[name]) for name, ok in shapes.items()):
        raise SenderRejected(400, "Agent-Sender has a field of the wrong shape")
    if "sig" in header and not all(name in header for name in ("sub", "ts", "nonce")):
        raise SenderRejected(400, "a signed Agent-Sender needs sub, ts and nonce")
    return header


class SenderVerifier:
    """§13.7 for one receiver: the signature, the arrival subject, the ts window and each (user, nonce)
    once. Only the key the caller expects is checked further, so the nonce set holds registered keys only."""

    def __init__(self, clock: Callable[[], datetime], window: timedelta = REPLAY_WINDOW):
        self.clock, self.window = clock, window
        self._seen: dict[str, dict[str, datetime]] = {}  # user -> nonce -> when the nonce may be forgotten
        self._lock = threading.Lock()

    def classify(self, header: str | None, subject: str, payload: bytes, *, user: str) -> Sender | None:
        """None: no sender (absent). A Sender: claimed (no sig) or verified. Raises SenderRejected."""
        parsed = parse_header(header) if header is not None else None
        if parsed is None:
            return None
        if "sig" not in parsed:
            return Sender(parsed["account"], parsed["user"], "claimed")
        if parsed["user"] != user:
            raise SenderRejected(403, "signed by a key this receiver does not accept")
        if parsed["sub"] != subject:
            raise SenderRejected(401, "signed for another subject")
        now, ts = self.clock().astimezone(UTC), _ts(parsed["ts"])
        if abs(now - ts) > self.window:
            raise SenderRejected(401, "outside the replay window")
        signed = sender_input(parsed["account"], user, parsed["sub"], parsed["ts"], parsed["nonce"], payload)
        if not verify(user, signed, parsed["sig"]):
            raise SenderRejected(401, "the signature does not verify")
        with self._lock:
            seen = {n: until for n, until in self._seen.get(user, {}).items() if until >= now}
            self._seen[user] = seen
            if parsed["nonce"] in seen:
                raise SenderRejected(401, "replayed")
            if len(seen) >= MAX_NONCES_PER_USER:
                raise SenderRejected(401, "too many signed messages from this key inside the window")
            seen[parsed["nonce"]] = ts + self.window
        return Sender(parsed["account"], user, "verified")


def sender_header(sign: Callable[[bytes], bytes], user: str, account: str, subject: str, payload: bytes,
                  now: datetime, *, name: str | None = None, nonce: str | None = None) -> str:
    """§13.5/§13.6: a signed Agent-Sender value (compact JSON, the field order of the spec's vectors)."""
    ts = now.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    nonce = nonce or secrets.token_urlsafe(16)  # 22 characters of [A-Za-z0-9_-], the size of a NUID
    sig = base64.urlsafe_b64encode(sign(sender_input(account, user, subject, ts, nonce, payload))).rstrip(b"=")
    fields = {"v": 1, "account": account, "user": user, **({"name": name} if name else {}),
              "sub": subject, "ts": ts, "nonce": nonce, "sig": sig.decode()}
    return json.dumps(fields, separators=(",", ":"), ensure_ascii=False)


def verified_registration(info: object) -> tuple[str, str] | None:
    """(user NKEY, prompt subject) of one `$SRV.INFO.agents` record whose `id_sig` verifies (§13.10).
    None: not an agents record, or a claim (no id_sig, or one that fails)."""
    if not isinstance(info, dict) or info.get("name") != "agents" or not isinstance(info.get("metadata"), dict):
        return None
    meta, endpoints = info["metadata"], info.get("endpoints")
    prompt = next((e.get("subject") for e in endpoints if isinstance(e, dict) and e.get("name") == "prompt"),
                  None) if isinstance(endpoints, list) else None
    user, account, agent, owner = (meta.get(k) for k in ("user_nkey", "account", "agent", "owner"))
    if not (_line(agent) and _line(owner) and _line(prompt) and valid_account(account)):
        return None
    if not verify(user, id_input(user, account, agent, owner, prompt), meta.get("id_sig")):
        return None
    return user, prompt
