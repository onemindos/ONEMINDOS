# SPDX-License-Identifier: Apache-2.0
"""The map twin: where the owner put the box and its joined machines, and each person's saved map scenes.

A placement is the owner's word for where one thing is (the box, a joined node, a machine), kept on this box only.
It is a position the owner typed, picked from the offline town index or copied from the box's GNSS receiver; the Map
labels it as placed by the owner and never as measured. A scene is one person's saved view of the Map (place, view,
layers, states). Neither is sent anywhere.
"""
import re
from datetime import datetime
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import JSON, DateTime, Float, String, delete, select
from sqlalchemy.orm import Mapped, mapped_column

from .geo.sites import FrameId
from .jsonbody import JsonBody
from .ledger import Base, iso
from .store import FeatureSchema, SqlRepository
from .subjects import position_problems

SCHEMA = FeatureSchema("maptwin")
# What can be placed: the box itself, a joined node by its id, a machine by its name (the Map's own item keys).
PLACE_KEY_RE = re.compile(r"^(?:box|(?:node|machine):[A-Za-z0-9][A-Za-z0-9._:-]{0,127})$")
MAX_SCENES = 24


class PlaceBody(JsonBody):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    create_only: bool = Field(default=False, description="Refuse to replace an existing position.")

    @model_validator(mode="after")
    def real_position(self) -> Self:
        if problems := position_problems({"lat": self.lat, "lon": self.lon}):
            raise ValueError(problems[0])
        return self


class TwinPlace(BaseModel):
    key: str
    lat: float
    lon: float
    source: Literal["owner"] = "owner"
    set_at: str


class MapTwin(BaseModel):
    places: list[TwinPlace]


class Scene(JsonBody):
    model_config = ConfigDict(extra="forbid", strict=True)
    id: Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9-]{0,63}$")]
    name: str = Field(min_length=1, max_length=80)
    view: Literal["street", "plan", "list"]
    site_id: FrameId | None = None
    floor_id: FrameId | None = None
    pack_id: Annotated[str, Field(max_length=128)] | None = None
    hidden_layers: list[Annotated[str, Field(min_length=1, max_length=64)]] = Field(default_factory=list, max_length=32)
    states: list[Literal["live", "stale", "offline", "unknown"]] = Field(default_factory=list, max_length=4)
    show_sites: bool = True

    @model_validator(mode="after")
    def plain_name(self) -> Self:
        if not self.name.strip() or any(ord(c) < 32 or ord(c) == 127 for c in self.name):
            raise ValueError("a scene needs a name on one line")
        object.__setattr__(self, "name", self.name.strip())
        return self


class SceneDocument(JsonBody):
    model_config = ConfigDict(extra="forbid", strict=True)
    scenes: list[Scene] = Field(default_factory=list, max_length=MAX_SCENES)

    @model_validator(mode="after")
    def unique_ids(self) -> Self:
        if len({s.id for s in self.scenes}) != len(self.scenes):
            raise ValueError("scene ids must be different")
        return self


class PlaceRow(Base):
    __tablename__ = "maptwin_places"
    key: Mapped[str] = mapped_column(String(160), primary_key=True)
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    set_by: Mapped[str] = mapped_column(String(200))
    set_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class SceneRow(Base):
    __tablename__ = "maptwin_scenes"
    person_id: Mapped[str] = mapped_column(String(200), primary_key=True)
    doc: Mapped[dict] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class MapTwinStore(SqlRepository):
    def places(self) -> list[TwinPlace]:
        with self.db.session() as s:
            return [TwinPlace(key=r.key, lat=r.lat, lon=r.lon, set_at=iso(r.set_at))
                    for r in s.scalars(select(PlaceRow).order_by(PlaceRow.key))]

    def place(self, key: str, body: PlaceBody, by: str, now: datetime) -> TwinPlace | None:
        values = {"lat": body.lat, "lon": body.lon, "set_by": by, "set_at": now}
        with self.db.session.begin() as s:
            stmt = self.db.insert()(PlaceRow).values(key=key, **values)
            if body.create_only:
                created = s.scalar(stmt.on_conflict_do_nothing(index_elements=[PlaceRow.key]).returning(PlaceRow.key))
                if created is None:
                    return None
            else:
                s.execute(stmt.on_conflict_do_update(index_elements=[PlaceRow.key], set_=values))
        return TwinPlace(key=key, lat=body.lat, lon=body.lon, set_at=iso(now))

    def unplace(self, key: str) -> bool:
        with self.db.session.begin() as s:
            return s.execute(delete(PlaceRow).where(PlaceRow.key == key)).rowcount > 0

    def scenes(self, person_id: str) -> SceneDocument:
        with self.db.session() as s:
            row = s.get(SceneRow, person_id)
            return SceneDocument.model_validate(row.doc) if row else SceneDocument()

    def save_scenes(self, person_id: str, doc: SceneDocument, now: datetime) -> SceneDocument:
        values = {"doc": doc.model_dump(), "updated_at": now}
        with self.db.session.begin() as s:
            stmt = self.db.insert()(SceneRow).values(person_id=person_id, **values)
            s.execute(stmt.on_conflict_do_update(index_elements=[SceneRow.person_id], set_=values))
        return doc

