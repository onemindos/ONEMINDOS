# SPDX-License-Identifier: Apache-2.0
"""One source of truth for how the box looks (TASKS-G founder note 12:35 PM ET, "theme from the box").

The hub, the phone and the desktop app read the same answer from `GET /v1/appearance`: light or dark, the accent
(four colour roles per theme, each already checked for WCAG AA against the Atlas surfaces), the wallpaper reference
and the brand. The person's own choices come from their Home document (`/v1/me/home`, `appearance`); the box adds
the accent colours and the brand. Nothing here is a second store: change the Home appearance and this changes.

Accent colours come from `appearance_accents.json`, generated from `ui/src/customize/accents.ts` so the dashboard,
phone and desktop derive the same set. `tests/test_appearance.py` re-checks the contrast rule on every set.
"""
from __future__ import annotations

import hashlib
import json
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

_CATALOG = Path(__file__).with_name("appearance_accents.json")

# brand/brand.json: the names and the accent seed. The logo files stay in the clients (they ship the artwork).
BRAND_NAME = "OneMind OS"
BRAND_SHORT_NAME = "OneMind"
BRAND_RED = "#FF333A"


@lru_cache(maxsize=1)
def catalog() -> dict:
    return json.loads(_CATALOG.read_text(encoding="utf-8"))


class AccentSet(BaseModel):
    """The four accent roles of the design tokens for one theme."""
    model_config = ConfigDict(extra="forbid")
    accent: str = Field(pattern=r"^#[0-9a-f]{6}$")
    hover: str = Field(pattern=r"^#[0-9a-f]{6}$")
    text: str = Field(pattern=r"^#[0-9a-f]{6}$", description="Text on top of the accent colour.")
    soft: str = Field(pattern=r"^#[0-9a-f]{6}$", description="A quiet tint of the accent for backgrounds.")


class AccentView(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    name: str
    source: Literal["chosen", "default"] = Field(
        description="`chosen` when the person picked this preset; `default` when they follow the wallpaper or an unknown name (the box has no wallpaper colour table yet).")
    light: AccentSet
    dark: AccentSet


class WallpaperView(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(description="The wallpaper's catalogue id. A client that does not ship it keeps its plain background.")


class BrandView(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    short_name: str
    box_name: str = Field(description="The name the owner gave this box.")
    red: str = Field(description="OneMind Red exactly as the logo draws it.")
    logo_light: Literal["color"] = "color"
    logo_dark: Literal["on-dark"] = "on-dark"


class AppearanceView(BaseModel):
    """The box's look as one person sees it."""
    model_config = ConfigDict(extra="forbid")
    version: Literal[1] = 1
    mode: Literal["system", "light", "dark"] = Field(description="`system` means follow the device; the device may override this.")
    accent: AccentView
    wallpaper: WallpaperView
    density: Literal["comfortable", "compact"]
    reduce_transparency: bool
    reduce_motion: Literal["system", "on", "off"]
    brand: BrandView
    from_person: bool = Field(description="True when these are this person's own saved choices; false when nobody has chosen yet and these are the box defaults.")


def resolve(stored: dict | None, box_name: str) -> dict:
    """The appearance for a person's stored Home document (or None), with the box's accent and brand."""
    cat = catalog()
    ap = (stored or {}).get("appearance") or {}
    wanted = ap.get("accent", "wallpaper")
    chosen = wanted in cat["accents"]
    accent_id = wanted if chosen else cat["default"]
    preset = cat["accents"][accent_id]
    return {
        "version": 1,
        "mode": ap.get("theme", "system"),
        "accent": {"id": accent_id, "name": preset["name"], "source": "chosen" if chosen else "default",
                   "light": preset["light"], "dark": preset["dark"]},
        "wallpaper": {"id": ap.get("wallpaper", "om-dusk-01")},
        "density": ap.get("density", "comfortable"),
        "reduce_transparency": ap.get("reduce_transparency", False),
        "reduce_motion": ap.get("reduce_motion", "system"),
        "brand": {"name": BRAND_NAME, "short_name": BRAND_SHORT_NAME, "box_name": box_name, "red": BRAND_RED,
                  "logo_light": "color", "logo_dark": "on-dark"},
        "from_person": bool(stored and stored.get("appearance")),
    }


def etag_of(view: dict) -> str:
    digest = hashlib.sha256(json.dumps(view, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return f'"{digest[:20]}"'
