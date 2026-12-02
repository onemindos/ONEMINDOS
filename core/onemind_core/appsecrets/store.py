# SPDX-License-Identifier: Apache-2.0
"""Tables of the app secret store (feature `secrets`, docs/leap/core/PLUMBING.md §3).

- `secrets_values`: the current value of each (app, Secret, key), AES-256-GCM ciphertext only.
- `secrets_staged`: values an owner entered for an `app.configure` action that is not decided
  yet. They become current only when that action is approved; a denied or expired action's rows
  are purged.

No column ever holds a plaintext value. `fingerprint` is a keyed HMAC tag (crypto.StoreKey).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import DateTime, Integer, LargeBinary, String, delete, select, update
from sqlalchemy.orm import Mapped, mapped_column

from ..ledger import Base
from ..store import FeatureSchema, SqlRepository

SCHEMA = FeatureSchema("secrets")


class SecretValueRow(Base):
    __tablename__ = "secrets_values"
    app_id: Mapped[str] = mapped_column(String(59), primary_key=True)
    name: Mapped[str] = mapped_column(String(253), primary_key=True)
    key: Mapped[str] = mapped_column(String(253), primary_key=True)
    ciphertext: Mapped[bytes] = mapped_column(LargeBinary)
    nonce: Mapped[bytes] = mapped_column(LargeBinary)
    key_id: Mapped[str] = mapped_column(String(40))
    version: Mapped[int] = mapped_column(Integer)
    source: Mapped[str] = mapped_column(String(16))  # owner | generated
    fingerprint: Mapped[str] = mapped_column(String(40))
    action_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    updated_by: Mapped[str | None] = mapped_column(String(200), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class StagedSecretRow(Base):
    __tablename__ = "secrets_staged"
    action_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(253), primary_key=True)
    key: Mapped[str] = mapped_column(String(253), primary_key=True)
    app_id: Mapped[str] = mapped_column(String(59), index=True)
    op: Mapped[str] = mapped_column(String(16))  # set | generate | clear
    ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    nonce: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    key_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    fingerprint: Mapped[str | None] = mapped_column(String(40), nullable=True)
    created_by: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


@dataclass(frozen=True)
class StoredValue:
    """One encrypted value as read from the database (still ciphertext)."""

    name: str
    key: str
    ciphertext: bytes
    nonce: bytes
    key_id: str
    version: int
    source: str
    fingerprint: str
    updated_at: datetime
    updated_by: str | None


@dataclass(frozen=True)
class StagedValue:
    name: str
    key: str
    op: str
    ciphertext: bytes | None
    nonce: bytes | None
    key_id: str | None
    fingerprint: str | None


@dataclass(frozen=True)
class NewValue:
    """A value to write: ciphertext made for `version` by the service."""

    name: str
    key: str
    ciphertext: bytes
    nonce: bytes
    key_id: str
    version: int
    source: str
    fingerprint: str


class _Taken(Exception):
    """Rolls back commit_new when a name is already in use."""


class SecretsRepository(SqlRepository):
    def metadata(self, app_id: str, key: str, after: str, limit: int) -> list[tuple[str, int, datetime]]:
        with self.db.session() as s:
            rows = s.execute(select(SecretValueRow.name, SecretValueRow.version, SecretValueRow.updated_at).where(
                SecretValueRow.app_id == app_id, SecretValueRow.key == key, SecretValueRow.name > after,
            ).order_by(SecretValueRow.name).limit(limit))
            return [(name, version, at) for name, version, at in rows]

    def version(self, app_id: str, name: str, key: str) -> int:
        with self.db.session() as s:
            return s.scalar(select(SecretValueRow.version).where(
                SecretValueRow.app_id == app_id, SecretValueRow.name == name, SecretValueRow.key == key,
            )) or 0

    def compare_and_commit(self, app_id: str, value: NewValue, expected: int, action_id: str,
                           by: str, now: datetime) -> bool:
        """Write a new version and drop staging in one transaction, if the expected version still holds."""
        state = {"ciphertext": value.ciphertext, "nonce": value.nonce, "key_id": value.key_id,
                 "version": value.version, "source": value.source, "fingerprint": value.fingerprint,
                 "action_id": action_id, "updated_by": by, "updated_at": now}
        with self.db.session.begin() as s:
            if expected == 0:
                statement = self.db.insert()(SecretValueRow).values(app_id=app_id, name=value.name, key=value.key, **state)
                statement = statement.on_conflict_do_nothing(index_elements=["app_id", "name", "key"])
            else:
                statement = update(SecretValueRow).where(
                    SecretValueRow.app_id == app_id, SecretValueRow.name == value.name,
                    SecretValueRow.key == value.key, SecretValueRow.version == expected,
                ).values(**state)
            if s.scalar(statement.returning(SecretValueRow.version)) is None:
                return False
            s.execute(delete(StagedSecretRow).where(StagedSecretRow.action_id == action_id))
            return True

    def commit_new(self, app_id: str, values: list[NewValue], action_id: str, by: str, now: datetime) -> list[str]:
        """Add every value as a new entry and drop staging in one transaction, or add none of them.

        Returns the names that were already taken (nothing written), or [] when all were added."""
        taken: list[str] = []
        try:
            with self.db.session.begin() as s:
                for v in values:
                    statement = self.db.insert()(SecretValueRow).values(
                        app_id=app_id, name=v.name, key=v.key, ciphertext=v.ciphertext, nonce=v.nonce, key_id=v.key_id,
                        version=v.version, source=v.source, fingerprint=v.fingerprint, action_id=action_id,
                        updated_by=by, updated_at=now,
                    ).on_conflict_do_nothing(index_elements=["app_id", "name", "key"])
                    if s.scalar(statement.returning(SecretValueRow.version)) is None:
                        taken.append(v.name)
                if taken:
                    raise _Taken
                s.execute(delete(StagedSecretRow).where(StagedSecretRow.action_id == action_id))
        except _Taken:
            return taken
        return []

    def current(self, app_id: str) -> dict[tuple[str, str], StoredValue]:
        with self.db.session() as s:
            rows = s.scalars(select(SecretValueRow).where(SecretValueRow.app_id == app_id)).all()
        return {
            (r.name, r.key): StoredValue(r.name, r.key, r.ciphertext, r.nonce, r.key_id, r.version, r.source,
                                         r.fingerprint, r.updated_at, r.updated_by)
            for r in rows
        }

    def stage(self, action_id: str, app_id: str, rows: list[StagedValue], by: str, now: datetime) -> None:
        with self.db.session.begin() as s:
            for v in rows:
                s.add(StagedSecretRow(
                    action_id=action_id, name=v.name, key=v.key, app_id=app_id, op=v.op,
                    ciphertext=v.ciphertext, nonce=v.nonce, key_id=v.key_id, fingerprint=v.fingerprint,
                    created_by=by, created_at=now,
                ))

    def staged(self, action_id: str) -> list[StagedValue]:
        with self.db.session() as s:
            rows = s.scalars(select(StagedSecretRow).where(StagedSecretRow.action_id == action_id)).all()
        return [StagedValue(r.name, r.key, r.op, r.ciphertext, r.nonce, r.key_id, r.fingerprint) for r in rows]

    def staged_action_ids(self) -> set[str]:
        with self.db.session() as s:
            return set(s.scalars(select(StagedSecretRow.action_id).distinct()).all())

    def drop_staged(self, action_ids: set[str]) -> int:
        if not action_ids:
            return 0
        with self.db.session.begin() as s:
            res = s.execute(delete(StagedSecretRow).where(StagedSecretRow.action_id.in_(action_ids)))
            return res.rowcount or 0

    def commit(
        self, app_id: str, writes: list[NewValue], clears: list[tuple[str, str]], action_id: str | None,
        by: str | None, now: datetime,
    ) -> None:
        """Write new current values, remove cleared ones and drop the action's staged rows, in one transaction."""
        with self.db.session.begin() as s:
            for name, key in clears:
                s.execute(delete(SecretValueRow).where(
                    SecretValueRow.app_id == app_id, SecretValueRow.name == name, SecretValueRow.key == key))
            for v in writes:
                row = s.get(SecretValueRow, (app_id, v.name, v.key))
                if row is None:
                    row = SecretValueRow(app_id=app_id, name=v.name, key=v.key)
                    s.add(row)
                row.ciphertext, row.nonce, row.key_id = v.ciphertext, v.nonce, v.key_id
                row.version, row.source, row.fingerprint = v.version, v.source, v.fingerprint
                row.action_id, row.updated_by, row.updated_at = action_id, by, now
            if action_id is not None:
                s.execute(delete(StagedSecretRow).where(StagedSecretRow.action_id == action_id))
