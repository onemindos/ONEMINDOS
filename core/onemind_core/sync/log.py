# SPDX-License-Identifier: Apache-2.0
"""The change log behind OneMind Sync (D-033, docs/design/SYNC.md).

One append-only table for every app: each accepted change is a row with a gateway-wide sequence
number (the cursor), the app, the owning person, the item id, the item's version, the hub the item
was created on (D-037) and its data (null for a tombstone). An item's current state is its newest
row. A person's feed for an app is their rows after a cursor, so another person's items never reach it.

Pushes are applied under one lock, so sequence numbers commit in order and a reader never skips a row
that commits late: a process lock, plus a PostgreSQL transaction lock when the ledger is PostgreSQL,
so a second gateway process on the same database waits its turn too.
"""

from __future__ import annotations

import hashlib
import json
import threading
from dataclasses import dataclass
from datetime import datetime, timedelta

from pydantic import BaseModel
from sqlalchemy import JSON, Boolean, DateTime, Index, Integer, String, delete, func, select, text
from sqlalchemy.orm import Mapped, mapped_column

from ..errors import ApiError
from ..ledger import Base, iso
from ..store import FeatureSchema, SqlRepository

SCHEMA = FeatureSchema("appsync")
# D-037: every item id is a UUID made on the device, so ids never collide between hubs once hubs share.
# A conflict copy is that UUID plus "-conflict-" and 12 hex characters. Lower case only: one spelling per
# id. Both forms are also valid NATS subject tokens (SYNC.md section 9).
UUID_RE = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
ITEM_RE = rf"^{UUID_RE}(-conflict-[0-9a-f]{{12}})?$"
KEY_RE = r"^[A-Za-z0-9_.:-]{8,80}$"    # one idempotency key per client operation
CURSOR_RE = r"^[0-9]{1,18}$"           # opaque to clients; today the log's sequence number
PUSH_MAX = 100                         # operations in one push
# How long the answer to a key is kept. A device retries within minutes; a phone left off for longer
# than this that sends an old change again gets a conflict copy at worst, never a lost edit.
RECEIPT_DAYS = 30
_LOCK = threading.Lock()
_PG_LOCK = 0x4F4D5359  # "OMSY": the PostgreSQL transaction lock that orders pushes across processes


@dataclass(frozen=True)
class SyncApp:
    """An app on the sync contract: its id (the path segment) and the model of what a client sends."""
    id: str
    record: type[BaseModel]


class SyncChangeRow(Base):
    __tablename__ = "sync_changes"
    __table_args__ = (Index("ix_sync_changes_feed", "app", "owner_id", "seq"),
                      Index("ix_sync_changes_item", "app", "owner_id", "item_id", "seq"),
                      {"sqlite_autoincrement": True})
    seq: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    app: Mapped[str] = mapped_column(String(40))
    owner_id: Mapped[str] = mapped_column(String(200))
    item_id: Mapped[str] = mapped_column(String(64))
    version: Mapped[int] = mapped_column(Integer)
    deleted: Mapped[bool] = mapped_column(Boolean)
    conflict_of: Mapped[str | None] = mapped_column(String(64), nullable=True)
    origin_hub: Mapped[str] = mapped_column(String(200))
    data: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class SyncReceiptRow(Base):
    """What one client operation did, kept so a replay of its key is answered, not applied again."""
    __tablename__ = "sync_receipts"
    __table_args__ = (Index("ix_sync_receipts_age", "created_at"),)
    app: Mapped[str] = mapped_column(String(40), primary_key=True)
    owner_id: Mapped[str] = mapped_column(String(200), primary_key=True)
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    op_hash: Mapped[str] = mapped_column(String(64))
    result: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


def copy_id(item_id: str, key: str) -> str:
    """The id of the conflict copy an operation makes: fixed by its key, so a retry names the same copy.
    A copy of a copy is named from the original UUID, so ids keep one shape however often devices clash."""
    return f"{item_id[:36]}-conflict-{hashlib.sha256(key.encode()).hexdigest()[:12]}"


class SyncLog(SqlRepository):
    def __init__(self, db, hub_id: str):
        super().__init__(db)
        self.hub_id = hub_id[:200]

    def changes(self, app: SyncApp, owner_id: str, cursor: str | None, limit: int) -> tuple[list[dict], bool]:
        """The owner's changes after the cursor, oldest first, and whether more are waiting.

        A cursor past the end of the log was handed out by a log this box no longer has (the box was
        restored from an older backup): 410, and the device reads its feed again from the start."""
        after = int(cursor) if cursor else 0
        with self.db.session() as s:
            if after and after > (s.scalar(select(func.max(SyncChangeRow.seq))) or 0):
                raise ApiError(410, "expired", "this cursor is newer than the box's change log; sync again from "
                                               "the start (no cursor)", reason="cursor_expired")
            rows = list(s.scalars(select(SyncChangeRow).where(
                SyncChangeRow.app == app.id, SyncChangeRow.owner_id == owner_id, SyncChangeRow.seq > after,
            ).order_by(SyncChangeRow.seq).limit(limit + 1)))
        return [self._view(r) for r in rows[:limit]], len(rows) > limit

    @staticmethod
    def _view(r: SyncChangeRow) -> dict:
        data = None if r.deleted else {**(r.data or {}), "id": r.item_id, "updated_at": iso(r.changed_at)}
        return {"cursor": str(r.seq), "item_id": r.item_id, "version": r.version, "deleted": r.deleted,
                "conflict_of": r.conflict_of, "origin_hub": r.origin_hub, "changed_at": iso(r.changed_at),
                "data": data}

    def push(self, app: SyncApp, owner_id: str, ops: list[dict], now: datetime) -> list[dict]:
        """Apply each operation once, in order, in one transaction. A stale base never overwrites:
        an edit becomes a conflict copy next to the newer item, a delete is dropped."""
        keys = [o["key"] for o in ops]
        if len(set(keys)) != len(keys):
            raise ApiError(422, "conflict", "each operation in a push needs its own key", reason="duplicate_key")
        results = []
        with _LOCK, self.db.session.begin() as s:
            if self.db.engine.dialect.name == "postgresql":
                s.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": _PG_LOCK})
            s.execute(delete(SyncReceiptRow).where(SyncReceiptRow.created_at < now - timedelta(days=RECEIPT_DAYS)))
            for op in ops:
                op_hash = hashlib.sha256(json.dumps(op, sort_keys=True, default=str).encode()).hexdigest()
                seen = s.get(SyncReceiptRow, (app.id, owner_id, op["key"]))
                if seen is not None:
                    if seen.op_hash != op_hash:
                        raise ApiError(409, "conflict", f"key {op['key']} was already used for a different change",
                                       reason="key_reused")
                    results.append({**seen.result, "replayed": True})
                    continue
                result = self._apply(s, app, owner_id, op, now)
                s.add(SyncReceiptRow(app=app.id, owner_id=owner_id, key=op["key"], op_hash=op_hash,
                                     result=result, created_at=now))
                s.flush()
                results.append({**result, "replayed": False})
        return results

    def _apply(self, s, app: SyncApp, owner_id: str, op: dict, now: datetime) -> dict:
        item_id, base, delete_ = op["item_id"], op["base_version"], op["op"] == "delete"
        cur = s.scalars(select(SyncChangeRow).where(
            SyncChangeRow.app == app.id, SyncChangeRow.owner_id == owner_id, SyncChangeRow.item_id == item_id,
        ).order_by(SyncChangeRow.seq.desc()).limit(1)).first()
        version = cur.version if cur else None

        def write(iid: str, v: int, origin: str, conflict_of: str | None = None) -> None:
            s.add(SyncChangeRow(app=app.id, owner_id=owner_id, item_id=iid, version=v, deleted=delete_,
                                conflict_of=conflict_of, origin_hub=origin,
                                data=None if delete_ else op["data"], changed_at=now))

        if delete_ and (cur is None or cur.deleted):
            return {"key": op["key"], "status": "applied", "item_id": item_id, "version": version or 0, "conflict_of": None}
        if base == version:
            # The hub an item was created on stays with it for life (D-037); a new item is created here.
            write(item_id, (version or 0) + 1, cur.origin_hub if cur is not None else self.hub_id)
            return {"key": op["key"], "status": "applied", "item_id": item_id, "version": (version or 0) + 1,
                    "conflict_of": None}
        if delete_:  # someone changed it since this device saw it: the newer edit stays
            return {"key": op["key"], "status": "conflict", "item_id": item_id, "version": version, "conflict_of": None}
        copy = copy_id(item_id, op["key"])
        # The copy is new, unless this key's receipt has aged out and the same change came back: then the
        # copy is written again as its next version, never as a second version 1.
        had = s.scalar(select(func.max(SyncChangeRow.version)).where(
            SyncChangeRow.app == app.id, SyncChangeRow.owner_id == owner_id, SyncChangeRow.item_id == copy)) or 0
        write(copy, had + 1, self.hub_id, conflict_of=item_id)
        return {"key": op["key"], "status": "conflict", "item_id": copy, "version": had + 1, "conflict_of": item_id}
