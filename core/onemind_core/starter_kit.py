# SPDX-License-Identifier: Apache-2.0
"""The optional starter kit offered on a new (trial) box: real Market apps and Space layouts, no records.

The kit is a reviewed data file (starter_kit.json). Reading it changes nothing: apps are installed
only through the normal install request and owner approval, and the Space layouts are saved by the
person with PUT /v1/me/spaces.
"""
import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .catalog import APP_ID_RE
from .spaces import Space

KIT_FILE = Path(__file__).resolve().parent / "starter_kit.json"


class KitApp(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=APP_ID_RE.pattern)
    why: str = Field(min_length=1, max_length=120)


class KitFile(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    version: Literal[1]
    apps: list[KitApp] = Field(min_length=1, max_length=8)
    spaces: list[Space] = Field(max_length=3)


class StarterKitApp(BaseModel):
    id: str
    name: str | None
    why: str = Field(description="One line on why the kit offers this app")
    status: str = Field(description="The app's install state, as in GET /v1/apps")
    installed: bool


class StarterKit(BaseModel):
    """GET /v1/starter-kit: what the kit offers on this box. Reading it installs and saves nothing."""
    version: Literal[1]
    apps: list[StarterKitApp] = Field(description="Only apps this box's Market offers to the caller")
    spaces: list[Space] = Field(description="Layouts only: every Space starts with no records")


def load_kit(path: Path = KIT_FILE) -> KitFile:
    return KitFile.model_validate(json.loads(path.read_text()))


def resolve(kit: KitFile, rows: list[dict]) -> StarterKit:
    """Join the kit with the catalog rows the caller may see; an app the Market lacks is left out."""
    by_id = {row["id"]: row for row in rows}
    apps = [StarterKitApp(id=a.id, name=by_id[a.id].get("name"), why=a.why, status=by_id[a.id]["status"],
                          installed=by_id[a.id]["installed"]) for a in kit.apps if a.id in by_id]
    return StarterKit(version=1, apps=apps, spaces=kit.spaces)
