# SPDX-License-Identifier: Apache-2.0
"""CoT (Cursor on Target) XML for the TAK Server link: decode, validate, encode, and the position rules.

The rules are the ones `internal/cot` (Go, the LAN multicast side) enforces, so a TAK packet means the same on both
sides; the tests decode the Go package's fixtures (internal/cot/testdata) to keep them in step. Sources for the format
are in docs/architecture/TAK-NATIVE-COT-BRIDGE.md §2 (MITRE CoT base schema 2.0, TAK's protocol.txt). Nothing here is
copied from TAK's GPL-3.0 code.

Hostile input: at most 16 KiB per event, no DOCTYPE or ENTITY declaration (case-insensitive), one root element named
`event` with no namespace, nothing after it, coordinates and times checked (nothing before 2000, at most 5 minutes in
the future, stale at most a year after start). What OneMind writes: the modelled fields only, characters XML 1.0 cannot
carry removed, numbers in plain decimal form (TAK's unknown value as 9999999.0), at most 8 KiB.
"""

from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from xml.sax.saxutils import escape, quoteattr

VERSION = "2.0"
UNKNOWN = 9999999.0          # TAK sample files (Marker - Spot.cot)
UNKNOWN_PROTO = 999999.0     # TAK's cotevent.proto comment; read as unknown too
MAX_EVENT_BYTES = 16 * 1024
MAX_SEND_BYTES = 8 * 1024
MAX_UID_LEN = 256
MAX_CLOCK_SKEW = timedelta(minutes=5)
MAX_STALE_AHEAD = timedelta(days=366)
MIN_TIME = datetime(2000, 1, 1, tzinfo=UTC)
DEFAULT_STALE = timedelta(minutes=2)
UID_PREFIX = "onemind-"      # OneMind's own uids: dropped on the way in, so no echo loop
XML_HEADER = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'

TYPE_RE = re.compile(r"^[a-z](-[A-Za-z0-9.]{1,16}){0,15}$")
HOW_RE = re.compile(r"^[a-z](-[a-z]{1,8}){0,7}$")
_DECL_RE = re.compile(rb"<!\s*(DOCTYPE|ENTITY)", re.IGNORECASE)
# XML 1.0 Char production: everything else is removed before writing.
_NOT_XML_CHAR = re.compile("[^\t\n\r\x20-퟿-�\U00010000-\U0010ffff]")

# What a OneMind thing is on a TAK map (CoT type atoms, AC takcot/mitre/types.txt): the box is a ground
# installation, a machine ground equipment, a sensor or camera a ground sensor.
TYPE_FOR = {"hub": "a-f-G-I", "machine": "a-f-G-E", "sensor": "a-f-G-E-S", "camera": "a-f-G-E-S"}


class CotError(ValueError):
    """An event that is refused; `reason` is a short code (too_large, doctype, invalid, not_shareable)."""

    def __init__(self, reason: str, message: str):
        super().__init__(message)
        self.reason = reason


def _invalid(message: str) -> CotError:
    return CotError("invalid", message)


@dataclass
class Event:
    uid: str
    type: str
    how: str
    time: datetime
    start: datetime
    stale: datetime
    lat: float
    lon: float
    hae: float = UNKNOWN
    ce: float = UNKNOWN
    le: float = UNKNOWN
    callsign: str | None = None
    endpoint: str | None = None
    group_name: str | None = None
    group_role: str | None = None
    takv: dict[str, str] = field(default_factory=dict)
    course: float | None = None
    speed: float | None = None
    battery: str | None = None
    remarks: str | None = None
    links: list[dict[str, str]] = field(default_factory=list)

    def validate(self, now: datetime | None) -> None:
        if not self.uid or len(self.uid) > MAX_UID_LEN:
            raise _invalid(f"uid must be 1 to {MAX_UID_LEN} characters")
        if any(ord(c) < 0x20 or ord(c) == 0x7F for c in self.uid):
            raise _invalid("uid has control characters")
        if not TYPE_RE.match(self.type):
            raise _invalid(f"type {self.type!r} is not a CoT type")
        if not HOW_RE.match(self.how):
            raise _invalid(f"how {self.how!r} is not a CoT how code")
        if self.time < MIN_TIME or self.start < MIN_TIME:
            raise _invalid("time and start must be after 2000")
        if self.stale < self.start:
            raise _invalid("stale is before start")
        if self.stale - self.start > MAX_STALE_AHEAD:
            raise _invalid("stale is more than a year after start")
        if now is not None and (self.time - now > MAX_CLOCK_SKEW or self.start - now > MAX_CLOCK_SKEW):
            raise _invalid("time or start is more than 5 minutes in the future")
        for v in (self.lat, self.lon, self.hae, self.ce, self.le):
            if not math.isfinite(v):
                raise _invalid("point has a NaN or infinite value")
        if not -90 <= self.lat <= 90 or not -180 <= self.lon <= 180:
            raise _invalid("lat or lon out of range")
        if self.ce < 0 or self.le < 0:
            raise _invalid("ce and le must not be negative")
        if not is_unknown(self.hae) and not -12000 <= self.hae <= 100000:
            raise _invalid("hae out of range")
        for v in (self.course, self.speed):
            if v is not None and not math.isfinite(v):
                raise _invalid("track has a NaN or infinite value")
        if self.course is not None and not 0 <= self.course <= 360:
            raise _invalid("track course out of range 0..360")
        if self.speed is not None and self.speed < 0:
            raise _invalid("track speed must not be negative")

    def is_stale(self, now: datetime) -> bool:
        return now >= self.stale


def is_unknown(v: float) -> bool:
    return v in (UNKNOWN, UNKNOWN_PROTO)


def _time(name: str, raw: str | None) -> datetime:
    if not raw:
        raise _invalid(f"{name} is required")
    try:
        t = datetime.fromisoformat(raw)
    except ValueError:
        raise _invalid(f"bad {name} time {raw[:40]!r}") from None
    if t.tzinfo is None:
        raise _invalid(f"{name} time has no zone")
    return t.astimezone(UTC)


def _num(el: ET.Element, name: str, default: float | None = None) -> float:
    raw = el.get(name)
    if raw is None:
        if default is None:
            raise _invalid(f"<{el.tag}> needs {name}")
        return default
    try:
        return float(raw)
    except ValueError:
        raise _invalid(f"<{el.tag}> {name} is not a number") from None


def decode(data: bytes, now: datetime | None = None) -> Event:
    """One CoT event from XML bytes. `now` None skips only the future-clock check."""
    if len(data) > MAX_EVENT_BYTES:
        raise CotError("too_large", f"the event is larger than {MAX_EVENT_BYTES} bytes")
    if _DECL_RE.search(data):
        raise CotError("doctype", "DOCTYPE and entity declarations are refused")
    try:
        root = ET.fromstring(data)  # one root only: expat refuses anything after it ("junk after document element")
    except ET.ParseError as e:
        raise _invalid(f"not well-formed XML ({e})") from None
    if root.tag.startswith("{"):
        raise _invalid("namespaced event element")
    if root.tag != "event":
        raise _invalid(f"root element is <{root.tag[:40]}>, not <event>")
    if root.get("version") != VERSION:
        raise _invalid(f"version {root.get('version')!r}, want {VERSION}")
    point = root.find("point")
    if point is None:
        raise _invalid("an event needs a <point>")
    ev = Event(
        uid=root.get("uid") or "", type=root.get("type") or "", how=root.get("how") or "",
        time=_time("time", root.get("time")), start=_time("start", root.get("start")),
        stale=_time("stale", root.get("stale")),
        lat=_num(point, "lat"), lon=_num(point, "lon"), hae=_num(point, "hae", UNKNOWN),
        ce=_num(point, "ce", UNKNOWN), le=_num(point, "le", UNKNOWN),
    )
    detail = root.find("detail")
    if detail is not None:
        if (c := detail.find("contact")) is not None:
            ev.callsign, ev.endpoint = c.get("callsign"), c.get("endpoint")
        if (g := detail.find("__group")) is not None:
            ev.group_name, ev.group_role = g.get("name"), g.get("role")
        if (t := detail.find("takv")) is not None:
            ev.takv = {k: t.get(k) for k in ("device", "platform", "os", "version") if t.get(k)}
        if (tr := detail.find("track")) is not None:
            ev.course, ev.speed = _num(tr, "course", 0.0), _num(tr, "speed", 0.0)
        if (s := detail.find("status")) is not None:
            ev.battery = s.get("battery")
        if (r := detail.find("remarks")) is not None:
            ev.remarks = (r.text or "").strip()
        ev.links = [{k: v for k in ("uid", "type", "relation") if (v := ln.get(k))} for ln in detail.findall("link")]
    ev.validate(now)
    return ev


def decimal(v: float) -> str:
    """A CoT number in plain decimal form (xs:decimal has no exponent); TAK's unknown value as 9999999.0."""
    if v == UNKNOWN:
        return "9999999.0"
    return format(Decimal(repr(float(v))), "f")


def _clean(s: str) -> str:
    return _NOT_XML_CHAR.sub("", s)


def _attr(name: str, value: str) -> str:
    return f" {name}={quoteattr(_clean(value))}"


def _ts(t: datetime) -> str:
    return t.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.") + f"{t.astimezone(UTC).microsecond // 1000:03d}Z"


def encode(ev: Event) -> bytes:
    """The event as TAK writes it: XML header, millisecond UTC times, the modelled fields only."""
    ev.validate(None)
    parts = [XML_HEADER, "<event", _attr("version", VERSION), _attr("uid", ev.uid), _attr("type", ev.type),
             _attr("how", ev.how), _attr("time", _ts(ev.time)), _attr("start", _ts(ev.start)),
             _attr("stale", _ts(ev.stale)), ">",
             "<point", *(_attr(k, decimal(v)) for k, v in
                         (("lat", ev.lat), ("lon", ev.lon), ("hae", ev.hae), ("ce", ev.ce), ("le", ev.le))), "/>",
             "<detail>"]
    if ev.callsign or ev.endpoint:
        parts += ["<contact", *(_attr(k, v) for k, v in (("callsign", ev.callsign), ("endpoint", ev.endpoint)) if v), "/>"]
    if ev.group_name or ev.group_role:
        parts += ["<__group", *(_attr(k, v) for k, v in (("name", ev.group_name), ("role", ev.group_role)) if v), "/>"]
    if ev.takv:
        parts += ["<takv", *(_attr(k, ev.takv[k]) for k in ("device", "platform", "os", "version") if ev.takv.get(k)), "/>"]
    if ev.course is not None or ev.speed is not None:
        parts += ["<track", _attr("course", decimal(ev.course or 0.0)), _attr("speed", decimal(ev.speed or 0.0)), "/>"]
    if ev.battery:
        parts += ["<status", _attr("battery", ev.battery), "/>"]
    if ev.remarks:
        parts += ["<remarks>", escape(_clean(ev.remarks)), "</remarks>"]
    for ln in ev.links:
        parts += ["<link", *(_attr(k, ln[k]) for k in ("uid", "type", "relation") if ln.get(k)), "/>"]
    parts += ["</detail>", "</event>"]
    out = "".join(parts).encode("utf-8")
    if len(out) > MAX_SEND_BYTES:
        raise CotError("too_large", f"the encoded event is larger than {MAX_SEND_BYTES} bytes")
    return out


# ---- the position rules (internal/cot/position.go) ----------------------------------------------------------------
@dataclass(frozen=True)
class Position:
    """One OneMind thing to send. Only things go out in this version: no person kind exists here, so a person's or a
    child's location cannot be sent by this code at all (the Go side's adult + opt-in rule is for a later phase)."""

    kind: str                 # hub | machine | sensor | camera
    id: str
    label: str
    lat: float
    lon: float
    time: datetime
    hae: float | None = None
    accuracy: float | None = None
    course: float | None = None
    speed: float | None = None
    note: str | None = None


def to_event(p: Position, *, box: str, stale: timedelta = DEFAULT_STALE) -> Event:
    if p.kind not in TYPE_FOR:
        raise CotError("not_shareable", f"{p.kind!r} positions are not sent to TAK")
    if not p.id or any(c.isspace() for c in p.id):
        raise _invalid("position id must be set and have no spaces")
    if p.lat == 0 and p.lon == 0:
        raise _invalid("0,0 is almost always a missing fix")
    t = p.time.astimezone(UTC)
    ev = Event(
        uid=f"{UID_PREFIX}{box}-{p.kind}-{p.id}", type=TYPE_FOR[p.kind], how="m-g", time=t, start=t, stale=t + stale,
        lat=p.lat, lon=p.lon, hae=UNKNOWN if p.hae is None else p.hae, ce=UNKNOWN if p.accuracy is None else p.accuracy,
        callsign=p.label or f"{p.kind} {p.id}", takv={"device": "OneMind", "platform": "OneMind OS"},
        course=p.course, speed=p.speed, remarks=p.note)
    ev.validate(None)
    return ev


@dataclass(frozen=True)
class Marker:
    """A thing a TAK device reported, as the OneMind map shows it. Display data only: it never makes OneMind act."""

    uid: str
    type: str
    how: str
    callsign: str
    lat: float
    lon: float
    time: datetime
    stale: datetime
    hae: float | None
    accuracy: float | None
    course: float | None
    speed: float | None
    remarks: str | None
    group: str | None

    def to_json(self) -> dict:
        return {"uid": self.uid, "type": self.type, "how": self.how, "callsign": self.callsign,
                "lat": self.lat, "lon": self.lon, "time": _ts(self.time), "stale": _ts(self.stale),
                "hae": self.hae, "accuracy_m": self.accuracy, "course": self.course, "speed": self.speed,
                "remarks": self.remarks, "group": self.group}


def kind_of(ev: Event) -> str:
    """What an inbound event is for OneMind: a map `marker`, `tasking` (t-*: never executed; a later phase turns it
    into an approval card), `chat` (b-t-f), or `other` (protocol and control messages)."""
    if ev.type.startswith("t-"):
        return "tasking"
    if ev.type.startswith("b-t-f"):
        return "chat"
    if ev.type.startswith("a-") or ev.type.startswith("b-m-p"):
        return "marker"
    return "other"


def from_event(ev: Event, now: datetime) -> Marker:
    """An inbound event as a map marker; refuses OneMind's own echoes, stale events and 0,0."""
    if ev.uid.startswith(UID_PREFIX):
        raise _invalid(f"event {ev.uid[:60]!r} is an echo of a OneMind marker")
    if ev.is_stale(now):
        raise _invalid(f"event {ev.uid[:60]!r} is stale")
    if ev.lat == 0 and ev.lon == 0:
        raise _invalid(f"event {ev.uid[:60]!r} has no fix (0,0)")
    return Marker(uid=ev.uid, type=ev.type, how=ev.how, callsign=(ev.callsign or ev.uid)[:120], lat=ev.lat, lon=ev.lon,
                  time=ev.time, stale=ev.stale, hae=None if is_unknown(ev.hae) else ev.hae,
                  accuracy=None if is_unknown(ev.ce) else ev.ce, course=ev.course, speed=ev.speed,
                  remarks=(ev.remarks or None) and ev.remarks[:500], group=ev.group_name)


class Framer:
    """Splits a TAK stream (TCP or TLS, protocol version 0) into events: one message ends at `</event>`
    (protocol.txt). A message that grows past the 16 KiB cap without ending is dropped and counted."""

    END = b"</event>"

    def __init__(self) -> None:
        self.buf = b""
        self.oversize = 0

    def feed(self, data: bytes) -> list[bytes]:
        self.buf += data
        out = []
        while (i := self.buf.find(self.END)) >= 0:
            msg, self.buf = self.buf[: i + len(self.END)].strip(), self.buf[i + len(self.END):]
            if len(msg) > MAX_EVENT_BYTES:
                self.oversize += 1
                continue
            out.append(msg)
        if len(self.buf) > MAX_EVENT_BYTES:
            self.buf = b""
            self.oversize += 1
        return out
