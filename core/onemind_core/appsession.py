# SPDX-License-Identifier: Apache-2.0
"""The app-host session credential (endpoint audit 2026-12-06, QUALITY-a-l #7).

POST /v1/auth/app-session used to copy the caller's own bearer token (a 60-minute sign-in token, or an API
token) into a cookie that covered the whole box domain for 12 hours. Anything that could read that cookie
held the person's full API credential.

The cookie now carries its own credential, `om_app_<sealed>`:

- **Sealed by the box.** AES-256-GCM under a key that never leaves the box (`app-session.key`, 0600, made
  once). Inside: the sign-in credential it stands for, the box domain it was issued for, an id and an
  expiry. Nobody without the key can read, forge or edit it.
- **App hosts only.** Only the app proxy opens it (proxy.gateway_session_resolver). The gateway's API never
  accepts it: an `om_` token the identity service does not know is "not signed in", so it is not an API
  bearer, on the gateway host or anywhere else.
- **Short-lived.** TTL_S (one hour, under the 12 hours before), and never longer than the sign-in it stands
  for: each request checks the inner sign-in again, so signing out, a disabled account or an expired
  session closes every app at once.
- **Only on the box's own app names.** The browser sends it only to the box domain it was set for, and only
  the proxy of this box's app hosts reads it.
- **Revocable.** DELETE /v1/auth/app-session revokes the one the browser holds (the id is remembered until
  it would have expired anyway); signing out revokes all of them, as above.
"""

from __future__ import annotations

import base64
import json
import secrets
import threading
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .keyfile import create_once

PREFIX = "om_app_"
TTL_S = 3600
_AAD = b"onemind-app-session-v1"
_MAX_LEN = 4096


def load_key(path: Path) -> bytes:
    """32 random bytes (hex, file mode 0600), created once (keyfile.create_once)."""
    try:
        key = bytes.fromhex(path.read_text().strip())
    except FileNotFoundError:
        path.parent.mkdir(parents=True, exist_ok=True)
        key = secrets.token_bytes(32)
        if not create_once(path, key.hex().encode()):
            key = bytes.fromhex(path.read_text().strip())
    if len(key) != 32:
        raise ValueError(f"{path.name} must hold 32 bytes")
    return key


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


class AppSessions:
    def __init__(self, key: bytes, clock: Callable[[], datetime]):
        self._aead = AESGCM(key)
        self.clock = clock
        self._revoked: dict[str, float] = {}  # id -> expiry (epoch seconds)
        self._lock = threading.Lock()

    def _now(self) -> float:
        return self.clock().timestamp()

    def mint(self, credential: str, domain: str | None) -> tuple[str, int]:
        """(cookie value, lifetime in seconds) for this sign-in credential on this box domain."""
        exp = int(self._now()) + TTL_S
        body = json.dumps({"t": credential, "d": domain, "e": exp, "j": secrets.token_hex(8)},
                          separators=(",", ":")).encode()
        nonce = secrets.token_bytes(12)
        return PREFIX + _b64(nonce + self._aead.encrypt(nonce, body, _AAD)), TTL_S

    def _open(self, value: str) -> dict | None:
        if not value.startswith(PREFIX) or len(value) > _MAX_LEN:
            return None
        try:
            raw = _unb64(value[len(PREFIX):])
            body = json.loads(self._aead.decrypt(raw[:12], raw[12:], _AAD))
        except (ValueError, InvalidTag, UnicodeError):
            return None
        if not isinstance(body, dict) or not isinstance(body.get("t"), str) or not isinstance(body.get("e"), int):
            return None
        return body

    def credential(self, value: str) -> str | None:
        """The sign-in credential this cookie stands for, when it is genuine, current and not revoked; else None
        (not signed in)."""
        body = self._open(value)
        if body is None or body["e"] <= self._now():
            return None
        with self._lock:
            if body.get("j") in self._revoked:
                return None
        return body["t"]

    def revoke(self, value: str) -> bool:
        body = self._open(value)
        if body is None:
            return False
        now = self._now()
        with self._lock:
            self._revoked = {j: e for j, e in self._revoked.items() if e > now}  # forget what expired anyway
            self._revoked[str(body.get("j"))] = float(body["e"])
        return True
