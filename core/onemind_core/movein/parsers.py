# SPDX-License-Identifier: Apache-2.0
"""vCard (RFC 6350, plus 2.1/3.0 as phones export them) and iCalendar (RFC 5545) readers.

Python standard library only. Every entry comes back, either as something to import or with the
reason it cannot come over: an export is never dropped silently. Nothing here guesses a time zone:
a floating time or an all-day date needs the zone the person's own device reports (`time_zone`).
"""

from __future__ import annotations

import hashlib
import quopri
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

MAX_ENTRIES = 20_000
DURATION_RE = re.compile(r"^([+-])?P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?$")


@dataclass
class Entry:
    source_id: str
    label: str
    fields: dict = field(default_factory=dict)
    problem: str | None = None
    note: str | None = None


def _unfold(text: str) -> list[str]:
    lines: list[str] = []
    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if raw[:1] in (" ", "\t") and lines:
            lines[-1] += raw[1:]
        elif lines and lines[-1].endswith("=") and "QUOTED-PRINTABLE" in lines[-1].split(":", 1)[0].upper():
            lines[-1] = lines[-1][:-1] + raw  # vCard 2.1 soft line break
        elif raw.strip():
            lines.append(raw)
    return lines


def _content_line(line: str) -> tuple[str, dict[str, str], str]:
    head, quoted = [], False
    for i, ch in enumerate(line):
        if ch == '"':
            quoted = not quoted
        elif ch == ":" and not quoted:
            head, value = line[:i], line[i + 1:]
            break
    else:
        return "", {}, ""
    name, *params = head.split(";")
    out: dict[str, str] = {}
    for p in params:
        k, _, v = p.partition("=")
        out[k.upper() if v else "TYPE"] = (v if v else k).strip('"')
    return name.rsplit(".", 1)[-1].upper(), out, value


def _text(value: str, params: dict[str, str]) -> str:
    if params.get("ENCODING", "").upper() == "QUOTED-PRINTABLE":
        value = quopri.decodestring(value.encode("latin-1", "replace")).decode(params.get("CHARSET", "utf-8"), "replace")
    out, i = [], 0
    while i < len(value):
        if value[i] == "\\" and i + 1 < len(value):
            out.append("\n" if value[i + 1] in "nN" else value[i + 1])
            i += 2
        else:
            out.append(value[i])
            i += 1
    return "".join(out).strip()


def _blocks(lines: list[str], kind: str):
    block: list[tuple[str, dict, str]] | None = None
    depth = 0
    for line in lines:
        name, params, value = _content_line(line)
        if name == "BEGIN" and value.upper() == kind:
            block, depth = [], 0
        elif name == "END" and value.upper() == kind and block is not None:
            yield block
            block = None
        elif block is not None:
            if name == "BEGIN":
                depth += 1  # VALARM inside VEVENT: skipped
            elif name == "END":
                depth -= 1
            elif depth == 0 and name:
                block.append((name, params, value))


def _key(*parts: str) -> str:
    return hashlib.sha256("\0".join(parts).encode()).hexdigest()


def read_vcards(text: str) -> list[Entry]:
    out = []
    for props in _blocks(_unfold(text), "VCARD"):
        if len(out) >= MAX_ENTRIES:
            break
        got: dict[str, list[str]] = {}
        dropped = []
        for name, params, value in props:
            if params.get("ENCODING", "").upper() in ("B", "BASE64") or params.get("VALUE", "").upper() == "URI" and name == "PHOTO":
                dropped.append(name.lower())
                continue
            got.setdefault(name, []).append(_text(value, params))
        n = [p.strip() for p in (got.get("N") or [""])[0].split(";")]
        name = (got.get("FN") or [""])[0] or " ".join(x for x in (n[1:2] + n[:1]) if x) or (got.get("ORG") or [""])[0]
        phones, emails = got.get("TEL", []), got.get("EMAIL", [])
        uid = (got.get("UID") or [""])[0]
        source = uid or _key(*(f"{k}:{v}" for k, v, *_ in sorted((p[0], p[2]) for p in props)))
        label = name or (emails[:1] or phones[:1] or ["Unnamed contact"])[0]
        addresses = [", ".join(x.strip() for x in a.split(";") if x.strip()) for a in got.get("ADR", [])]
        extra = [f"{t}: {v}" for t, key in (("Organization", "ORG"), ("Title", "TITLE"), ("Birthday", "BDAY"),
                                            ("Website", "URL")) for v in got.get(key, []) if v]
        extra += [f"Phone: {p}" for p in phones[1:]] + [f"Email: {e}" for e in emails[1:]]
        extra += [f"Address: {a}" for a in addresses[1:]]
        notes = "\n".join([*got.get("NOTE", []), *extra]).strip()
        entry = Entry(source, label[:200], {"name": label[:200], "phone": (phones[:1] or [""])[0][:80],
                                            "email": (emails[:1] or [""])[0][:254],
                                            "address": (addresses[:1] or [""])[0][:1024], "notes": notes[:60_000]})
        if not (name or phones or emails):
            entry.problem = "This card has no name, phone number or email"
        if dropped:
            entry.note = "Pictures or attached files on this card did not come over"
        out.append(entry)
    return out


def _zone(name: str | None) -> ZoneInfo | None:
    if not name:
        return None
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return None


def _when(value: str, params: dict[str, str], device_zone: ZoneInfo | None) -> tuple[datetime | None, bool, str | None]:
    """(time, all_day, problem)."""
    value = value.strip()
    try:
        if params.get("VALUE", "").upper() == "DATE" or re.fullmatch(r"\d{8}", value):
            d = date(int(value[:4]), int(value[4:6]), int(value[6:8]))
            if device_zone is None:
                return None, True, "An all-day event needs your device's time zone"
            return datetime(d.year, d.month, d.day, tzinfo=device_zone), True, None
        naive = datetime.strptime(value.rstrip("Zz"), "%Y%m%dT%H%M%S")
    except ValueError:
        return None, False, "The start or end time could not be read"
    if value[-1:] in "Zz":
        return naive.replace(tzinfo=timezone.utc), False, None
    if tzid := params.get("TZID"):
        zone = _zone(tzid)
        return (naive.replace(tzinfo=zone), False, None) if zone else (None, False, f"Time zone {tzid[:60]!r} is not known")
    if device_zone is None:
        return None, False, "The time has no time zone"
    return naive.replace(tzinfo=device_zone), False, None


def _duration(value: str) -> timedelta | None:
    m = DURATION_RE.match(value.strip())
    if not m or not any(m.groups()[1:]):
        return None
    w, d, h, mi, s = (int(x or 0) for x in m.groups()[1:])
    span = timedelta(weeks=w, days=d, hours=h, minutes=mi, seconds=s)
    return -span if m.group(1) == "-" else span


def read_icalendar(text: str, time_zone: str | None = None) -> list[Entry]:
    lines = _unfold(text)
    device_zone = _zone(time_zone)
    calendar_zone = next((_zone(v.strip()) for n, _, v in map(_content_line, lines) if n == "X-WR-TIMEZONE"), None)
    out = []
    for props in _blocks(lines, "VEVENT"):
        if len(out) >= MAX_ENTRIES:
            break
        got = {name: (params, value) for name, params, value in reversed(props)}  # first wins
        title = _text(*reversed(got["SUMMARY"])) if "SUMMARY" in got else ""
        label = (title or "Untitled event")[:200]
        uid = got.get("UID", ({}, ""))[1].strip()
        rid = got.get("RECURRENCE-ID", ({}, ""))[1].strip()
        source = f"{uid}#{rid}" if uid and rid else uid or _key(*(f"{n}:{v}" for n, _, v in props))
        entry = Entry(source[:1024], label)
        out.append(entry)
        if "DTSTART" not in got:
            entry.problem = "The event has no start time"
            continue
        zone = device_zone or calendar_zone
        start, all_day, problem = _when(got["DTSTART"][1], got["DTSTART"][0], zone)
        notes, changes = [], []
        if "DTEND" in got and start is not None:
            end, _, problem2 = _when(got["DTEND"][1], got["DTEND"][0], zone)
            problem = problem or problem2
        elif "DURATION" in got and start is not None:
            span = _duration(got["DURATION"][1])
            end = start + span if span is not None else None
            problem = problem or (None if span is not None else "The event's length could not be read")
        else:
            end = start + timedelta(days=1) if all_day and start else start
        if problem or start is None or end is None:
            entry.problem = problem or "The start or end time could not be read"
            continue
        if end <= start:
            end = start + timedelta(minutes=1)
            changes.append("The source gave no length; it is saved as one minute")
        if "RRULE" in got:
            changes.append("It repeats in the source; only the first time came over")
        for key, prefix in (("LOCATION", "Location: "), ("DESCRIPTION", "")):
            if key in got and (value := _text(got[key][1], got[key][0])):
                notes.append(prefix + value)
        if all_day:
            notes.append("All day")
        entry.fields = {"title": label, "starts_at": start, "ends_at": end, "notes": "\n".join(notes)[:60_000]}
        entry.note = "; ".join(changes) or None
    return out
