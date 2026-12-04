# SPDX-License-Identifier: Apache-2.0
"""First-run settings and the owner's recurring backup reminder."""
from __future__ import annotations

from contextlib import nullcontext
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from sqlalchemy import Connection, DateTime, String, case, func, inspect, select, text, update
from sqlalchemy.orm import Mapped, Session, mapped_column

from .backups.store import DestinationRow
from .ledger import Base, iso, utc
from .store import FeatureSchema, SqlRepository

if TYPE_CHECKING:
    from .notify.service import NotifyService

SCHEMA = FeatureSchema("onboarding")
REMINDER_INTERVAL = timedelta(days=7)
BACKUP_DEFAULTS = {"backup_choice": "later", "backup_destination_id": None}


class SettingsRow(Base):
    __tablename__ = "onboarding_settings"
    id: Mapped[str] = mapped_column(String(8), primary_key=True)
    box_name: Mapped[str] = mapped_column(String(63))
    time_zone: Mapped[str] = mapped_column(String(128))
    backup_choice: Mapped[str] = mapped_column(String(8))
    backup_destination_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    backup_reminder_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


@SCHEMA.step(2, "persist when to ask the owner again about a backup destination")
def _onboarding_v2(conn: Connection) -> None:
    if not any(c["name"] == "backup_reminder_at" for c in inspect(conn).get_columns(SettingsRow.__tablename__)):
        timestamp_type = DateTime(timezone=True).compile(dialect=conn.dialect)
        conn.execute(text(f"ALTER TABLE onboarding_settings ADD COLUMN backup_reminder_at {timestamp_type}"))


class ReminderNoLongerDue(Exception):
    """Roll back an inbox write when the owner's choice or due time changed during the sweep."""


class OnboardingService(SqlRepository):
    def read(self, *, session: Session | None = None) -> dict:
        with (self.db.session() if session is None else nullcontext(session)) as s:
            row = s.get(SettingsRow, "box")
            if row is None:
                return {"box_name": None, "time_zone": None, **BACKUP_DEFAULTS, "backup_reminder_at": None,
                        "saved": False}
            return {"box_name": row.box_name, "time_zone": row.time_zone, "backup_choice": row.backup_choice,
                    "backup_destination_id": row.backup_destination_id,
                    "backup_reminder_at": iso(row.backup_reminder_at), "saved": True}

    def save(self, values: dict, *, now: datetime | None = None) -> dict:
        insert_values = dict(values)
        changes = dict(values)
        if now is not None:
            reminder = utc(now) + REMINDER_INTERVAL if values["backup_choice"] == "later" else None
            insert_values["backup_reminder_at"] = reminder
            changes["backup_reminder_at"] = reminder if reminder is None else case(
                (SettingsRow.backup_choice == "later", func.coalesce(SettingsRow.backup_reminder_at, reminder)),
                else_=reminder,
            )
        # One upsert, not four independent settings writes; readers see a complete replacement.
        with self.db.session.begin() as s:
            self._upsert(s, insert_values, changes)
        return values | {"saved": True}

    def import_box_settings(self, session: Session, *, box: dict, changes: dict) -> None:
        # A new box needs backup defaults. Existing rows keep any settings the import did not select.
        self._upsert(session, {**BACKUP_DEFAULTS, **box}, changes)

    def _upsert(self, session: Session, values: dict, changes: dict) -> None:
        insert = self.db.insert()(SettingsRow).values(id="box", **values)
        session.execute(insert.on_conflict_do_update(index_elements=[SettingsRow.id], set_=changes))

    def remind_about_backup(self, notify: NotifyService, now: datetime) -> bool:
        now = utc(now)
        skipped = (SettingsRow.id == "box", SettingsRow.backup_choice == "later",
                   ~select(DestinationRow.id).exists())
        with self.db.session() as s:
            row = s.scalar(select(SettingsRow).where(*skipped))
            if row is None:
                return False
            due = row.backup_reminder_at

        next_reminder = now + REMINDER_INTERVAL
        if due is None:  # a pre-upgrade recorded skip starts its weekly schedule once
            with self.db.session.begin() as s:
                s.execute(update(SettingsRow).where(*skipped, SettingsRow.backup_reminder_at.is_(None))
                          .values(backup_reminder_at=next_reminder))
            return False
        if utc(due) > now:
            return False

        def advance(s: Session) -> None:
            # A second worker, an updated choice or a newly approved destination can win the race.
            advanced = s.scalar(update(SettingsRow).where(*skipped, SettingsRow.backup_reminder_at == due)
                                .values(backup_reminder_at=next_reminder).returning(SettingsRow.id))
            if advanced is None:
                raise ReminderNoLongerDue

        try:
            return notify.record_backup_destination_reminder(advance)
        except ReminderNoLongerDue:
            return False
