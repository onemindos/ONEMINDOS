# SPDX-License-Identifier: Apache-2.0
"""Saved Spaces layouts belong to one person on the hub (D-016)."""
from datetime import datetime
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import JSON, DateTime, Integer, String, select, update
from sqlalchemy.orm import Mapped, mapped_column

from .geo.sites import FrameId
from .ledger import Base, iso
from .store import FeatureSchema, SqlRepository

SCHEMA = FeatureSchema("spaces")

SpaceID = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9-]{0,63}$")]
DisplayID = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$")]
WallpaperID = Annotated[str, Field(pattern=r"^[a-z][a-z0-9-]{0,63}$")]
Layout = Literal["one", "two", "main-side", "main-two", "grid"]
CAPACITY: dict[Layout, int] = {"one": 1, "two": 2, "main-side": 2, "main-two": 3, "grid": 4}


class SpaceSlot(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    tabs: list[SpaceID] = Field(min_length=1, max_length=12)
    active_tab: int = Field(ge=0)

    @model_validator(mode="after")
    def selected_tab_exists(self) -> Self:
        if self.active_tab >= len(self.tabs):
            raise ValueError("active_tab must reference an existing tab")
        return self


class Space(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    id: SpaceID
    name: str = Field(min_length=1, max_length=80)
    place_id: FrameId | None
    kind: Literal["panels", "desktop"]
    layout: Layout
    split: float = Field(ge=0.25, le=0.78)
    wallpaper: WallpaperID
    slots: list[SpaceSlot] = Field(max_length=4)

    @field_validator("name")
    @classmethod
    def plain_name(cls, name: str) -> str:
        if not name.strip() or any(ord(c) < 32 or ord(c) == 127 for c in name):
            raise ValueError("a space needs a name on one line")
        return name.strip()

    @model_validator(mode="after")
    def slots_fit_layout(self) -> Self:
        if len(self.slots) > CAPACITY[self.layout]:
            raise ValueError("the slots must fit the space layout")
        return self


class SpacesDocument(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    version: Literal[1]
    active_space_id: SpaceID
    spaces: list[Space] = Field(min_length=1, max_length=10)
    display_pins: dict[DisplayID, SpaceID] = Field(default_factory=dict, max_length=16)
    # Accept a GET document on PUT. Only the server sets the timestamp.
    updated_at: str | None = Field(default=None, max_length=40)

    @model_validator(mode="after")
    def active_space_exists(self) -> Self:
        ids = [space.id for space in self.spaces]
        if len(set(ids)) != len(ids):
            raise ValueError("space ids must be unique")
        if ids[0] != "overview":
            raise ValueError("Overview must be the first space")
        if self.active_space_id not in ids:
            raise ValueError("active_space_id must reference an existing space")
        return self


def default_spaces() -> SpacesDocument:
    def space(id: str, name: str, wallpaper: str = "default", tabs: tuple[str, ...] = ()) -> Space:
        return Space(id=id, name=name, place_id=None, kind="desktop" if id == "home" else "panels",
                     layout="one", split=0.6, wallpaper=wallpaper,
                     slots=[SpaceSlot(tabs=list(tabs), active_tab=0)] if tabs else [])

    return SpacesDocument(version=1, active_space_id="overview", spaces=[
        space("overview", "Overview", "dusk"), space("home", "Home", "contour"),
        space("work", "Work", "signal", ("work", "approvals")),
        space("system", "System", "nebula", ("activity", "updates", "backups")),
        space("health", "Health", "ripple", ("health",)),
        space("apps", "Apps", "tide", ("apps",)),
    ])


class SpacesRow(Base):
    __tablename__ = "spaces_documents"
    person_id: Mapped[str] = mapped_column(String(200), primary_key=True)
    doc: Mapped[dict] = mapped_column(JSON)
    revision: Mapped[int] = mapped_column(Integer)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class DisplayPinsRow(Base):
    # Keep pins separate so older A/B slots can still parse the original layout document.
    __tablename__ = "space_display_pins"
    person_id: Mapped[str] = mapped_column(String(200), primary_key=True)
    pins: Mapped[dict] = mapped_column(JSON)


class SpacesStore(SqlRepository):
    def get(self, person_id: str) -> tuple[SpacesDocument, int]:
        stmt = (
            select(SpacesRow, DisplayPinsRow.pins)
            .outerjoin(DisplayPinsRow, DisplayPinsRow.person_id == SpacesRow.person_id)
            .where(SpacesRow.person_id == person_id)
        )
        with self.db.session() as session:
            stored = session.execute(stmt).one_or_none()
            if stored is None:
                return default_spaces(), 0
            row, pins = stored
            layout = SpacesDocument.model_validate({**row.doc, "updated_at": iso(row.updated_at)})
            saved_ids = {space.id for space in layout.spaces}
            pins = {key: space_id for key, space_id in (pins or {}).items() if space_id in saved_ids}
            return layout.model_copy(update={"display_pins": pins}), row.revision

    def save(self, person_id: str, spaces: SpacesDocument, now: datetime, previous: int) -> SpacesDocument | None:
        values = {"doc": spaces.model_dump(exclude={"updated_at", "display_pins"}), "revision": previous + 1, "updated_at": now}
        with self.db.session.begin() as session:
            if previous == 0:
                stmt = self.db.insert()(SpacesRow).values(person_id=person_id, **values)
                stmt = stmt.on_conflict_do_nothing(index_elements=[SpacesRow.person_id])
            else:
                stmt = update(SpacesRow).where(SpacesRow.person_id == person_id, SpacesRow.revision == previous)
                stmt = stmt.values(**values)
            if session.scalar(stmt.returning(SpacesRow.revision)) is None:
                return None
            pin_write = self.db.insert()(DisplayPinsRow).values(person_id=person_id, pins=spaces.display_pins)
            session.execute(pin_write.on_conflict_do_update(
                index_elements=[DisplayPinsRow.person_id], set_={"pins": pin_write.excluded.pins},
            ))
        return spaces.model_copy(update={"updated_at": iso(now)})
