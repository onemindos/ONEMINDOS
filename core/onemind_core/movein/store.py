# SPDX-License-Identifier: Apache-2.0
"""Move to OneMind tables (feature "move_in") and their repository. Every read takes the owner."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Integer, String, Text, case, func, select, update
from sqlalchemy.orm import Mapped, mapped_column

from ..ledger import Base, utc
from ..store import FeatureSchema, SqlRepository

SCHEMA = FeatureSchema("move_in")


class MoveJobRow(Base):
    """One person's move. A person has at most one open job; its numbers are the box's record."""

    __tablename__ = "move_jobs"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    owner: Mapped[str] = mapped_column(String(128), index=True)
    trial: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class MoveKindRow(Base):
    """One kind in a job: the path it comes by and what the source reported holding."""

    __tablename__ = "move_kinds"
    job_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    kind: Mapped[str] = mapped_column(String(16), primary_key=True)
    path: Mapped[str] = mapped_column(String(16))
    found: Mapped[int | None] = mapped_column(Integer, nullable=True)  # None: count the items instead
    photos_source_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class MoveItemRow(Base):
    """One source entry: where it landed and when the box read it back, or why it could not come over."""

    __tablename__ = "move_items"
    job_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    kind: Mapped[str] = mapped_column(String(16), primary_key=True)
    source_key: Mapped[str] = mapped_column(String(64), primary_key=True)  # SHA-256 of path + source id
    label: Mapped[str] = mapped_column(String(200))
    record_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    problem: Mapped[str | None] = mapped_column(Text, nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)  # what changed on the way, e.g. a repeat rule


class MoveBackupCutRow(Base):
    """A snapshot of one agent unit that passed a restore check: everything stored before it started is safe."""

    __tablename__ = "move_backup_cuts"
    unit: Mapped[str] = mapped_column(String(64), primary_key=True)
    snapshot_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    verified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class MoveRepository(SqlRepository):
    def open_job(self, owner: str) -> MoveJobRow | None:
        with self.db.session() as s:
            return s.execute(select(MoveJobRow).where(MoveJobRow.owner == owner)
                             .order_by(MoveJobRow.created_at.desc()).limit(1)).scalar_one_or_none()

    def add_job(self, row: MoveJobRow) -> None:
        with self.db.session.begin() as s:
            s.add(row)

    def job(self, owner: str, job_id: str) -> MoveJobRow | None:
        with self.db.session() as s:
            row = s.get(MoveJobRow, job_id)
        return row if row is not None and row.owner == owner else None

    def jobs(self, owner: str) -> list[MoveJobRow]:
        with self.db.session() as s:
            return list(s.execute(select(MoveJobRow).where(MoveJobRow.owner == owner)
                                  .order_by(MoveJobRow.created_at.desc()).limit(20)).scalars())

    def kinds(self, job_id: str) -> list[MoveKindRow]:
        with self.db.session() as s:
            return list(s.execute(select(MoveKindRow).where(MoveKindRow.job_id == job_id)
                                  .order_by(MoveKindRow.kind)).scalars())

    def put_kind(self, job_id: str, kind: str, path: str, found: int | None, photos_source_id: str | None,
                 now: datetime) -> None:
        with self.db.session.begin() as s:
            row = s.get(MoveKindRow, (job_id, kind))
            if row is None:
                s.add(MoveKindRow(job_id=job_id, kind=kind, path=path, found=found,
                                  photos_source_id=photos_source_id, updated_at=now))
            else:
                row.path, row.found, row.updated_at = path, found, now
                row.photos_source_id = photos_source_id or row.photos_source_id
            s.execute(update(MoveJobRow).where(MoveJobRow.id == job_id).values(updated_at=now))

    def put_item(self, job_id: str, kind: str, source_key: str, label: str, *, record_id: str | None,
                 verified_at: datetime | None, problem: str | None, note: str | None) -> None:
        with self.db.session.begin() as s:
            row = s.get(MoveItemRow, (job_id, kind, source_key))
            if row is None:
                s.add(MoveItemRow(job_id=job_id, kind=kind, source_key=source_key, label=label[:200],
                                  record_id=record_id, verified_at=verified_at, problem=problem, note=note))
            else:  # a later mismatch drops an earlier proof: the source's version may no longer be on the box
                row.label = label[:200] or row.label  # an empty label keeps the one recorded first
                row.record_id, row.verified_at, row.problem, row.note = record_id, verified_at, problem, note

    def counts(self, job_id: str, kind: str, cut: datetime | None) -> tuple[int, int, int, int]:
        """(items, verified, verified before the cut, failed) for one kind. Waiting items are neither."""
        Item = MoveItemRow
        safe = func.sum(case((Item.verified_at <= cut, 1), else_=0)) if cut is not None else func.sum(0)
        with self.db.session() as s:
            n, v, b, f = s.execute(
                select(func.count(Item.source_key), func.count(Item.verified_at), safe,
                       func.sum(case((Item.problem.is_not(None), 1), else_=0)))
                .where(Item.job_id == job_id, Item.kind == kind)).one()
        return int(n or 0), int(v or 0), int(b or 0), int(f or 0)

    def problems(self, job_id: str, kind: str, limit: int) -> list[MoveItemRow]:
        Item = MoveItemRow
        with self.db.session() as s:
            return list(s.execute(select(Item).where(Item.job_id == job_id, Item.kind == kind,
                                                  (Item.problem.is_not(None)) | (Item.note.is_not(None)))
                                  .order_by(Item.label, Item.source_key).limit(limit)).scalars())

    def add_cut(self, unit: str, snapshot_id: str, started_at: datetime, verified_at: datetime) -> None:
        with self.db.session.begin() as s:
            if s.get(MoveBackupCutRow, (unit, snapshot_id)) is None:
                s.add(MoveBackupCutRow(unit=unit, snapshot_id=snapshot_id, started_at=started_at,
                                       verified_at=verified_at))

    def remove_cuts(self, snapshot_ids: list[str], at: datetime) -> None:
        C = MoveBackupCutRow
        with self.db.session.begin() as s:
            s.execute(update(C).where(C.snapshot_id.in_(snapshot_ids), C.removed_at.is_(None)).values(removed_at=at))

    def cut(self, unit: str) -> datetime | None:
        C = MoveBackupCutRow
        with self.db.session() as s:
            value = s.execute(select(func.max(C.started_at)).where(C.unit == unit, C.removed_at.is_(None))).scalar_one()
        return None if value is None else utc(value)
