# SPDX-License-Identifier: Apache-2.0
"""WO-91, the output only: which kind of output the box's own screen plays through, how loud, and whether it is off.

Debian's PipeWire and WirePlumber do the sound. The screen's session looks and writes a small report beside outputs.json
(os/rootfs/layers/onemind/usr/lib/onemind/onemind_sound.py); this module decides whether to believe it. Believed is only

    a small plain file of the screen's own account            (screenprograms._session_text: no link, no pipe)
    signed with the launch generation of the seat live now    (so of this box and this session, and not changed)
    not older than ten seconds and never older than the last  (the kernel's clock since the start, which nobody can set)

Everything else is a plain reason and no value. Nothing here runs a program, opens a socket or changes the sound."""

from __future__ import annotations

import hashlib
import hmac
import json
import threading
import time
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, ValidationError

from .screenprograms import _session_text

PURPOSE = b"onemind sound report 1\n"   # also in onemind_sound.py
MAX_REPORT = 1024
MAX_AGE_MS = 10_000   # the session looks every 3 seconds, and one look takes 4 at most

Kind = Literal["speakers", "headphones", "monitor", "bluetooth", "other"]
Told = Literal["no_output", "unconfirmed", "no_server", "unreadable"]
Reason = Literal["other_machine", "no_session", "no_report", "report_refused", "stale", "out_of_order",
                 "no_output", "unconfirmed", "no_server", "unreadable"]
Level = Annotated[StrictInt, Field(ge=0, le=999)]


class SoundOutput(BaseModel):
    available: bool = Field(description="true when the box's own screen has just reported a real output; false: `reason` says why not")
    reason: Reason | None = Field(description="other_machine: only the hub's own computer can answer; no_session: nobody is signed in on its "
                                              "screen, or it is locked; no_report, report_refused, stale, out_of_order: nothing the hub may "
                                              "believe; no_output: no loudspeaker or headphones chosen; unconfirmed: Debian does not say that "
                                              "the chosen output is hardware; no_server, unreadable: the sound cannot be read now")
    kind: Kind | None = Field(description="what Debian calls the chosen output, from a closed list; never its name")
    level: int | None = Field(description="the volume in percent, above 100 when amplified; null also when left and right differ")
    muted: bool | None = Field(description="true while the sound is off")


class _Ready(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: Annotated[StrictInt, Field(ge=1, le=1)]
    boot_ms: Annotated[StrictInt, Field(ge=0)]
    state: Literal["ready"]
    kind: Kind
    level: Level | None
    muted: StrictBool


class _Not(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: Annotated[StrictInt, Field(ge=1, le=1)]
    boot_ms: Annotated[StrictInt, Field(ge=0)]
    state: Told
    kind: None
    level: None
    muted: None


def boot_ms() -> int:
    return time.clock_gettime_ns(getattr(time, "CLOCK_BOOTTIME", time.CLOCK_MONOTONIC)) // 1_000_000


def unavailable(reason: Reason) -> SoundOutput:
    return SoundOutput(available=False, reason=reason, kind=None, level=None, muted=None)


def _believed(text: str, generation: str) -> tuple[str, _Ready | _Not] | None:
    try:
        doc = json.loads(text)
        report, mac = doc["report"], doc["mac"]
        want = hmac.new(generation.encode(), PURPOSE + report.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(want.encode(), mac.encode()):
            return None
        body = json.loads(report)
        return report, (_Ready if body["state"] == "ready" else _Not).model_validate(body)
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError, ValidationError):
        return None


class SoundReports:
    """Reads the report, and remembers the last one believed so that an older one put back is noticed."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self._last: tuple[str, int, str] | None = None   # generation, time, text; in memory only
        self._lock = threading.Lock()

    def read(self, generation: str) -> SoundOutput:
        with self._lock:
            text = _session_text(self.path, MAX_REPORT)
            now = boot_ms()   # after the file, so an honest report is never from the future
            if not text:
                return unavailable("no_report")
            found = _believed(text, generation)
            if found is None:
                return unavailable("report_refused")
            report, body = found
            if not 0 <= now - body.boot_ms <= MAX_AGE_MS:
                return unavailable("stale")
            if self._last is not None and self._last[0] == generation:
                _, at, seen = self._last
                if body.boot_ms < at or (body.boot_ms == at and report != seen):
                    return unavailable("out_of_order")
            self._last = (generation, body.boot_ms, report)
        if isinstance(body, _Not):
            return unavailable(body.state)
        return SoundOutput(available=True, reason=None, kind=body.kind, level=body.level, muted=body.muted)
