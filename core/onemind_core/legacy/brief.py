# SPDX-License-Identifier: Apache-2.0
"""The morning and evening brief, assembled by fixed rules from views the person can already open.

No model is needed: every section is a plain fact with its source, its age and a link (ONEMIND-EXPERIENCE §2.4).
Legacy may word the same facts afterwards (routers/legacy.py), but it never adds or changes one.

A section the person may not read (403/404 from its own route) is left out, so a role never learns
that the view exists. A view that fails for another reason is shown as "unavailable", never as zero.
"""

import json
from collections import Counter
from datetime import datetime, time, timedelta
from urllib.parse import quote
from zoneinfo import ZoneInfo

from pydantic import ValidationError

from ..builtin_apps.calendar.record import parse_event
from .context import overnight_bounds

SERIOUS = ("warning", "critical", "emergency")
HIDDEN = (403, 404)
EVENT_WORDS = {
    "action.approved": ("request approved", "requests approved"),
    "action.failed": ("request failed", "requests failed"),
    "action.rolled_back": ("change rolled back", "changes rolled back"),
    "app.unhealthy": ("app became unhealthy", "app health warnings"),
    "app.healthy": ("app recovered", "apps recovered"),
    "app.status": ("app status change", "app status changes"),
    "node.status": ("machine status change", "machine status changes"),
}
CALENDAR_PAGE = 100


def period_of(now: datetime) -> str:
    return "morning" if now.hour < 12 else "afternoon" if now.hour < 18 else "evening"


def plural(count: int, one: str, many: str | None = None) -> str:
    return f"{count} {one if count == 1 else (many or one + 's')}"


def line(text: str, href: str | None = None, as_of: str | None = None) -> dict:
    return {"text": text, "href": href, "as_of": as_of}


def section(id_: str, title: str, state: str, source: str, lines: list[dict]) -> dict:
    return {"id": id_, "title": title, "state": state, "source": source, "lines": lines}


def when(value: datetime, zone: ZoneInfo, now: datetime) -> str:
    local = value.astimezone(zone)
    day = local.date() - now.date()
    prefix = "today" if day.days == 0 else "tomorrow" if day.days == 1 else local.strftime("%a %d %b")
    return f"{prefix} at {local.strftime('%H:%M')}"


def waiting(attention: dict) -> dict:
    approvals, alerts = attention["approvals"], attention["alerts"]
    if approvals is None and alerts is None:
        return section("waiting", "What waits for you", "unavailable", "approvals",
                       [line("Approvals and alerts could not be read from the box.")])
    lines = []
    if approvals is None:
        lines.append(line("Approvals could not be read.", "/approvals"))
    elif approvals:
        lines.append(line(plural(len(approvals), "decision") + " " + ("waits" if len(approvals) == 1 else "wait")
                          + " for you.", "/approvals"))
    serious = None if alerts is None else [a for a in alerts if a.get("severity") in SERIOUS]
    if serious is None:
        lines.append(line("Alerts could not be read.", "/alerts"))
    elif serious:
        lines.append(line(plural(len(serious), "serious alert") + " open.", "/alerts"))
    if lines:
        return section("waiting", "What waits for you", "attention", "approvals", lines)
    return section("waiting", "What waits for you", "ok", "approvals", [line("Nothing needs you.")])


def activity(id_: str, title: str, window: dict | None) -> dict | None:
    if window is None:
        return None  # the person cannot read the activity feed
    events = window["events"]
    if events is None:
        return section(id_, title, "unavailable", "feed", [line("Box activity could not be read.", "/feed")])
    counts = Counter(e["event"] for e in events)
    lines = [line(plural(n, *EVENT_WORDS[name]) + ".", "/feed") for name, n in counts.most_common() if name in EVENT_WORDS]
    if window.get("window_full"):
        lines.append(line("More happened than the brief reads; open Activity for all of it.", "/feed"))
    failed = counts["action.failed"] + counts["app.unhealthy"] + counts["action.rolled_back"]
    if not lines:
        return section(id_, title, "empty", "feed", [line("Nothing changed on the box.")])
    return section(id_, title, "attention" if failed else "ok", "feed", lines)


def next_event(rows: list[dict], zone: ZoneInfo, now: datetime, evening: bool) -> dict:
    title = "Tomorrow" if evening else "Your day"
    start_after = datetime.combine(now.date() + timedelta(days=1), time(0), zone) if evening else now
    until = start_after + timedelta(days=1) if evening else datetime.combine(now.date() + timedelta(days=1), time(0), zone)
    found = []
    for row in rows:
        if row.get("deleted") or row.get("kind") != "event":
            continue
        try:
            event = parse_event(row.get("body") or "")
        except ValidationError:
            continue
        if event is None:
            continue
        ends, starts = event.ends_at, event.starts_at
        # Something still running counts for "your day"; tomorrow lists only what starts tomorrow.
        if (starts >= start_after or (not evening and ends > now)) and starts < until:
            found.append((starts, row))
    partial = len(rows) >= CALENDAR_PAGE
    if not found:
        text = "Nothing on your calendar tomorrow." if evening else "Nothing else on your calendar today."
        lines = [line(text, "/apps/calendar")]
        if partial:
            lines.append(line(f"Only the first {CALENDAR_PAGE} events were read.", "/apps/calendar"))
        return section("day", title, "empty", "calendar", lines)
    found.sort(key=lambda item: item[0])
    starts, row = found[0]
    href = f"/apps/calendar/records/{quote(str(row['id']), safe='')}"
    lines = [line(f"Next: {row['title']}, {when(starts, zone, now)}.", href, row.get("updated_at"))]
    if len(found) > 1:
        lines.append(line(f"Then {plural(len(found) - 1, 'more event')}.", "/apps/calendar"))
    return section("day", title, "ok", "calendar", lines)


def backups(status: dict | None) -> dict | None:
    if status is None:
        return None
    if "health" not in status:
        return section("backups", "Your backups", "unavailable", "backups",
                       [line("Backups could not be read.", "/backups")])
    health, last = status.get("health"), status.get("last_success_at")
    if health == "not_configured":
        return section("backups", "Your backups", "not_set_up", "backups",
                       [line("Backups are not set up yet: " + (status.get("reason") or "no destination") + ".", "/backups")])
    lines = [line("Last backup finished." if last else "No backup has finished yet.", "/backups", last)]
    if status.get("last_verified_restore_at"):
        lines.append(line("A test restore was verified.", "/backups", status["last_verified_restore_at"]))
    if health != "ok":
        lines.append(line("Backups need a look: " + (status.get("reason") or health) + ".", "/backups"))
    return section("backups", "Your backups", "ok" if health == "ok" else "attention", "backups", lines)


def updates(status: dict | None) -> dict | None:
    if status is None:
        return None
    nodes = status.get("nodes")
    if not isinstance(nodes, list):
        return section("updates", "Updates", "unavailable", "updates", [line("Updates could not be read.", "/updates")])
    reporting = [n for n in nodes if n.get("reported")]
    if not reporting:
        return section("updates", "Updates", "not_set_up", "updates",
                       [line("No machine reports its OS updates yet.", "/updates")])
    lines = []
    for node in reporting:
        name = node.get("hostname") or node["node_id"]
        if node.get("available_version") and node.get("available_version") != node.get("current_version"):
            lines.append(line(f"{name}: version {node['available_version']} is ready to install.", "/updates",
                              node.get("last_check")))
        elif node.get("state") in ("failed", "rolled_back"):
            lines.append(line(f"{name}: the last update {node['state'].replace('_', ' ')}.", "/updates",
                              node.get("last_check")))
    if lines:
        return section("updates", "Updates", "attention", "updates", lines[:4])
    newest = max((n.get("last_check") or "" for n in reporting), default="") or None
    return section("updates", "Updates", "ok", "updates",
                   [line(plural(len(reporting), "machine") + " up to date.", "/updates", newest)])


def weather(view: dict | None, zone: ZoneInfo, now: datetime) -> dict | None:
    if view is None or not (view.get("sensor_configured") or view.get("forecast_configured")):
        return None  # weather is only in the brief once it is set up
    lines = []
    if obs := view.get("observation"):
        lines.append(line(f"Outside now: {round(obs['temp_c'])} °C.", "/apps/weather", obs["observed_at"]))
    forecast = view.get("forecast") or {}
    today = now.date().isoformat()
    for day in forecast.get("days") or []:
        if day.get("date") == today:
            lines.append(line(f"Today: {round(day['min_c'])} to {round(day['max_c'])} °C.", "/apps/weather",
                              forecast.get("fetched_at")))
            break
    if not lines:
        return section("weather", "Weather", "unavailable", "weather",
                       [line("Weather is set up but has no current reading.", "/apps/weather")])
    return section("weather", "Weather", "ok", "weather", lines)


async def assemble(context, zone: ZoneInfo) -> tuple[str, dict, list[dict]]:
    """Read each view once, as the person, and turn it into sections. Returns (period, attention, sections)."""
    now = context.gw.clock().astimezone(zone)
    period = period_of(now)
    evening = period == "evening"
    attention = await context.attention()
    if evening:
        start = min(now, datetime.combine(now.date(), time(8), zone))
        recent = activity("today", "Today on the box", await context.window(start, now))
    else:
        recent = activity("overnight", "Overnight", await context.window(*overnight_bounds(now, zone)))
    code, rows = await context.fetch("calendar", "/v1/builtin-apps/calendar/records", limit=CALENDAR_PAGE)
    if code in HIDDEN:
        day = None  # Calendar is not open to this person
    elif rows is None:
        day = section("day", "Your day", "unavailable", "calendar", [line("Calendar could not be read.", "/apps/calendar")])
    else:
        day = next_event(rows, zone, now, evening)
    found = []
    for source, path, build in (("backups", "/v1/backups/status", backups),
                                ("updates", "/v1/os/updates", updates)):
        code, body = await context.fetch(source, path)
        found.append(None if code in HIDDEN else build(body if body is not None else {}))
    code, view = await context.fetch("weather", "/v1/weather")
    sections = [waiting(attention), recent, day, *found, None if code in HIDDEN else weather(view, zone, now)]
    return period, attention, [s for s in sections if s is not None]


def facts(sections: list[dict]) -> str:
    """The bounded, link-free text Legacy is allowed to word."""
    return json.dumps([{"title": s["title"], "state": s["state"], "facts": [ln["text"] for ln in s["lines"]]}
                       for s in sections], ensure_ascii=False)
