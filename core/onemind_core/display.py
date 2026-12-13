# SPDX-License-Identifier: Apache-2.0
"""I17: the box's own screen: when it blanks, how bright it is, and each monitor's size and rotation.

The owner's settings live in one file, `settings.json`, in /data/onemind/display (the one directory the gateway may
write, like the kiosk flag). From them the gateway renders the three small files the screen session reads
(os/rootfs/layers/onemind/usr/lib/onemind/onemind_display.py):

    swayidle.conf   lock the screen after N minutes of no input (swaylock, worklist 60), blank every output after
                    M minutes, wake it on the first input (wlopm)
    kanshi.conf     a profile per remembered monitor, and one for all of them when several are saved
    brightness      the backlight percent for brightnessctl, or empty
    main-screen     the monitor the owner chose as the main screen (issue #2347), or empty for automatic

Monitors are remembered by what kanshi matches on, "make model serial" (the connector name only when the monitor
reports none), so the same monitor on another port, or after a hot-plug, comes back as the owner set it. The list of
monitors and their modes comes from the session, which writes `wlr-randr --json` to a file the gateway reads here.
A mode is accepted only when a connected monitor lists it, so a typo can never blank the panel.

Issue #2347 (docs/learning/box-screen-design.md): the dashboard always opens on one main screen. Automatic is the
owner's choice when connected, else an external monitor while a laptop's lid is closed, else the built-in panel, else
the first output; the session decides and reports the main screen now in `main.json`. The owner's choice must be a
monitor that is connected when it is picked (or the one already saved), and it is kept in /data, so it survives reboots
and updates.

Nothing here runs a program or opens a socket; the gateway holds no privilege over the screen.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from .jsonbody import JsonBody
from .sections import config_section

MAX_OUTPUTS = 8
MAX_BLANK_MINUTES = 720
OUTPUT_RE = re.compile(r"^[A-Za-z0-9._,/() +-]{1,120}$")
CONNECTOR_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,39}$")  # eDP-1, HDMI-A-1, DP-2: never a path
MODE_RE = re.compile(r"^[0-9]{3,5}x[0-9]{3,5}(@[0-9]{1,3}(\.[0-9]{1,3})?Hz)?$")
Rotation = Literal["normal", "90", "180", "270"]
MAX_OUTPUTS_FILE = 256 * 1024
DEFAULT_LOCK_MINUTES = 10  # worklist 60: a screen left signed in locks by default
LOCK_COMMAND = "/usr/lib/onemind/onemind-display lock"


@config_section("display")
@dataclass(frozen=True)
class DisplaySettings:
    dir: Path = Path("/data/onemind/display")                      # ONEMIND_DISPLAY_DIR: written by the gateway
    outputs_file: Path = Path("/run/onemind-display/outputs.json")  # ONEMIND_DISPLAY_OUTPUTS_FILE: written by the session
    main_file: Path = Path("/run/onemind-display/main.json")        # ONEMIND_DISPLAY_MAIN_FILE: the main screen now


class OutputSetting(JsonBody):
    model_config = ConfigDict(extra="forbid")
    output: str = Field(pattern=OUTPUT_RE.pattern, description="the monitor as GET /v1/system/display lists it: its `id` (make, model and serial)")
    mode: str | None = Field(default=None, pattern=MODE_RE.pattern, description="WIDTHxHEIGHT or WIDTHxHEIGHT@HzHz from the monitor's own modes; null keeps its preferred mode")
    rotation: Rotation = "normal"


class DisplayChange(JsonBody):
    """PUT /v1/system/display: the whole setting, replaced."""

    model_config = ConfigDict(extra="forbid")
    blank_after_minutes: int = Field(ge=0, le=MAX_BLANK_MINUTES, description="the screen goes dark after this many minutes without input; 0 never blanks it")
    lock_after_minutes: int = Field(default=DEFAULT_LOCK_MINUTES, ge=0, le=MAX_BLANK_MINUTES,
                                    description="the screen locks after this many minutes without input, and whatever is signed in "
                                                "on it is refused until someone unlocks it with their password; 0 never locks it")
    brightness_percent: int | None = Field(default=None, ge=5, le=100, description="backlight level for a built-in panel; null leaves it as the hardware has it")
    outputs: list[OutputSetting] = Field(default_factory=list, max_length=MAX_OUTPUTS)
    main_screen: str | None = Field(default=None, pattern=OUTPUT_RE.pattern,
                                    description="the monitor the dashboard opens on, as GET /v1/system/display lists it (its `id`); "
                                                "null is automatic: an external monitor while a laptop's lid is closed, else the "
                                                "built-in panel, else the first one")


class Mode(BaseModel):
    mode: str
    preferred: bool
    current: bool


class Monitor(BaseModel):
    id: str = Field(description="what a saved setting is matched on: make, model and serial; the connector name when the monitor reports none")
    connector: str = Field(description="the port it is on now, e.g. eDP-1 or HDMI-A-1")
    name: str | None = None
    enabled: bool
    rotation: Rotation | None
    modes: list[Mode]


class DisplayView(BaseModel):
    blank_after_minutes: int
    lock_after_minutes: int
    brightness_percent: int | None
    outputs: list[OutputSetting]
    monitors: list[Monitor] = Field(description="the monitors connected now; empty when the box has no screen session running")
    monitors_known: bool = Field(description="false when the screen session has not reported its monitors, so modes cannot be offered")
    main_screen: str | None = Field(default=None, description="the owner's choice of main screen; null is automatic")
    main_now: str | None = Field(default=None, description="the connector the dashboard is on now (the session's choice by the rule); "
                                                           "null when the screen session has not reported it")
    apply: str = "The screen picks the change up within a few seconds."


DEFAULT = DisplayChange(blank_after_minutes=0, lock_after_minutes=DEFAULT_LOCK_MINUTES, brightness_percent=None, outputs=[])


def _clean(v: Any, limit: int = 120) -> str:
    return re.sub(r"[^A-Za-z0-9._,/() +-]", "", v)[:limit].strip() if isinstance(v, str) else ""


def monitors(path: Path) -> list[Monitor] | None:
    """The connected monitors from the session's `wlr-randr --json` file; None when it is missing or unreadable."""
    try:
        if path.stat().st_size > MAX_OUTPUTS_FILE:
            return None
        doc = json.loads(path.read_text())
    except (OSError, ValueError):
        return None
    if not isinstance(doc, list):
        return None
    out: list[Monitor] = []
    for head in doc[:MAX_OUTPUTS * 4]:
        if not isinstance(head, dict):
            continue
        connector = _clean(head.get("name"), 40)
        if not CONNECTOR_RE.match(connector):
            continue
        ident = " ".join(x for x in (_clean(head.get("make")), _clean(head.get("model")), _clean(head.get("serial"))) if x)
        modes: list[Mode] = []
        for m in head.get("modes") or []:
            w, h, r = (m.get(k) if isinstance(m, dict) else None for k in ("width", "height", "refresh"))
            if all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in (w, h)) and 0 < w < 100000 and 0 < h < 100000:
                hz = f"@{round(r, 3):g}Hz" if isinstance(r, (int, float)) and not isinstance(r, bool) and 0 < r < 1000 else ""
                modes.append(Mode(mode=f"{int(w)}x{int(h)}{hz}", preferred=m.get("preferred") is True, current=m.get("current") is True))
        t = head.get("transform")
        out.append(Monitor(id=ident if OUTPUT_RE.match(ident) else connector, connector=connector,
                           name=_clean(head.get("description")) or None, enabled=head.get("enabled") is not False,
                           rotation=t if t in ("normal", "90", "180", "270") else None, modes=modes[:200]))
    # Two monitors of one model without serial numbers report the same make and model: each is then known by its
    # connector, so the owner can tell them apart (onemind_display.monitor_id does the same).
    shared = {m.id for m in out if m.id != m.connector and sum(1 for n in out if n.id == m.id) > 1}
    return [m.model_copy(update={"id": m.connector}) if m.id in shared else m for m in out]


def main_now(path: Path) -> str | None:
    """The connector the session made the main screen (`main.json`), or None when it has not reported one."""
    try:
        if path.stat().st_size > 4096:
            return None
        doc = json.loads(path.read_text())
    except (OSError, ValueError):
        return None
    name = doc.get("connector") if isinstance(doc, dict) else None
    return name if isinstance(name, str) and CONNECTOR_RE.match(name) else None


def problems(change: DisplayChange, connected: list[Monitor] | None, saved: str | None = None) -> list[str]:
    """Why this setting cannot be saved, in plain words; [] when it can. `saved` is the main screen saved before: it may
    stay while its monitor is unplugged."""
    out: list[str] = []
    if change.main_screen is not None and change.main_screen != saved:
        if connected is None:
            out.append(f"cannot choose {change.main_screen} as the main screen: the screen session has not reported its monitors")
        elif not any(change.main_screen in (m.id, m.connector) for m in connected):
            out.append(f"{change.main_screen} is not connected, so it cannot be the main screen")
    seen: set[str] = set()
    for o in change.outputs:
        if o.output in seen:
            out.append(f"{o.output} is listed twice")
        seen.add(o.output)
        if o.mode is None:
            continue
        if connected is None:
            out.append(f"cannot check the mode {o.mode}: the screen session has not reported its monitors")
            continue
        mon = next((m for m in connected if o.output in (m.id, m.connector)), None)
        if mon is None:
            out.append(f"{o.output} is not connected, so its mode cannot be checked")
        elif o.mode not in {m.mode for m in mon.modes} and o.mode not in {m.mode.split("@")[0] for m in mon.modes}:
            out.append(f"{o.output} has no mode {o.mode}")
    return out


def swayidle_conf(change: DisplayChange) -> str:
    head = "# Written by the OneMind gateway from settings.json (I17). Do not edit.\n"
    lock = (f"timeout {change.lock_after_minutes * 60} '{LOCK_COMMAND}'\n" if change.lock_after_minutes
            else "# The owner chose never to lock the screen.\n")
    if change.blank_after_minutes == 0:
        return head + lock + "# The owner chose never to blank the screen.\n"
    return head + lock + f"timeout {change.blank_after_minutes * 60} 'wlopm --off \"*\"' resume 'wlopm --on \"*\"'\n"


def _out(o: OutputSetting) -> str:
    mode = f" mode {o.mode}" if o.mode else ""
    return f'    output "{o.output}" enable{mode} transform {o.rotation}\n'


def kanshi_conf(change: DisplayChange) -> str:
    """One profile per remembered monitor, and, with several, one for all of them first so it wins when all are connected."""
    head = "# Written by the OneMind gateway from settings.json (I17). Do not edit.\n"
    profiles = []
    if len(change.outputs) > 1:
        profiles.append("profile onemind-all {\n" + "".join(_out(o) for o in change.outputs) + "}\n")
    for i, o in enumerate(change.outputs):
        profiles.append(f"profile onemind-{i} {{\n{_out(o)}}}\n")
    return head + "\n".join(profiles)


def files(change: DisplayChange) -> dict[str, str]:
    return {"settings.json": json.dumps(change.model_dump(), indent=2) + "\n", "swayidle.conf": swayidle_conf(change),
            "kanshi.conf": kanshi_conf(change),
            "brightness": f"{change.brightness_percent}\n" if change.brightness_percent is not None else "\n",
            "main-screen": f"{change.main_screen}\n" if change.main_screen is not None else "\n"}


def load(folder: Path) -> DisplayChange:
    try:
        return DisplayChange.model_validate(json.loads((folder / "settings.json").read_text()))
    except (OSError, ValueError):
        return DEFAULT


def save(folder: Path, change: DisplayChange) -> None:
    """Write every file atomically, settings.json last: a reader that sees it new sees the others new too."""
    folder.mkdir(parents=True, exist_ok=True)
    for name, text in sorted(files(change).items(), key=lambda kv: kv[0] == "settings.json"):
        tmp = folder / f".{name}.tmp"
        tmp.write_text(text)
        os.replace(tmp, folder / name)


def view(change: DisplayChange, connected: list[Monitor] | None, now: str | None = None) -> DisplayView:
    return DisplayView(blank_after_minutes=change.blank_after_minutes, lock_after_minutes=change.lock_after_minutes,
                       brightness_percent=change.brightness_percent,
                       outputs=change.outputs, monitors=connected or [], monitors_known=connected is not None,
                       main_screen=change.main_screen, main_now=now)
