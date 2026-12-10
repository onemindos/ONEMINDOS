# SPDX-License-Identifier: Apache-2.0
"""Saved Spaces layouts belong to one person on the hub (D-016)."""
import re
from datetime import datetime
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import JSON, Boolean, DateTime, Integer, String, select, update
from sqlalchemy.orm import Mapped, mapped_column

from .geo.sites import FrameId
from .jsonbody import JsonBody
from .ledger import Base, iso
from .store import FeatureSchema, SqlRepository

SCHEMA = FeatureSchema("spaces")
MAX_SPACES = 32
LEGACY_SPACES = 10
MAX_DISPLAY_PINS = 16

SpaceID = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9-]{0,63}$")]
DisplayID = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$")]
WallpaperID = Annotated[str, Field(pattern=r"^[a-z][a-z0-9-]{0,63}$")]
Layout = Literal["one", "two", "main-side", "main-two", "grid"]
CAPACITY: dict[Layout, int] = {"one": 1, "two": 2, "main-side": 2, "main-two": 3, "grid": 4}
WINDOW_PATH = r"^/[A-Za-z0-9._~-]+(?:/[A-Za-z0-9._~-]+)*/?$"
RESERVED_PATHS = {"api", "action", "actions", "auth", "healthz", "openapi.json"}


class SpaceSlot(JsonBody):
    model_config = ConfigDict(extra="forbid", strict=True)
    tabs: list[SpaceID] = Field(min_length=1, max_length=12)
    active_tab: int = Field(ge=0)

    @model_validator(mode="after")
    def selected_tab_exists(self) -> Self:
        if self.active_tab >= len(self.tabs):
            raise ValueError("active_tab must reference an existing tab")
        return self


class NamedLayout(JsonBody):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    id: SpaceID
    name: str = Field(min_length=1, max_length=80)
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


class SpaceWindowRect(JsonBody):
    """A window rectangle in percentages of the usable desktop stage."""
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    x: float = Field(ge=0, le=100)
    y: float = Field(ge=0, le=100)
    width: float = Field(ge=25, le=100)
    height: float = Field(ge=20, le=100)

    @model_validator(mode="after")
    def fits_stage(self) -> Self:
        # The window manager works in floating-point percentages.
        if self.x + self.width > 100.000001 or self.y + self.height > 100.000001:
            raise ValueError("the window must fit the desktop stage")
        return self


class SpaceWindow(JsonBody):
    model_config = ConfigDict(extra="forbid", strict=True)
    path: str = Field(max_length=512, pattern=WINDOW_PATH)
    rect: SpaceWindowRect
    minimised: bool
    maximised: bool

    @field_validator("path")
    @classmethod
    def dashboard_path(cls, path: str) -> str:
        # Window restore only opens dashboard screens, never the gateway or an action URL.
        segments = path.strip("/").split("/")
        root = segments[0].lower()
        if any(segment in {".", ".."} for segment in segments) or root in RESERVED_PATHS or re.fullmatch(r"v[0-9]+", root):
            raise ValueError("use a dashboard path without dot segments, API or action routes")
        return path


class SavedSpaceLayout(NamedLayout):
    display_id: DisplayID | None
    windows: list[SpaceWindow] = Field(max_length=8)

    @model_validator(mode="after")
    def unique_windows(self) -> Self:
        if len({window.path.rstrip("/") for window in self.windows}) != len(self.windows):
            raise ValueError("saved window paths must be unique")
        return self


class Space(NamedLayout):
    place_id: FrameId | None
    saved_layouts: list[SavedSpaceLayout] = Field(default_factory=list, max_length=9)
    active_layout_id: SpaceID | None = None
    display_id: DisplayID | None = None
    group: str | None = Field(default=None, max_length=40)

    @field_validator("group")
    @classmethod
    def plain_group(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if any(ord(c) < 32 or ord(c) == 127 for c in value):
            raise ValueError("a group name must be on one line")
        return value.strip() or None

    @model_validator(mode="after")
    def saved_layout_references(self) -> Self:
        ids = {layout.id for layout in self.saved_layouts}
        if len(ids) != len(self.saved_layouts):
            raise ValueError("saved layout ids must be unique within a Space")
        # If the list was omitted, the router resolves it from the stored revision first.
        if "saved_layouts" in self.model_fields_set and self.active_layout_id is not None and self.active_layout_id not in ids:
            raise ValueError("active_layout_id must reference a saved layout in this Space")
        return self


class SpacesDocument(JsonBody):
    model_config = ConfigDict(extra="forbid", strict=True)
    version: Literal[1]
    active_space_id: SpaceID
    spaces: list[Space] = Field(min_length=1, max_length=MAX_SPACES)
    max_spaces: int | None = Field(default=None, json_schema_extra={"readOnly": True})
    display_pins: dict[DisplayID, SpaceID] = Field(default_factory=dict, max_length=MAX_DISPLAY_PINS)
    # The Spaces desktop is the default. A person who prefers the classic layout sets this on the box.
    classic_desktop: bool = False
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

    def preserve_space_metadata(self, current: Self) -> Self:
        """Keep fields omitted by older editors, and use the server's advertised capacity."""
        extended = {"saved_layouts", "active_layout_id", "display_id", "group"}
        by_id = {space.id: space for space in current.spaces}
        document = self.model_dump(exclude={"max_spaces"})
        for incoming, slot in zip(self.spaces, document["spaces"], strict=True):
            previous = by_id.get(incoming.id)
            if previous is None:
                continue
            missing = extended - incoming.model_fields_set
            slot.update(previous.model_dump(include=missing))
            if "active_layout_id" in missing and "saved_layouts" not in missing:
                # An explicitly removed layout cannot stay selected.
                if slot["active_layout_id"] not in {layout.id for layout in incoming.saved_layouts}:
                    slot["active_layout_id"] = None
        return type(self).model_validate(document)


def default_spaces(role: str | None = None) -> SpacesDocument:
    def space(id: str, name: str, wallpaper: str, *panels: tuple[str, ...]) -> Space:
        return Space(id=id, name=name, place_id=None, kind="desktop" if id == "home" else "panels",
                     layout="main-two" if len(panels) == 3 else "one", split=0.6, wallpaper=wallpaper,
                     slots=[SpaceSlot(tabs=list(tabs), active_tab=0) for tabs in panels])

    # These routes are offered in the dashboard's Pro view. A simpler session can still use System
    # for its own settings and activity. Existing saved documents keep the person's choices.
    system = (("control-hub", "settings"), ("updates", "backups", "activity"), ("machines",)) if role in {
        "owner", "adult",
    } else (("activity", "settings"),)

    return SpacesDocument(version=1, active_space_id="overview", spaces=[
        space("overview", "Overview", "dusk"), space("home", "Home", "contour"),
        space("work", "Work", "signal", ("work", "approvals")),
        space("system", "System", "nebula", *system),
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


class DesktopChoiceRow(Base):
    # Kept apart for the same reason: an older A/B slot rejects unknown keys in the layout document.
    __tablename__ = "space_desktop_choice"
    person_id: Mapped[str] = mapped_column(String(200), primary_key=True)
    classic_desktop: Mapped[bool] = mapped_column(Boolean)


class SpaceChooserRow(Base):
    # A previous A/B slot can still read and update the original ten Spaces and their pins.
    __tablename__ = "space_chooser"
    person_id: Mapped[str] = mapped_column(String(200), primary_key=True)
    doc: Mapped[dict] = mapped_column(JSON)


class SpacesStore(SqlRepository):
    def get(self, person_id: str, *, role: str | None = None) -> tuple[SpacesDocument, int]:
        stmt = (
            select(SpacesRow, DisplayPinsRow.pins, DesktopChoiceRow.classic_desktop, SpaceChooserRow.doc)
            .outerjoin(DisplayPinsRow, DisplayPinsRow.person_id == SpacesRow.person_id)
            .outerjoin(DesktopChoiceRow, DesktopChoiceRow.person_id == SpacesRow.person_id)
            .outerjoin(SpaceChooserRow, SpaceChooserRow.person_id == SpacesRow.person_id)
            .where(SpacesRow.person_id == person_id)
        )
        with self.db.session() as session:
            stored = session.execute(stmt).one_or_none()
            if stored is None:
                return default_spaces(role), 0
            row, pins, classic, chooser = stored
            chooser = chooser or {}
            legacy = row.doc["spaces"]
            legacy_ids = {space["id"] for space in legacy}
            spaces = legacy + [space for space in chooser.get("overflow", []) if space["id"] not in legacy_ids]
            groups = chooser.get("groups", {})
            saved_ids = {space["id"] for space in spaces}
            active = chooser.get("active_space_id") if chooser.get("revision") == row.revision else None
            merged_pins = dict(pins or {})
            for key, space_id in chooser.get("display_pins", {}).items():
                merged_pins.setdefault(key, space_id)
            valid_pins = [(key, space_id) for key, space_id in merged_pins.items() if space_id in saved_ids]
            layout = SpacesDocument.model_validate({
                **row.doc,
                "spaces": [{**space, "group": groups.get(space["id"])} for space in spaces],
                "active_space_id": active if active in saved_ids else row.doc["active_space_id"],
                "display_pins": dict(valid_pins[:MAX_DISPLAY_PINS]),
                "classic_desktop": bool(classic),
                "updated_at": iso(row.updated_at),
            })
            return layout, row.revision

    def save(self, person_id: str, spaces: SpacesDocument, now: datetime, previous: int) -> SpacesDocument | None:
        base = spaces.model_dump(exclude={
            "updated_at": True, "display_pins": True, "classic_desktop": True, "max_spaces": True,
            "spaces": {"__all__": {"group"}},
        })
        legacy, overflow = base["spaces"][:LEGACY_SPACES], base["spaces"][LEGACY_SPACES:]
        legacy_ids = {space["id"] for space in legacy}
        legacy_pins = {key: space_id for key, space_id in spaces.display_pins.items() if space_id in legacy_ids}
        chooser = {
            "overflow": overflow,
            "groups": {space.id: space.group for space in spaces.spaces if space.group},
            "display_pins": {key: space_id for key, space_id in spaces.display_pins.items() if space_id not in legacy_ids},
            "active_space_id": spaces.active_space_id,
            "revision": previous + 1,
        }
        base["spaces"] = legacy
        if spaces.active_space_id not in legacy_ids:
            base["active_space_id"] = "overview"
        values = {"doc": base, "revision": previous + 1, "updated_at": now}
        with self.db.session.begin() as session:
            if previous == 0:
                stmt = self.db.insert()(SpacesRow).values(person_id=person_id, **values)
                stmt = stmt.on_conflict_do_nothing(index_elements=[SpacesRow.person_id])
            else:
                stmt = update(SpacesRow).where(SpacesRow.person_id == person_id, SpacesRow.revision == previous)
                stmt = stmt.values(**values)
            if session.scalar(stmt.returning(SpacesRow.revision)) is None:
                return None
            pin_write = self.db.insert()(DisplayPinsRow).values(person_id=person_id, pins=legacy_pins)
            session.execute(pin_write.on_conflict_do_update(
                index_elements=[DisplayPinsRow.person_id], set_={"pins": pin_write.excluded.pins},
            ))
            choice = self.db.insert()(DesktopChoiceRow).values(person_id=person_id, classic_desktop=spaces.classic_desktop)
            session.execute(choice.on_conflict_do_update(
                index_elements=[DesktopChoiceRow.person_id], set_={"classic_desktop": choice.excluded.classic_desktop},
            ))
            chooser_write = self.db.insert()(SpaceChooserRow).values(person_id=person_id, doc=chooser)
            session.execute(chooser_write.on_conflict_do_update(
                index_elements=[SpaceChooserRow.person_id], set_={"doc": chooser_write.excluded.doc},
            ))
        return spaces.model_copy(update={"updated_at": iso(now)})
