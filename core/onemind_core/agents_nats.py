# SPDX-License-Identifier: Apache-2.0
"""#627: which AI agents may use the hub's NATS bus, and as whom (natsconf.py, account AGENTS).

In plain words: an agent that wants to talk on the bus (the Synadia Agent Protocol: answer prompts,
send status and a heartbeat) needs its own NATS *user*. The owner registers the agent's public key
(an nkey "U..."; the agent keeps the seed and it never reaches the gateway). The gateway then writes
one AGENTS user for it into the accounts file, and the hub's NATS reloads, exactly as it does when a
node joins. Replacing or removing that key closes its gateway grants and needs live broker readback.

Candidates may announce their presence and ask about admission. The current approved registration
enables the agent protocol and scoped requests. Neither state grants event, asset, node or audit
subjects or JetStream access.
Only `agent:<token>` principals with a one-token name qualify (natsconf.AGENT_TOKEN_RE).

MH-3: the owner may bind the key to the Synadia subjects a stock plugin uses (harness, owner label,
instance), so the broker pins the key, not the third subject token, to the agent. The principal stays
`agent:<token>`, chosen by OneMind; the gateway maps subject to key to principal. A key registered
without a binding (every key from before MH-3) keeps `agents.*.<token>.*.*`, and its approval hash
is unchanged, so existing grants keep working. No two keys may hold overlapping subjects.
"""

from __future__ import annotations

import threading
from dataclasses import asdict
from datetime import UTC, datetime

from sqlalchemy import DateTime, String, and_, or_, select, update
from sqlalchemy.orm import Mapped, mapped_column

from .audit import AuditLog
from .auth import Principal
from .errors import ApiError
from .ledger import Base, iso
from .natsconf import (AGENT_TOKEN_RE, AGENTS_ACCOUNT, LOBBY_HARNESS, AgentBinding, AgentUser,
                       agent_subjects_overlap, is_user_public_nkey)
from .store import Database

__all__ = ["AgentNatsKeyRow", "AgentNatsKeys", "agent_token", "agent_users", "binding_of", "disconnect_pending"]


class AgentNatsKeyRow(Base):
    """Feature "agents" (agent_principals.SCHEMA): a new table, so create_all adds it at this shape."""
    __tablename__ = "agents_nats_keys"
    principal_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    nkey: Mapped[str] = mapped_column(String(56))
    added_by: Mapped[str] = mapped_column(String(100))
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # MH-3 (agent_discovery schema step 3): all three set, or all None for the pre-MH-3 token binding.
    harness: Mapped[str | None] = mapped_column(String(63), nullable=True)
    owner_label: Mapped[str | None] = mapped_column(String(64), nullable=True)
    instance: Mapped[str | None] = mapped_column(String(64), nullable=True)


def binding_of(row: AgentNatsKeyRow) -> AgentBinding | None:
    """The approved subject binding of a key row; None is the pre-MH-3 `agents.*.<token>.*.*` grant."""
    if row.harness is None and row.owner_label is None and row.instance is None:
        return None
    return AgentBinding(row.harness, row.owner_label, row.instance)  # a half-set row raises: fail closed


class AgentNatsRevocation(Base):
    __tablename__ = "agents_nats_revocations"
    principal_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    nkey: Mapped[str] = mapped_column(String(56), primary_key=True)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


def _pending_revocations(pid: str):
    return select(AgentNatsRevocation.nkey).where(AgentNatsRevocation.principal_id == pid,
                                                AgentNatsRevocation.confirmed_at.is_(None))


def disconnect_pending(db: Database, principal_id: str) -> bool:
    """An earlier broker registration cannot be trusted to have disconnected yet."""
    with db.session() as session:
        return session.scalar(_pending_revocations(principal_id).limit(1)) is not None


def agent_token(principal_id: str) -> str:
    """`agent:hermes` -> `hermes`. Anything else (a static id, a dotted name) has no NATS user."""
    if not isinstance(principal_id, str) or not principal_id.startswith("agent:"):
        raise ValueError("only an agent:<name> principal gets a NATS user")
    return _token(principal_id)


def _token(principal_id: str) -> str:
    token = principal_id[len("agent:"):]
    if not AGENT_TOKEN_RE.match(token):
        raise ValueError("a NATS agent name is one token of a-z, 0-9, '_' and '-' (no dots)")
    return token


def agent_users(db: Database, now: datetime | None = None) -> list[AgentUser]:
    """Every registered agent key, for natsconf.write_accounts (FabricService.write_accounts)."""
    with db.session() as s:
        rows = list(s.scalars(select(AgentNatsKeyRow).order_by(AgentNatsKeyRow.principal_id)))
    return [_broker_user(db, row, now or datetime.now(UTC)) for row in rows]


def _broker_user(db: Database, row: AgentNatsKeyRow, now: datetime) -> AgentUser:
    from .agent_discovery import active_join, registration

    grant = active_join(db, row.principal_id)
    admitted = (grant.registration == registration(row) if grant is not None
                else _legacy_admission(db, row, now))
    return AgentUser(_token(row.principal_id), row.nkey, admitted=admitted, binding=binding_of(row))


def _legacy_admission(db: Database, row: AgentNatsKeyRow, now: datetime) -> bool:
    from .agent_discovery import AgentJoinRow
    from .identity.models import TokenRow, UserRow

    # Preserve an explicit owner-issued credential that predates registration. A stale approved
    # grant, revoked token, app credential, or an adult's personal agent cannot open this exception.
    if disconnect_pending(db, row.principal_id):
        return False
    with db.session() as session:
        if session.get(AgentJoinRow, row.principal_id) is not None:
            return False
        return session.scalar(select(TokenRow.id).outerjoin(UserRow, TokenRow.owner_user_id == UserRow.id).where(
            TokenRow.kind == "agent", TokenRow.principal_id == row.principal_id, TokenRow.source == "api",
            TokenRow.created_at <= row.added_at, TokenRow.revoked_at.is_(None),
            or_(TokenRow.expires_at.is_(None), TokenRow.expires_at > now),
            or_(and_(UserRow.role == "owner", UserRow.disabled.is_(False)),
                and_(TokenRow.owner_user_id.is_(None), TokenRow.created_by == row.added_by)),
        ).limit(1)) is not None


class AgentNatsKeys:
    """The owner's register and remove operations. `apply` rewrites the accounts file (or is None
    when this box has no hub NATS); it raises OSError when the file cannot be written."""

    def __init__(self, db: Database, audit: AuditLog, clock, apply=None, confirm=None):
        self.db, self.audit, self.clock, self.apply = db, audit, clock, apply
        self.confirm = confirm
        self._lock = threading.RLock()

    def _deny(self, p: Principal, what: str) -> ApiError:
        self.audit.append("authz.denied", p.as_dict(), None, {"attempted": what, "reason": "permission_denied"})
        return ApiError(403, "permission_denied", f"{p.kind}/{p.role} may not {what}")

    @staticmethod
    def _pid(name: str) -> tuple[str, str]:
        try:
            return name, agent_token(name)
        except ValueError as exc:
            raise ApiError(422, "conflict", str(exc)) from None

    def _row(self, pid: str) -> AgentNatsKeyRow | None:
        with self.db.session() as s:
            return s.get(AgentNatsKeyRow, pid)

    def view(self, pid: str) -> dict:
        row = self._row(pid)
        token = _token(pid)
        user = _broker_user(self.db, row, self.clock()) if row else None
        binding = binding_of(row) if row else None
        with self.db.session() as session:
            checks = list(session.scalars(select(AgentNatsRevocation.confirmed_at).where(
                AgentNatsRevocation.principal_id == pid)))
        return {
            "id": pid,
            "account": AGENTS_ACCOUNT,
            "nkey": row.nkey if row else None,
            "added_at": iso(row.added_at) if row else None,
            "inbox_prefix": f"_INBOX_{token}",
            "binding": asdict(binding) if binding else None,
            "subjects": user.subjects() if user else [],
            "request_subject": user.request_subject() if user else None,
            "tools": [],  # talk is not power: tools come only from MCP grants, which start empty
            "disconnect_confirmed": all(check is not None for check in checks) if checks else None,
        }

    @staticmethod
    def _unwritable() -> ApiError:
        return ApiError(503, "unavailable", "the NATS accounts file could not be written; try again",
                        reason="nats_accounts_unwritable")

    def rewrite(self) -> None:
        if self.apply is None:
            return
        try:
            self.apply()
        except OSError:
            raise self._unwritable() from None

    def confirm_pending(self, pid: str) -> bool | None:
        """Retry pending cutoffs even if a prior attempt already wrote the desired config."""
        with self._lock:
            with self.db.session() as session:
                pending = set(session.scalars(_pending_revocations(pid)))
            if not pending:
                return None
            if self.confirm is None:
                self.rewrite()
                return False
            try:
                confirmed = self.confirm(pending)
            except OSError:
                raise self._unwritable() from None
            if confirmed:
                with self.db.session.begin() as session:
                    session.execute(update(AgentNatsRevocation).where(AgentNatsRevocation.principal_id == pid,
                        AgentNatsRevocation.nkey.in_(pending)).values(confirmed_at=self.clock()))
            return confirmed

    def _retire(self, session, row: AgentNatsKeyRow) -> None:
        from .identity.models import TokenRow

        session.merge(AgentNatsRevocation(principal_id=row.principal_id, nkey=row.nkey, confirmed_at=None))
        session.execute(update(TokenRow).where(TokenRow.principal_id == row.principal_id, TokenRow.kind == "agent",
            TokenRow.revoked_at.is_(None)).values(revoked_at=self.clock(), prev_hash=None))

    def get(self, p: Principal, name: str) -> dict:
        if not p.is_owner:
            raise self._deny(p, "read an agent NATS key")
        pid, _ = self._pid(name)
        return self.view(pid)

    def validate_set(self, p: Principal, name: str, nkey: str) -> str:
        """Owner only, a one-token agent name (not the lobby) and a valid user key; checked before any
        step-up is asked."""
        if not p.is_owner:
            raise self._deny(p, "set an agent NATS key")
        pid, token = self._pid(name)
        self._check_key(token, nkey)
        return pid

    @staticmethod
    def _check_key(token: str, nkey: str) -> None:
        if token == LOBBY_HARNESS:  # MH-6: agents.*.lobby.*.* is where unknown keys wait (agent_lobby.py)
            raise ApiError(422, "conflict", "The name lobby is reserved for agents waiting for approval.")
        if not is_user_public_nkey(nkey):
            raise ApiError(422, "conflict", "nkey: a NATS user public key (U followed by 55 base32 characters)")

    def saved_key(self, pid: str) -> str | None:
        row = self._row(pid)
        return row.nkey if row is not None else None

    def set(self, p: Principal, name: str, nkey: str, binding: AgentBinding | None = None, *,
            via: str | None = None) -> dict:
        """Save the key, then write the accounts file. The save is audited on its own: a failed write
        leaves the key saved but not yet with the broker, and the 503 says so (PUT it again to retry)."""
        self.validate_set(p, name, nkey)
        return self._set(p.id, p.as_dict(), name, nkey, binding, via=via)

    def join_approved(self, name: str, nkey: str, binding: AgentBinding, approver: dict) -> dict:
        """MH-12: register the key of an app whose install the owner just approved (actions.py checked the
        approver is the owner). Same overlap and broker rules as set(); the audit names the approver."""
        return self._set(str(approver.get("id")), approver, name, nkey, binding)

    def _set(self, by_id: str, by: dict, name: str, nkey: str, binding: AgentBinding | None, *,
             via: str | None = None) -> dict:
        pid, token = self._pid(name)
        self._check_key(token, nkey)
        wanted = AgentUser(token, nkey, binding=binding)
        with self._lock:
            with self.db.session.begin() as session:
                row = session.get(AgentNatsKeyRow, pid, with_for_update=True)
                changed = row is None or row.nkey != nkey
                if row is not None and not changed and binding_of(row) != binding:
                    # The same key keeps its broker user, so its old subjects could stay live: a new
                    # binding needs a removal with a confirmed broker cutoff first (or a new key).
                    raise ApiError(409, "conflict", "Remove this agent's key before binding it to other subjects.",
                                   reason="agent_binding_changed")
                if changed:
                    if session.scalar(select(AgentNatsKeyRow.principal_id).where(AgentNatsKeyRow.nkey == nkey)):
                        raise ApiError(409, "conflict", "This NATS key already belongs to another agent.")
                    for other in session.scalars(select(AgentNatsKeyRow).where(AgentNatsKeyRow.principal_id != pid)):
                        if agent_subjects_overlap(wanted, AgentUser(_token(other.principal_id), other.nkey,
                                                                    binding=binding_of(other))):
                            raise ApiError(409, "conflict", f"These bus subjects overlap {other.principal_id}'s.",
                                           reason="agent_subjects_taken")
                    if session.scalar(select(AgentNatsRevocation.nkey).where(AgentNatsRevocation.nkey == nkey,
                                      AgentNatsRevocation.confirmed_at.is_(None)).limit(1)):
                        raise ApiError(409, "conflict", "Confirm this key's previous broker removal first.")
                    if row is not None:
                        self._retire(session, row)
                    session.merge(AgentNatsKeyRow(principal_id=pid, nkey=nkey, added_by=by_id, added_at=self.clock(),
                                                  harness=binding.harness if binding else None,
                                                  owner_label=binding.owner if binding else None,
                                                  instance=binding.instance if binding else None))
            if changed:
                self.audit.append("agent.nats_key_set", by, None,
                                  {"agent": pid, "nkey": nkey, "saved": True, "approval": via,
                                   "binding": asdict(binding) if binding else None})
            try:
                if self.confirm_pending(pid) is None:
                    self.rewrite()
            except ApiError as exc:
                if exc.status != 503:
                    raise
                raise ApiError(503, "unavailable", "the key is saved, but the NATS accounts file could not be "
                               "written, so the broker does not have it yet; send the same key again to retry",
                               reason="nats_accounts_unwritable") from None
            return self.view(pid)

    def revoke(self, pid: str, why: str) -> bool | None:
        """An agent identity ended: drop its NATS user and confirm the broker cut it off. None when the
        id never had a NATS user and nothing is pending; else whether the broker confirmed the cutoff."""
        try:
            agent_token(pid)
        except ValueError:
            return None
        if self._row(pid) is None and not disconnect_pending(self.db, pid):
            return None
        return self.remove(None, pid, why=why)["disconnect_confirmed"]

    def remove(self, p: Principal | None, name: str, *, why: str = "removed") -> dict:
        """Drop the key and rewrite the file. `p` None is the gateway itself (an agent cancel)."""
        if p is not None and not p.is_owner:
            raise self._deny(p, "remove an agent NATS key")
        pid, _ = self._pid(name)
        with self._lock:
            with self.db.session.begin() as session:
                row = session.get(AgentNatsKeyRow, pid, with_for_update=True)
                if row is not None:
                    self._retire(session, row)
                    session.delete(row)
            if row is not None:  # the gateway grant is gone even if the broker write fails below
                self.audit.append("agent.nats_key_removed", p.as_dict() if p else None, None, {"agent": pid, "why": why})
            if self.confirm_pending(pid) is None:
                self.rewrite()
            return self.view(pid)
