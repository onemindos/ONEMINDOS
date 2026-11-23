# SPDX-License-Identifier: Apache-2.0
"""The logic of a person's connections (#775). Routes: routers/connections.py.

Rules the code keeps:
- A key only ever arrives sealed, and only ever leaves in the check request to its provider. No
  answer, log line, audit entry or error message carries it (errors name fields, never values).
- Records are found by (person, id): another person's connection is 404, as if it did not exist.
- Only a person connects, checks or disconnects; an agent is refused before anything is read.
- States: needs-sign-in (the provider refused the key at the last check), live (a check succeeded
  within STALE_AFTER), stale (older than that, or never checked).
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import httpx

from ..appsecrets.crypto import SealedInputError, StoreKey
from ..audit import AuditLog
from ..auth import Principal
from ..errors import ApiError
from .providers import PROVIDERS
from .store import ConnectionRow, ConnectionsRepository

STALE_AFTER = timedelta(hours=24)
MAX_PER_PERSON = 50
KEY_MIN, KEY_MAX = 8, 4096
CONNECT_ROLES = frozenset({"owner", "adult"})


def sealed_context(provider: str) -> str:
    """AAD of the sealed form: a key sealed for one provider cannot be replayed into another."""
    return f"onemind/connections/{provider}"


def _aad(row: ConnectionRow) -> bytes:
    return "\x00".join(("onemind/connections/v1", row.person_id, row.id, row.provider)).encode("utf-8")


def _aware(t: datetime | None) -> datetime | None:
    return t.replace(tzinfo=UTC) if t is not None and t.tzinfo is None else t


def _iso(t: datetime | None) -> str | None:
    return _aware(t).isoformat() if t is not None else None


class ConnectionsService:
    def __init__(self, repo: ConnectionsRepository, key: StoreKey, audit: AuditLog, clock: Callable[[], datetime]):
        self.repo, self.key, self.audit, self.clock = repo, key, audit, clock
        self.transport: httpx.BaseTransport | None = None  # tests answer for the provider

    def person_only(self, p: Principal, attempted: str, *, connect: bool = False) -> None:
        """Refuse (403, audited as authz.denied) anyone but a person, and for connect a person who may not."""
        if p.kind != "person":
            reason, why = (("owner_approval_required", "an agent cannot connect an account; the person connects it in Settings")
                           if connect else ("person_only", "connections belong to a person; an agent cannot see or change them"))
        elif connect and p.role not in CONNECT_ROLES:
            reason, why = "role", f"role {p.role} cannot connect accounts"
        else:
            return
        self.audit.append("authz.denied", p.as_dict(), None, {"attempted": attempted, "reason": "permission_denied"})
        raise ApiError(403, "permission_denied", why, reason=reason)

    # ---- reading -----------------------------------------------------------------------------
    def view(self, row: ConnectionRow) -> dict:
        last_sync = _aware(row.last_sync_at)
        if row.needs_sign_in:
            state = "needs-sign-in"
        elif last_sync is not None and self.clock() - last_sync <= STALE_AFTER:
            state = "live"
        else:
            state = "stale"
        provider = PROVIDERS.get(row.provider)
        return {
            "id": row.id, "provider": row.provider, "provider_name": provider.name if provider else row.provider,
            "label": row.label, "state": state, "created_at": _iso(row.created_at), "last_sync_at": _iso(last_sync),
            "last_check_at": _iso(row.last_check_at), "last_error": row.last_error,
        }

    def listing(self, p: Principal) -> dict:
        self.person_only(p, "list connections")
        return {
            "connections": [self.view(r) for r in self.repo.mine(p.id)],
            "providers": [{"id": v.id, "name": v.name} for v in PROVIDERS.values()],
            "stale_after_s": int(STALE_AFTER.total_seconds()),
        }

    def _mine(self, p: Principal, connection_id: str) -> ConnectionRow:
        self.person_only(p, "use a connection")
        row = self.repo.one(p.id, connection_id)
        if row is None:
            raise ApiError(404, "not_found", "no such connection")
        return row

    def get(self, p: Principal, connection_id: str) -> dict:
        return self.view(self._mine(p, connection_id))

    # ---- connecting --------------------------------------------------------------------------
    def connect(self, p: Principal, provider: str, label: str | None, sealed: dict,
                idempotency_key: str | None = None) -> tuple[dict, bool]:
        """The new connection and True, or for a repeated Idempotency-Key the first one and False."""
        self.person_only(p, "connect an account", connect=True)
        if idempotency_key and (first := self.repo.by_idempotency_key(p.id, idempotency_key)) is not None:
            return self.view(first), False
        if provider not in PROVIDERS:
            raise ApiError(422, "conflict", f"provider must be one of {sorted(PROVIDERS)}")
        key = self._open(sealed, provider)
        if len(self.repo.mine(p.id)) >= MAX_PER_PERSON:
            raise ApiError(409, "conflict", f"at most {MAX_PER_PERSON} connections per person")
        row = ConnectionRow(
            id="con_" + os.urandom(8).hex(), person_id=p.id, provider=provider,
            label=(label or "").strip() or PROVIDERS[provider].name, key_id=self.key.key_id,
            created_at=self.clock(), needs_sign_in=False, idempotency_key=idempotency_key,
        )
        row.nonce, row.ciphertext = self.key.encrypt(key.encode("utf-8"), _aad(row))
        self.repo.add(row)
        self.audit.append("connection.connected", p.as_dict(), data={"connection_id": row.id, "provider": provider})
        return self.view(row), True

    def _open(self, sealed: dict, provider: str) -> str:
        try:
            doc = json.loads(self.key.open_sealed(sealed, sealed_context(provider)))
        except SealedInputError as exc:
            raise ApiError(422, "conflict", f"sealed: {exc}") from None
        except ValueError:
            raise ApiError(422, "conflict", "sealed: the opened form is not JSON") from None
        key = doc.get("key") if isinstance(doc, dict) else None
        if not isinstance(key, str) or not KEY_MIN <= len(key) <= KEY_MAX or any(c.isspace() or not c.isprintable() for c in key):
            raise ApiError(422, "conflict", f"sealed: key must be {KEY_MIN} to {KEY_MAX} printable characters without spaces")
        return key

    # ---- checking ----------------------------------------------------------------------------
    def check(self, p: Principal, connection_id: str) -> dict:
        row = self._mine(p, connection_id)
        provider = PROVIDERS.get(row.provider)
        ok, refused, error = False, False, None
        if provider is None:
            error = "unknown_provider"
        else:
            key = self.key.decrypt(row.nonce, row.ciphertext, _aad(row)).decode("utf-8")
            try:
                with httpx.Client(transport=self.transport, timeout=httpx.Timeout(10, connect=5),
                                  follow_redirects=False, trust_env=False) as http:
                    status = http.get(provider.check_url, headers=provider.headers(key)).status_code
            except httpx.HTTPError:
                error = "unreachable"  # never the exception text: it may carry request details
            else:
                ok, refused = 200 <= status < 300, status in (401, 403)
                error = None if ok else ("key_refused" if refused else f"provider_status_{status}")
        self.repo.record_check(row.id, self.clock(), ok=ok, needs_sign_in=refused, error=error)
        out = self.get(p, connection_id)
        self.audit.append("connection.checked", p.as_dict(), data={"connection_id": row.id, "provider": row.provider,
                                                                   "state": out["state"], "error": error})
        return out

    # ---- disconnecting -----------------------------------------------------------------------
    def disconnect(self, p: Principal, connection_id: str) -> dict:
        row = self._mine(p, connection_id)
        self.repo.remove(p.id, row.id)
        self.audit.append("connection.disconnected", p.as_dict(), data={"connection_id": row.id, "provider": row.provider})
        return {"id": row.id, "removed": True}
