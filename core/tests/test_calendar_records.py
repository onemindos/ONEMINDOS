# SPDX-License-Identifier: Apache-2.0
import json
from datetime import timedelta

from conftest import OWNER
from onemind_core.builtin_apps.calendar.reminders import sweep

PATH = "/v1/builtin-apps/calendar/records"


def test_calendar_events_persist_remind_once_and_search(client, clock):
    service = client.app.state.builtin_apps
    notify = client.app.state.notify
    start = clock.now + timedelta(hours=1)
    fields = {
        "schema_version": "onemind.calendar-event/v1",
        "starts_at": start.isoformat(),
        "ends_at": (start + timedelta(hours=1)).isoformat(),
        "notes": "Bring the workshop schedule",
        "reminder_minutes": 30,
    }
    payload = {"kind": "event", "title": "Calendar appointment", "body": json.dumps(fields)}
    response = client.post(PATH, headers={**OWNER, "Idempotency-Key": "calendar-event"}, json=payload)
    assert response.status_code == 201, response.text
    record_id = response.json()["id"]
    assert client.get(f"{PATH}?q=workshop", headers=OWNER).json()[0]["id"] == record_id
    assert client.get(f"{PATH}?q=schema_version", headers=OWNER).json() == []
    assert client.get("/v1/search?q=workshop", headers=OWNER).json()[0]["id"] == record_id

    def reminder_rows():
        response = client.get("/v1/notifications", headers=OWNER)
        assert response.status_code == 200, response.text
        return [row for row in response.json() if row["title"] == "Calendar: Calendar appointment"]

    sweep(service, notify, clock.now)
    assert reminder_rows() == []
    clock.advance(1800)
    sweep(service, notify, clock.now)
    sweep(service, notify, clock.now)
    rows = reminder_rows()
    assert len(rows) == 1
    assert rows[0]["link"] == f"/apps/calendar/records/{record_id}"
    assert payload["body"] not in service.gw.settings.audit_path.read_text()

    wrong = {**fields, "ends_at": fields["starts_at"]}
    bad = client.put(f"{PATH}/{record_id}", headers=OWNER,
                     json={**payload, "version": 1, "body": json.dumps(wrong)})
    assert bad.status_code == 422
    bad_proposal = client.post("/v1/builtin-apps/calendar/record-requests",
                               headers={**OWNER, "Idempotency-Key": "calendar-invalid"},
                               json={"change": "create", "record": {**payload, "body": json.dumps(wrong)}})
    assert bad_proposal.status_code == 422
    original = client.get(f"{PATH}/{record_id}", headers=OWNER)
    assert original.json()["version"] == 1


def test_existing_calendar_body_remains_readable(client):
    body = {"kind": "event", "title": "Older appointment", "body": "Call when ready"}
    response = client.post(PATH, headers={**OWNER, "Idempotency-Key": "prior-calendar"}, json=body)
    assert response.status_code == 201
    assert client.get(PATH, headers=OWNER).json()[0]["body"] == body["body"]
