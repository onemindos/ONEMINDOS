# SPDX-License-Identifier: Apache-2.0
"""Copy typed external records into private built-in apps."""

import json
from datetime import datetime, timezone
from uuid import UUID

from ..auth import Principal
from ..builtin_apps import BuiltinAppEntry
from ..builtin_apps.records import DELETED_FOR_GOOD, CreateRecordRequest, RecordInput, Records
from ..errors import ApiError


class RecordImporter:
    def __init__(self, records: Records, apps: dict[str, BuiltinAppEntry], person: Principal, provider: str,
                 *, require_owner: bool = True):
        # Connectors are the owner's; Move to OneMind (movein/) imports into each person's own records.
        if require_owner and not person.is_owner:
            raise ApiError(403, "permission_denied", "Only the owner can import connector data")
        self.records = records
        self.apps = apps
        self.person = person
        self.provider = provider

    def note(self, source_id: str, title: str, markdown: str) -> UUID:
        return self._import("notes", source_id, RecordInput(kind="note", title=title, body=markdown))

    def contact(self, source_id: str, name: str, *, phone: str = "", email: str = "",
                address: str = "", notes: str = "") -> UUID:
        return self._import("contacts", source_id, self.contact_input(name, phone=phone, email=email,
                                                                      address=address, notes=notes))

    @staticmethod
    def contact_input(name: str, *, phone: str = "", email: str = "", address: str = "", notes: str = "") -> RecordInput:
        body = "onemind.contact/v1\n" + json.dumps(
            {"phone": phone, "email": email, "address": address, "notes": notes}, ensure_ascii=False
        )
        return RecordInput(kind="contact", title=name, body=body)

    def event(self, source_id: str, title: str, starts_at: datetime, ends_at: datetime, *, notes: str = "") -> UUID:
        return self._import("calendar", source_id, self.event_input(title, starts_at, ends_at, notes=notes))

    @staticmethod
    def event_input(title: str, starts_at: datetime, ends_at: datetime, *, notes: str = "") -> RecordInput:
        if (starts_at.utcoffset() is None or ends_at.utcoffset() is None
                or ends_at.astimezone(timezone.utc) <= starts_at.astimezone(timezone.utc)):
            raise ApiError(422, "conflict", "Imported event requires ordered start and end times with time zones")
        body = json.dumps({"schema_version": "onemind.calendar-event/v1", "starts_at": starts_at.isoformat(),
                           "ends_at": ends_at.isoformat(), "notes": notes}, ensure_ascii=False)
        return RecordInput(kind="event", title=title, body=body)

    def put(self, app_id: str, source_id: str, entry: RecordInput) -> UUID:
        return self._import(app_id, source_id, entry)

    def _import(self, app_id: str, source_id: str, entry: RecordInput) -> UUID:
        app = self.apps.get(app_id)
        if app is None or app.state != "records" or self.person.role not in app.roles:
            raise ApiError(503, "unavailable", "The destination app cannot accept records")
        if not source_id or len(source_id) > 1024:
            raise ApiError(422, "conflict", "Imported record requires a valid source ID")
        key = json.dumps(["connector", self.provider, source_id])
        record_id = self.records.id_for_create(app, self.person, key)
        try:
            self.records.change(app, self.person, CreateRecordRequest(change="create", record=entry), key)
        except ApiError as exc:
            if exc.status != 409 or exc.error != "conflict":
                raise
            if exc.reason == DELETED_FOR_GOOD:
                return record_id  # the person threw it away for good; the next import must not bring it back
            # A changed source copy must leave the person's existing native record and history intact.
            self.records.history(app, record_id, self.person)
        return record_id
