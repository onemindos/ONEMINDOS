# SPDX-License-Identifier: Apache-2.0
"""I2: where this box is, read from gpsd (Debian's own GNSS daemon) and never parsed by us from NMEA.

gpsd listens on loopback only (TCP 2947, no `-G`; see os/rootfs/layers/onemind/usr/lib/systemd/system/
onemind-gpsd@.service) and starts only when a GNSS receiver appears (a udev rule). Here the gateway opens
that socket with asyncio, asks for the JSON stream (`?WATCH={"enable":true,"json":true}`) and keeps the
classes it needs: VERSION and DEVICES (is a receiver there), TPV (the fix) and SKY (satellites).

Rules measured on gpsd 3.25 (research/DEBIAN-PACKAGES.md): an early TPV has mode 1 (no fix) and often lacks
`time`, `speed` and `track`, so every field is optional; `mode < 2` is "no fix" and then no position is
reported at all, never the last guess. No gpsd on the box (no receiver was ever plugged in) is not an error.
"""

from __future__ import annotations

import asyncio
import json
import math
from dataclasses import dataclass, field
from typing import Any

WATCH = b'?WATCH={"enable":true,"json":true}\n'
MAX_LINES = 64
MAX_LINE_BYTES = 64 * 1024


@dataclass
class Feed:
    """What the stream has said so far."""

    version: str | None = None
    devices: list[str] = field(default_factory=list)
    tpv: dict[str, Any] | None = None
    sky: dict[str, Any] | None = None

    def add(self, line: str) -> None:
        """Take one JSON line from gpsd; anything that is not an object with a class is ignored."""
        try:
            msg = json.loads(line)
        except ValueError:
            return
        if not isinstance(msg, dict):
            return
        kind = msg.get("class")
        if kind == "VERSION" and isinstance(msg.get("release"), str):
            self.version = msg["release"]
        elif kind == "DEVICES" and isinstance(msg.get("devices"), list):
            self.devices = [d["path"] for d in msg["devices"] if isinstance(d, dict) and isinstance(d.get("path"), str)]
        elif kind == "DEVICE" and isinstance(msg.get("path"), str):
            if msg.get("activated") == 0:
                self.devices = [p for p in self.devices if p != msg["path"]]
            elif msg["path"] not in self.devices:
                self.devices.append(msg["path"])
        elif kind == "TPV":
            self.tpv = msg
        elif kind == "SKY":
            self.sky = msg

    @property
    def has_fix(self) -> bool:
        return fix_mode(self.tpv) >= 2


def fix_mode(tpv: dict[str, Any] | None) -> int:
    mode = (tpv or {}).get("mode")
    return mode if isinstance(mode, int) and not isinstance(mode, bool) and mode >= 0 else 0


def _num(v: Any, lo: float | None = None, hi: float | None = None) -> float | None:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        return None
    if (lo is not None and v < lo) or (hi is not None and v > hi):
        return None
    return float(v)


def summarise(feed: Feed | None) -> dict[str, Any]:
    """The plain answer for the API from a feed; feed None means nothing listens on gpsd's port."""
    out: dict[str, Any] = {"present": feed is not None, "receiver": None, "fix": "none", "latitude": None,
                           "longitude": None, "altitude_m": None, "speed_mps": None, "track_deg": None,
                           "accuracy_m": None, "time": None, "satellites_used": None, "satellites_seen": None}
    if feed is None:
        return out
    out["receiver"] = feed.devices[0] if feed.devices else None
    sky = feed.sky or {}
    sats = sky.get("satellites")
    if isinstance(sats, list):
        rows = [s for s in sats if isinstance(s, dict)]
        out["satellites_seen"] = len(rows)
        out["satellites_used"] = sum(1 for s in rows if s.get("used") is True)
    mode = fix_mode(feed.tpv)
    tpv = feed.tpv or {}
    lat, lon = _num(tpv.get("lat"), -90, 90), _num(tpv.get("lon"), -180, 180)
    if mode < 2 or lat is None or lon is None:
        return out  # no fix (or a TPV without coordinates): report no position, never a stale one
    out["fix"] = "3d" if mode >= 3 else "2d"
    out["latitude"], out["longitude"] = lat, lon
    alt = tpv.get("altHAE", tpv.get("alt"))
    out["altitude_m"] = _num(alt) if mode >= 3 else None
    out["speed_mps"] = _num(tpv.get("speed"), 0)
    out["track_deg"] = _num(tpv.get("track"), 0, 360)
    errs = [e for e in (_num(tpv.get("eph")), _num(tpv.get("epx")), _num(tpv.get("epy"))) if e is not None]
    out["accuracy_m"] = max(errs) if errs else None
    out["time"] = tpv["time"] if isinstance(tpv.get("time"), str) else None
    return out


async def read(addr: str, timeout: float = 3.0) -> Feed | None:
    """Ask gpsd on addr ("127.0.0.1:2947") for its stream until a fix arrives or timeout seconds pass.
    None when nothing listens (no receiver was plugged in, so the unit never started)."""
    host, _, port = addr.rpartition(":")
    try:
        reader, writer = await asyncio.wait_for(asyncio.open_connection(host.strip("[]"), int(port), limit=MAX_LINE_BYTES), timeout)
    except (OSError, ValueError, asyncio.TimeoutError):
        return None
    feed = Feed()

    async def pump() -> None:
        writer.write(WATCH)
        await writer.drain()
        for _ in range(MAX_LINES):
            line = await reader.readline()
            if not line:
                return
            feed.add(line.decode("utf-8", "replace"))
            if feed.has_fix and feed.sky is not None:
                return

    try:
        await asyncio.wait_for(pump(), timeout)
    except (OSError, ValueError, asyncio.TimeoutError):
        pass  # whatever arrived before the stop is the answer
    finally:
        writer.close()
        try:
            await writer.wait_closed()
        except OSError:
            pass
    return feed
