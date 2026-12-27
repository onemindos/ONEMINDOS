# SPDX-License-Identifier: Apache-2.0
"""Deliver each due Calendar reminder once through the existing inbox."""

import asyncio
import contextlib
import hashlib
import logging
from datetime import UTC, timedelta

from fastapi.concurrency import run_in_threadpool
from pydantic import ValidationError

from ...notify.catalogue import PERSON, Spec
from .record import parse_event

log = logging.getLogger("onemind.calendar")
SPEC = Spec("calendar.reminder", "inbox", "automation", "info",
            "Calendar: {title}", "Starts {starts_at}.", audience=PERSON,
            link="/apps/calendar/records/{record_id}")


def sweep(builtins, notify, now) -> None:
    app = builtins.registry.get("calendar")
    if app is None or app.state != "records" or app.id in builtins.gw.disabled_apps():
        return
    records = builtins.records
    for id in records.stamps(app):
        rows = records.versions(app, id)
        if not rows or (row := rows[-1]).deleted:
            continue
        try:
            event = parse_event(row.body)
        except ValidationError:
            continue  # A pre-Calendar record may have used unvalidated JSON.
        if event is None or event.reminder_minutes is None:
            continue
        start = event.starts_at.astimezone(UTC)
        due = start - timedelta(minutes=event.reminder_minutes)
        if not due <= now < event.ends_at:
            continue
        delivery_id = hashlib.sha256(f"calendar:{row.id}:{start.isoformat()}:{due.isoformat()}".encode()).hexdigest()[:40]
        notify.ingest(SPEC, {"person_id": row.author, "record_id": str(row.id), "title": row.title,
                             "starts_at": event.starts_at.isoformat()}, delivery_id=delivery_id)


def attach(app, gw) -> None:
    task = None

    async def loop():
        while True:
            try:
                await run_in_threadpool(sweep, app.state.builtin_apps, app.state.notify, gw.clock())
            except Exception:
                log.exception("calendar reminder sweep failed")
            await asyncio.sleep(30)

    @gw.on_startup
    async def start():
        nonlocal task
        task = asyncio.create_task(loop(), name="calendar-reminders")

    @gw.on_shutdown
    async def stop():
        if task is not None:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
