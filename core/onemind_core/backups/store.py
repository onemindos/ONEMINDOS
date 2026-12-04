# SPDX-License-Identifier: Apache-2.0
"""Backups tables on the shared ledger database (docs/leap/core/PLUMBING.md §3).

Destinations, runs, restores and the emergency kit's state. Snapshots and verifications live in
the restic repositories and the agent's state; the gateway asks the agent for them. No table holds
a credential or a key: destination secrets go straight to the agent's 0600 files, the owner key
exists only in the one response that shows it.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from sqlalchemy import JSON, BigInteger, Boolean, DateTime, String, Text, delete, inspect, select, text, update
from sqlalchemy.engine import Connection
from sqlalchemy.orm import Mapped, mapped_column

from ..ledger import Base, iso, utc
from ..store import FeatureSchema, SqlRepository

SCHEMA = FeatureSchema("backups")


@SCHEMA.step(2, "widen backup byte counters to BIGINT on PostgreSQL")
def _backups_v2(conn: Connection) -> None:
    if conn.dialect.name != "postgresql":  # SQLite INTEGER already stores 64-bit values.
        return

    inspector = inspect(conn)
    # create_all has already created any missing tables with BIGINT columns.
    for table, name in (("backups_runs", "bytes_added"), ("backups_content_tier", "size_bytes")):
        columns = {column["name"]: column["type"] for column in inspector.get_columns(table)}
        if not isinstance(columns[name], BigInteger):
            conn.execute(text(f"ALTER TABLE {table} ALTER COLUMN {name} TYPE BIGINT"))

CopyCadence = Literal["every_backup", "hourly", "daily", "weekly", "manual"]
DEFAULT_COPY_CADENCE: CopyCadence = "manual"


@SCHEMA.step(3, "store the owner's sovereign copy cadence per destination")
def _backups_v3(conn) -> None:
    from sqlalchemy import inspect, text

    if "copy_cadence" not in {c["name"] for c in inspect(conn).get_columns("backups_destinations")}:
        conn.execute(text("ALTER TABLE backups_destinations ADD COLUMN copy_cadence VARCHAR(16) "
                          "NOT NULL DEFAULT 'manual'"))


class DestinationRow(Base):
    __tablename__ = "backups_destinations"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    kind: Mapped[str] = mapped_column(String(8))  # usb | box | rest | s3
    label: Mapped[str] = mapped_column(String(80))
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)
    append_only: Mapped[bool] = mapped_column(Boolean, default=False)
    config: Mapped[dict] = mapped_column(JSON)  # never credentials
    copy_cadence: Mapped[CopyCadence] = mapped_column(String(16), server_default=DEFAULT_COPY_CADENCE)
    action_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class RunRow(Base):
    __tablename__ = "backups_runs"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    action_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    reason: Mapped[str] = mapped_column(String(16))
    destination_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    state: Mapped[str] = mapped_column(String(16))  # running | succeeded | partial | failed | refused
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    units: Mapped[list] = mapped_column(JSON)
    hooks: Mapped[list] = mapped_column(JSON)
    bytes_added: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)


class RestoreRow(Base):
    __tablename__ = "backups_restores"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    action_id: Mapped[str] = mapped_column(String(36))
    snapshot_id: Mapped[str] = mapped_column(String(64))
    scope: Mapped[dict] = mapped_column(JSON)
    mode: Mapped[str] = mapped_column(String(10))
    target: Mapped[str] = mapped_column(String(16))
    state: Mapped[str] = mapped_column(String(20))
    plan: Mapped[dict] = mapped_column(JSON)
    pre_restore_snapshot_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    health_gate: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    steps: Mapped[list] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)


class KitRow(Base):
    __tablename__ = "backups_kit"
    id: Mapped[str] = mapped_column(String(8), primary_key=True)  # always "kit"
    state: Mapped[str] = mapped_column(String(12))  # issued | confirmed
    fingerprint: Mapped[str] = mapped_column(String(32))
    challenge: Mapped[dict] = mapped_column(JSON)  # group indices and salted hashes, never the key
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    attempts: Mapped[int] = mapped_column(default=0)


class KitLockRow(Base):
    """Wrong tries of the printed kit at the box's console (D-028). One row, id "console"; a new table, so
    create_all adds it to an existing database. A lock only ever delays the next try: it deletes nothing."""
    __tablename__ = "backups_kit_lock"
    id: Mapped[str] = mapped_column(String(16), primary_key=True)
    fails: Mapped[int] = mapped_column(default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ContentTierRow(Base):
    """An app whose re-downloadable content (spec.backup.content) the owner chose to back up (BAK-03).

    A new table, so create_all adds it to an existing database; no row means the tier is off."""
    __tablename__ = "backups_content_tier"
    app_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    size_bytes: Mapped[int] = mapped_column(BigInteger)  # what the owner was shown when switching it on
    action_id: Mapped[str] = mapped_column(String(36))
    enabled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class NodeAppRow(Base):
    """An app that runs on a worker machine (Market 3.0 task 10). The app's data lives on that machine's disk (k3s
    local-path), so the hub's backup agent cannot read it: the gateway sends that machine a signed backup.run job.
    A new table, so create_all adds it to an existing database; no row means the app is backed up from the hub."""
    __tablename__ = "backups_node_apps"
    app_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    node_id: Mapped[str] = mapped_column(String(64))
    action_id: Mapped[str] = mapped_column(String(36))
    registered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class MoveRow(Base):
    """One app.move (Market 3.0 task 11): what was moved, each step, and how long the old copy is kept."""
    __tablename__ = "backups_app_moves"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)  # the action id
    app_id: Mapped[str] = mapped_column(String(64), index=True)
    from_node: Mapped[str] = mapped_column(String(64))
    to_node: Mapped[str] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(16))  # backing_up | restoring | verifying | switching | done | failed
    steps: Mapped[list] = mapped_column(JSON, default=list)
    checksum: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    keep_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    old_copy_removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


def destination_json(r: DestinationRow) -> dict:
    return {"id": r.id, "kind": r.kind, "label": r.label, "primary": r.is_primary, "append_only": r.append_only,
            "config": r.config, "action_id": r.action_id, "created_at": iso(r.created_at)}


def run_json(r: RunRow) -> dict:
    return {"id": r.id, "action_id": r.action_id, "reason": r.reason, "destination_id": r.destination_id,
            "state": r.state, "started_at": iso(r.started_at), "finished_at": iso(r.finished_at),
            "bytes_done": r.bytes_added, "bytes_total": None, "units": r.units, "hooks": r.hooks, "error": r.error}


def restore_json(r: RestoreRow) -> dict:
    return {"id": r.id, "action_id": r.action_id, "snapshot_id": r.snapshot_id, "scope": r.scope, "mode": r.mode,
            "target": r.target, "state": r.state, "plan": r.plan, "pre_restore_snapshot_id": r.pre_restore_snapshot_id,
            "health_gate": r.health_gate, "steps": r.steps, "created_at": iso(r.created_at),
            "started_at": iso(r.started_at), "finished_at": iso(r.finished_at), "error": r.error}


class BackupsRepository(SqlRepository):
    # destinations
    def destinations(self) -> list[DestinationRow]:
        with self.db.session() as s:
            return list(s.scalars(select(DestinationRow).order_by(DestinationRow.created_at)))

    def add_destination(self, row: DestinationRow) -> None:
        with self.db.session.begin() as s:
            s.add(row)

    def clear_primary(self) -> None:
        with self.db.session.begin() as s:
            s.execute(update(DestinationRow).values(is_primary=False))

    def remove_destination(self, dest_id: str) -> None:
        with self.db.session.begin() as s:
            s.execute(delete(DestinationRow).where(DestinationRow.id == dest_id))
            first = s.scalars(select(DestinationRow).order_by(DestinationRow.created_at)).first()
            if first is not None and not s.scalars(select(DestinationRow).where(DestinationRow.is_primary.is_(True))).first():
                first.is_primary = True

    # runs
    def add_run(self, row: RunRow) -> None:
        with self.db.session.begin() as s:
            s.add(row)

    def update_run(self, run_id: str, **fields) -> None:
        with self.db.session.begin() as s:
            s.execute(update(RunRow).where(RunRow.id == run_id).values(**fields))

    def runs(self, limit: int = 100) -> list[RunRow]:
        with self.db.session() as s:
            return list(s.scalars(select(RunRow).order_by(RunRow.started_at.desc()).limit(limit)))

    def run(self, run_id: str) -> RunRow | None:
        with self.db.session() as s:
            return s.get(RunRow, run_id)

    def runs_for_destination(self, destination_id: str) -> list[RunRow]:
        with self.db.session() as s:
            return list(s.scalars(select(RunRow).where(RunRow.destination_id == destination_id, RunRow.state == "succeeded")
                                  .order_by(RunRow.started_at.desc(), RunRow.id.desc())))

    def fail_unfinished_runs(self, now: datetime) -> int:
        with self.db.session.begin() as s:
            res = s.execute(update(RunRow).where(RunRow.state == "running").values(
                state="failed", finished_at=utc(now), error="the gateway restarted during the run"))
            return res.rowcount or 0

    # restores
    def add_restore(self, row: RestoreRow) -> None:
        with self.db.session.begin() as s:
            s.add(row)

    def update_restore(self, restore_id: str, **fields) -> None:
        with self.db.session.begin() as s:
            s.execute(update(RestoreRow).where(RestoreRow.id == restore_id).values(**fields))

    def restores(self, limit: int = 100) -> list[RestoreRow]:
        with self.db.session() as s:
            return list(s.scalars(select(RestoreRow).order_by(RestoreRow.created_at.desc()).limit(limit)))

    def restore(self, restore_id: str) -> RestoreRow | None:
        with self.db.session() as s:
            return s.get(RestoreRow, restore_id)

    def restore_for_action(self, action_id: str) -> RestoreRow | None:
        with self.db.session() as s:
            return s.scalars(select(RestoreRow).where(RestoreRow.action_id == action_id)).first()

    # content tier
    def content_tier(self) -> dict[str, ContentTierRow]:
        with self.db.session() as s:
            return {r.app_id: r for r in s.scalars(select(ContentTierRow))}

    def set_content_tier(self, row: ContentTierRow | None, app_id: str) -> None:
        with self.db.session.begin() as s:
            s.execute(delete(ContentTierRow).where(ContentTierRow.app_id == app_id))
            if row is not None:
                s.add(row)

    # apps on worker machines
    def node_apps(self) -> dict[str, NodeAppRow]:
        with self.db.session() as s:
            return {r.app_id: r for r in s.scalars(select(NodeAppRow))}

    def set_node_app(self, row: NodeAppRow | None, app_id: str) -> None:
        with self.db.session.begin() as s:
            s.execute(delete(NodeAppRow).where(NodeAppRow.app_id == app_id))
            if row is not None:
                s.add(row)

    def mark_node_sent(self, app_ids: list[str], at: datetime) -> None:
        with self.db.session.begin() as s:
            s.execute(update(NodeAppRow).where(NodeAppRow.app_id.in_(app_ids)).values(last_sent_at=at))

    # app.move
    def add_move(self, row: MoveRow) -> None:
        with self.db.session.begin() as s:
            s.add(row)

    def update_move(self, move_id: str, **fields) -> None:
        with self.db.session.begin() as s:
            s.execute(update(MoveRow).where(MoveRow.id == move_id).values(**fields))

    def active_move(self, app_id: str) -> MoveRow | None:
        with self.db.session() as s:
            return s.scalars(select(MoveRow).where(MoveRow.app_id == app_id,
                                                   MoveRow.state.notin_(("done", "failed")))).first()

    def moves_due(self, now: datetime) -> list[MoveRow]:
        with self.db.session() as s:
            return list(s.scalars(select(MoveRow).where(
                MoveRow.state == "done", MoveRow.old_copy_removed_at.is_(None), MoveRow.keep_until <= now)))

    # kit
    def kit(self) -> KitRow | None:
        with self.db.session() as s:
            return s.get(KitRow, "kit")

    def put_kit(self, row: KitRow) -> None:
        with self.db.session.begin() as s:
            s.merge(row)

    def kit_lock(self) -> KitLockRow | None:
        with self.db.session() as s:
            return s.get(KitLockRow, "console")

    def put_kit_lock(self, fails: int, locked_until: datetime | None) -> None:
        with self.db.session.begin() as s:
            s.merge(KitLockRow(id="console", fails=fails, locked_until=locked_until))

    def update_kit(self, **fields) -> None:
        with self.db.session.begin() as s:
            s.execute(update(KitRow).where(KitRow.id == "kit").values(**fields))
