# SPDX-License-Identifier: Apache-2.0
"""Table of a person's connections (feature `connections`, docs/leap/core/PLUMBING.md §3).

`connections_accounts` holds one row per connection: whose it is, the provider, the key as
AES-256-GCM ciphertext (never plaintext) and what the last check found. Disconnect deletes the row,
so the key and everything known about the connection go together.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, LargeBinary, String, delete, select
from sqlalchemy.orm import Mapped, mapped_column

from ..ledger import Base
from ..store import FeatureSchema, SqlRepository

SCHEMA = FeatureSchema("connections")


class ConnectionRow(Base):
    __tablename__ = "connections_accounts"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    person_id: Mapped[str] = mapped_column(String(200), index=True)
    provider: Mapped[str] = mapped_column(String(40))
    label: Mapped[str] = mapped_column(String(80))
    ciphertext: Mapped[bytes] = mapped_column(LargeBinary)
    nonce: Mapped[bytes] = mapped_column(LargeBinary)
    key_id: Mapped[str] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_check_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(String(40), nullable=True)
    needs_sign_in: Mapped[bool] = mapped_column(Boolean, default=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(200), nullable=True)


class ConnectionsRepository(SqlRepository):
    def mine(self, person_id: str) -> list[ConnectionRow]:
        with self.db.session() as s:
            q = select(ConnectionRow).where(ConnectionRow.person_id == person_id).order_by(ConnectionRow.created_at, ConnectionRow.id)
            return list(s.scalars(q).all())

    def one(self, person_id: str, connection_id: str) -> ConnectionRow | None:
        with self.db.session() as s:
            row = s.get(ConnectionRow, connection_id)
        return row if row is not None and row.person_id == person_id else None

    def by_idempotency_key(self, person_id: str, key: str) -> ConnectionRow | None:
        with self.db.session() as s:
            q = select(ConnectionRow).where(ConnectionRow.person_id == person_id, ConnectionRow.idempotency_key == key)
            return s.scalars(q).first()

    def add(self, row: ConnectionRow) -> None:
        with self.db.session.begin() as s:
            s.add(row)

    def record_check(self, connection_id: str, now: datetime, *, ok: bool, needs_sign_in: bool, error: str | None) -> None:
        with self.db.session.begin() as s:
            row = s.get(ConnectionRow, connection_id)
            if row is None:
                return
            row.last_check_at, row.last_error = now, error
            if ok:
                row.last_sync_at, row.needs_sign_in = now, False
            elif needs_sign_in:
                row.needs_sign_in = True

    def remove(self, person_id: str, connection_id: str) -> bool:
        with self.db.session.begin() as s:
            res = s.execute(delete(ConnectionRow).where(ConnectionRow.id == connection_id, ConnectionRow.person_id == person_id))
            return bool(res.rowcount)
