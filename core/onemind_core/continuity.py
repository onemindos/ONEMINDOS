# SPDX-License-Identifier: Apache-2.0
"""Continuity: what a person has open on one of their own devices, so another of their devices can pick it up
(research/ONEMIND-EXPERIENCE.md §3.3, task X6).

Rules, all enforced here and not left to the clients:
- Only a pointer is stored: a kind, an `onemind://` link, a title and when. Never the contents of a draft.
- One pointer per person and device (the newest), so nothing piles up.
- Per person: a read returns only the caller's own pointers from their *other* devices. No other person, the
  owner included, can read them.
- It is deleted 12 hours after it was written. Expired pointers are never returned and are removed on the next write.
"""
import re
from datetime import datetime, timedelta
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator
from sqlalchemy import DateTime, String, delete, select
from sqlalchemy.orm import Mapped, mapped_column

from .jsonbody import JsonBody
from .ledger import Base, iso
from .store import SqlRepository

TTL = timedelta(hours=12)
MAX_PER_PERSON = 8  # devices; a ninth replaces the oldest
DeviceId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")]
LINK = re.compile(r"^onemind://[a-z0-9][a-z0-9-]{0,40}(/[A-Za-z0-9._~%-]{1,80}){0,4}(\?[A-Za-z0-9._~%=&-]{1,200})?$")
Kind = Literal["space", "record", "legacy", "search", "map", "move"]
DeviceKind = Literal["phone", "mac", "windows", "hub", "other"]


class Device(JsonBody):
    model_config = ConfigDict(extra="forbid")
    id: DeviceId
    label: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
    kind: DeviceKind = "other"


class Pointer(JsonBody):
    model_config = ConfigDict(extra="forbid")
    kind: Kind
    link: Annotated[str, Field(max_length=400)]
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]

    @field_validator("link")
    @classmethod
    def _link(cls, v: str) -> str:
        if not LINK.match(v) or any(seg in (".", "..") for seg in v.split("?")[0].split("/")[3:]):
            raise ValueError("link must be an onemind:// address")
        return v

    @field_validator("title")
    @classmethod
    def _title(cls, v: str) -> str:
        if any(ord(c) < 32 or ord(c) == 127 for c in v):
            raise ValueError("title has control characters")
        return v


class Publish(JsonBody):
    model_config = ConfigDict(extra="forbid")
    device: Device
    pointer: Pointer


class PickUp(BaseModel):
    device: Device
    pointer: Pointer
    updated_at: str
    expires_at: str


class PickUps(BaseModel):
    items: list[PickUp]


class ContinuityRow(Base):
    __tablename__ = "continuity_pointers"
    person_id: Mapped[str] = mapped_column(String(200), primary_key=True)
    device_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    label: Mapped[str] = mapped_column(String(60))
    device_kind: Mapped[str] = mapped_column(String(16))
    kind: Mapped[str] = mapped_column(String(16))
    link: Mapped[str] = mapped_column(String(400))
    title: Mapped[str] = mapped_column(String(120))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class ContinuityStore(SqlRepository):
    def publish(self, person_id: str, body: Publish, now: datetime) -> PickUp:
        values = dict(label=body.device.label, device_kind=body.device.kind, kind=body.pointer.kind,
                      link=body.pointer.link, title=body.pointer.title, updated_at=now, expires_at=now + TTL)
        with self.db.session.begin() as session:
            session.execute(delete(ContinuityRow).where(ContinuityRow.expires_at <= now))
            row = session.get(ContinuityRow, (person_id, body.device.id))
            if row is None:
                mine = session.scalars(select(ContinuityRow).where(ContinuityRow.person_id == person_id)
                                       .order_by(ContinuityRow.updated_at)).all()
                for old in mine[: max(0, len(mine) - MAX_PER_PERSON + 1)]:
                    session.delete(old)
                session.add(ContinuityRow(person_id=person_id, device_id=body.device.id, **values))
            else:
                for key, value in values.items():
                    setattr(row, key, value)
        return PickUp(device=body.device, pointer=body.pointer, updated_at=iso(now), expires_at=iso(now + TTL))

    def others(self, person_id: str, device_id: str, now: datetime) -> list[PickUp]:
        stmt = (select(ContinuityRow).where(ContinuityRow.person_id == person_id, ContinuityRow.device_id != device_id,
                                            ContinuityRow.expires_at > now)
                .order_by(ContinuityRow.updated_at.desc()))
        with self.db.session() as session:
            return [PickUp(device=Device(id=r.device_id, label=r.label, kind=r.device_kind),
                           pointer=Pointer(kind=r.kind, link=r.link, title=r.title),
                           updated_at=iso(r.updated_at), expires_at=iso(r.expires_at))
                    for r in session.scalars(stmt)]

    def stop(self, person_id: str, device_id: str) -> int:
        with self.db.session.begin() as session:
            return session.execute(delete(ContinuityRow).where(
                ContinuityRow.person_id == person_id, ContinuityRow.device_id == device_id)).rowcount
