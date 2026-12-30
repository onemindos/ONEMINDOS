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

SpaceID = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9-]{0,63}$")]
DisplayID = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$")]
WallpaperID = Annotated[str, Field(pattern=r"^[a-z][a-z0-9-]{0,63}$")]
Layout = Literal["one", "two", "main-side", "main-two", "grid"]
CAPACITY: dict[Layout, int] = {"one": 1, "two": 2, "main-side": 2, "main-two": 3, "grid": 4}
WINDOW_PATH = r"^/[A-Za-z0-9._~-]+(?:/[A-Za-z0-9._~-]+)*/?$"
RESERVED_PATHS = {"api", "action", "actions", "auth", "healthz", "openapi.json"}
DESKTOP_ID = "desktop"
MAX_SPACES = 10
# New or changed layouts must remain readable by the rollback slot.
MAX_WRITTEN_WINDOWS = 8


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
    windows: list[SpaceWindow] = Field(max_length=40)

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
    display_pins: dict[DisplayID, SpaceID] = Field(default_factory=dict, max_length=16)
    # The Spaces desktop is the default. A person who prefers the classic layout sets this on the box.
    classic_desktop: bool = False
    # Accept a GET document on PUT. Only the server sets the timestamp.
    updated_at: str | None = Field(default=None, max_length=40)

    @model_validator(mode="after")
    def active_space_exists(self) -> Self:
        ids = [space.id for space in self.spaces]
        if len(set(ids)) != len(ids):
            raise ValueError("space ids must be unique")
        first = self.spaces[0]
        if "overview" not in ids:
            raise ValueError("Overview must be present for older readers")
        if first.id != "overview" and (first.id != DESKTOP_ID or first.kind != "desktop"):
            raise ValueError("Desktop or Overview must be the first Space")
        if self.active_space_id not in ids:
            raise ValueError("active_space_id must reference an existing space")
        return self

    def preserve_saved_layouts(self, current: Self) -> Self:
        """An older client replaces the base Space without knowing its saved layouts."""
        extended = {"saved_layouts", "active_layout_id", "display_id"}
        by_id = {space.id: space for space in current.spaces}
        document = self.model_dump()
        for incoming, slot in zip(self.spaces, document["spaces"], strict=True):
            previous = by_id.get(incoming.id)
            if previous is None:
                continue
            missing = extended - incoming.model_fields_set
            slot.update(previous.model_dump(include=missing))
            if "saved_layouts" not in missing:
                ids = {layout.id for layout in incoming.saved_layouts}
                for index, layout in enumerate(previous.saved_layouts):
                    if layout.id not in ids and len(layout.windows) > MAX_WRITTEN_WINDOWS:
                        slot["saved_layouts"].insert(index, layout.model_dump())
                        ids.add(layout.id)
                if "active_layout_id" in missing and slot["active_layout_id"] not in ids:
                    # An explicitly removed layout cannot stay selected.
                    slot["active_layout_id"] = None
        return type(self).model_validate(document)

    def has_new_large_layout(self, current: Self) -> bool:
        existing = {(space.id, layout.id): layout for space in current.spaces for layout in space.saved_layouts}
        return any(
            len(layout.windows) > MAX_WRITTEN_WINDOWS and layout != existing.get((space.id, layout.id))
            for space in self.spaces for layout in space.saved_layouts
        )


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


def desktop_view(document: SpacesDocument, role: str | None, *, fresh: bool = False) -> SpacesDocument:
    """Present Desktop first while leaving the saved legacy document untouched."""
    spaces = document.spaces
    active = document.active_space_id
    desktop = next((space for space in spaces if space.id == DESKTOP_ID), None)
    if desktop is not None:
        if desktop.kind != "desktop":
            return document  # This person already uses the ID for a panel Space.
        return document.model_copy(update={"spaces": [desktop, *(space for space in spaces if space.id != DESKTOP_ID)]})

    if fresh:
        spaces = [space for space in spaces if space.id != "home"]
    pinned = set(document.display_pins.values())
    defaults = {space.id: space for space in default_spaces(role).spaces}
    untouched = {space.id for space in spaces if space.id not in pinned and space == defaults.get(space.id)}
    if len(spaces) == MAX_SPACES:
        replaceable = {"home", "system", "health", "apps"}
        replace = next((space.id for space in spaces if space.id in untouched & replaceable), None)
        if replace is None:
            return document
        spaces = [space for space in spaces if space.id != replace]

    desktop = Space(id=DESKTOP_ID, name="Desktop", kind="desktop", layout="one",
                    split=0.6, wallpaper="default", slots=[], place_id=None)
    return document.model_copy(update={
        "spaces": [desktop, *spaces],
        "active_space_id": DESKTOP_ID if active in untouched else active,
    })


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


class SpacesStore(SqlRepository):
    def get(self, person_id: str, *, role: str | None = None) -> tuple[SpacesDocument, int]:
        stmt = (
            select(SpacesRow, DisplayPinsRow.pins, DesktopChoiceRow.classic_desktop)
            .outerjoin(DisplayPinsRow, DisplayPinsRow.person_id == SpacesRow.person_id)
            .outerjoin(DesktopChoiceRow, DesktopChoiceRow.person_id == SpacesRow.person_id)
            .where(SpacesRow.person_id == person_id)
        )
        with self.db.session() as session:
            stored = session.execute(stmt).one_or_none()
            if stored is None:
                return default_spaces(role), 0
            row, pins, classic = stored
            layout = SpacesDocument.model_validate({**row.doc, "updated_at": iso(row.updated_at)})
            saved_ids = {space.id for space in layout.spaces}
            pins = {key: space_id for key, space_id in (pins or {}).items() if space_id in saved_ids}
            return layout.model_copy(update={"display_pins": pins, "classic_desktop": bool(classic)}), row.revision

    def save(self, person_id: str, spaces: SpacesDocument, now: datetime, previous: int) -> SpacesDocument | None:
        # Keep the rollback slot's required on-disk ordering. The route projects Desktop first.
        if spaces.spaces[0].id != "overview":
            overview = next(space for space in spaces.spaces if space.id == "overview")
            spaces = spaces.model_copy(update={"spaces": [overview, *(space for space in spaces.spaces if space.id != "overview")]})
        values = {"doc": spaces.model_dump(exclude={"updated_at", "display_pins", "classic_desktop"}), "revision": previous + 1, "updated_at": now}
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
            choice = self.db.insert()(DesktopChoiceRow).values(person_id=person_id, classic_desktop=spaces.classic_desktop)
            session.execute(choice.on_conflict_do_update(
                index_elements=[DesktopChoiceRow.person_id], set_={"classic_desktop": choice.excluded.classic_desktop},
            ))
        return spaces.model_copy(update={"updated_at": iso(now)})
