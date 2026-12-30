# SPDX-License-Identifier: Apache-2.0
"""The app-host session credential (endpoint audit 2026-12-06, QUALITY-a-l #7).

POST /v1/auth/app-session used to copy the caller's own bearer token (a 60-minute sign-in token, or an API
token) into a cookie that covered the whole box domain for 12 hours. Anything that could read that cookie
held the person's full API credential.

The cookie now carries its own credential, `om_app_<sealed>`:

- **Sealed by the box.** AES-256-GCM under a key that never leaves the box (`app-session.key`, 0600, made
  once). Inside: the sign-in it stands for, the box domain it was issued for, an id and an expiry. Nobody
  without the key can read, forge or edit it.
- **It stands for one of two sign-ins.** A token sign-in (the command line, the phone and desktop apps) is
  sealed as that token. A browser sign-in is sealed as the *id* of its session (SealedSession), never its
  cookie, the cookie's hash or its CSRF value. The id alone signs nobody in: only an id that came out of a
  credential sealed here is looked up (IdentityService.app_session).
- **App hosts only.** Only the app proxy opens it (proxy.gateway_session_resolver). The gateway's API never
  accepts it: an `om_` token the identity service does not know is "not signed in", so it is not an API
  bearer, on the gateway host or anywhere else.
- **Short-lived.** TTL_S (one hour, under the 12 hours before), and never longer than the sign-in it stands
  for: each request checks the inner sign-in again, so signing out, a disabled account or an expired
  session closes every app at once. For a browser sign-in, open WebSockets and running answers are checked
  again too (proxy.sign_in_watch).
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
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .keyfile import create_once

PREFIX = "om_app_"
TTL_S = 3600
_AAD = b"onemind-app-session-v1"
_MAX_LEN = 4096
COOKIE = "onemind_session"
# Without TLS (development and tests) the browser's own session cookie is called onemind_session too
# (identity/service.py), and on one host name either would replace the other: the app cookie has its own name there.
COOKIE_WITHOUT_TLS = "onemind_app_session"


@dataclass(frozen=True)
class SealedSession:
    """A browser session, named by its id. It comes from this module or from the request of that session itself
    (routers/net.py), never from something a client sent."""

    id: str
    hour_over: bool = False  # the credential's own hour has passed (asked for only by an open WebSocket)
    screen_epoch: str | None = None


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
    def __init__(self, key: bytes, clock: Callable[[], datetime], cookie: str = COOKIE):
        self._aead = AESGCM(key)
        self.clock = clock
        self.cookie = cookie  # the name of the app-host cookie on this box
        self._revoked: dict[str, float] = {}  # id -> expiry (epoch seconds)
        self._lock = threading.Lock()

    def _now(self) -> float:
        return self.clock().timestamp()

    def mint(self, credential: str | SealedSession, domain: str | None, *, screen_host: str | None = None) -> tuple[str, int]:
        """(cookie value, lifetime in seconds) for this sign-in on this box domain. There is no credential for
        no sign-in: an empty one raises."""
        stands_for = {"s": credential.id} if isinstance(credential, SealedSession) else {"t": credential}
        if not all(stands_for.values()):
            raise ValueError("an app session stands for a sign-in; there is none here")
        if screen_host is not None and (not isinstance(credential, SealedSession) or not credential.screen_epoch):
            raise ValueError("screen app requires a browser session")
        exp = int(self._now()) + TTL_S
        if screen_host is not None:
            stands_for.update(h=screen_host, g=credential.screen_epoch)
        body = json.dumps({**stands_for, "d": domain, "e": exp, "j": secrets.token_hex(8)},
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
        if not isinstance(body, dict) or not isinstance(body.get("e"), int):
            return None
        if [k for k in ("t", "s") if isinstance(body.get(k), str) and body[k]] not in (["t"], ["s"]):
            return None  # exactly one sign-in, never an empty one
        return body

    def credential(self, value: str, *, past_hour: bool = False, host: str | None = None,
                   screen_only: bool = False) -> str | SealedSession | None:
        """The sign-in this cookie stands for (a token, or a browser session by id), when it is genuine, current and
        not revoked; else None (not signed in). `past_hour` also answers for one whose hour is over, and says so:
        only the check of a connection that is already open asks for that."""
        body = self._open(value)
        if body is None:
            return None
        if "h" in body and (body["h"] != host or not body.get("g")):
            return None
        if screen_only and "h" not in body:
            return None
        hour_over = body["e"] <= self._now()
        if hour_over and not past_hour:
            return None
        with self._lock:
            if body.get("j") in self._revoked:
                return None
        return SealedSession(body["s"], hour_over, body.get("g")) if "s" in body else body["t"]

    def of_browser(self, value: str) -> bool:
        """Whether this cookie was sealed for a browser sign-in, also once it is over or cleared. What a cookie stands
        for never changes, so a check that comes later cannot mistake a browser's request for one with nothing to ask."""
        return "s" in (self._open(value) or {})

    def revoke(self, value: str) -> bool:
        body = self._open(value)
        if body is None:
            return False
        now = self._now()
        with self._lock:
            self._revoked = {j: e for j, e in self._revoked.items() if e > now}  # forget what expired anyway
            self._revoked[str(body.get("j"))] = float(body["e"])
        return True
