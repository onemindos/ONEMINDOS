# SPDX-License-Identifier: Apache-2.0
import json

from conftest import ADULT, OWNER
from onemind_core.builtin_apps.wellness.record import PREFIX, WellnessDay

RECORDS = "/v1/builtin-apps/wellness/records"
REQUESTS = "/v1/builtin-apps/wellness/record-requests"


def test_daily_wellness_is_private_searchable_and_uses_daily_numbers(client):
    events = []

    def collect(subject, data):
        if subject.startswith("onemind.event.wellness."):
            events.append((subject, json.loads(data)["data"]))

    client.app.state.gateway.events.publish = collect
    data = WellnessDay.model_validate_json('{"date":"2026-12-01","sleep_minutes":450,"steps":0,"heart_rate_bpm":65,"notes":"Morning journal"}')
    row = {"kind": "daily", "title": "Daily measurements", "body": PREFIX + data.model_dump_json()}
    headers = {**OWNER, "Idempotency-Key": "wellness-import:2026-12-01"}
    saved = client.post(RECORDS, headers=headers, json=row)
    assert saved.status_code == 201, saved.text
    assert client.post(RECORDS, headers=headers, json=row).status_code == 200
    detail = f"{RECORDS}/{saved.json()['id']}"
    assert events == [("onemind.event.wellness.created", {"record_id": saved.json()["id"], "version": 1})]
    assert client.get(detail, headers=OWNER).json()["body"] == row["body"]
    assert client.get(detail, headers=ADULT).status_code == 404
    assert client.get(RECORDS, headers=ADULT).json() == []
    assert client.get(RECORDS, params={"q": "2026-12-01"}, headers=OWNER).json() == [saved.json()]
    assert client.get(RECORDS, params={"q": "onemind.wellness"}, headers=OWNER).json() == []
    q = {"q": "morning journal", "types": "daily"}
    assert client.get("/v1/search", params=q, headers=ADULT).json() == []
    assert client.get("/v1/search", params=q, headers=OWNER).json()[0]["id"] == saved.json()["id"]


def test_daily_wellness_retains_old_text_and_rejects_invalid_dates_and_numbers(client):
    row = {"kind": "daily", "title": "Earlier entry", "body": "Old wellness notes"}
    headers = {**OWNER, "Idempotency-Key": "legacy-wellness"}
    saved = client.post(RECORDS, headers=headers, json=row)
    assert saved.status_code == 201, saved.text
    assert saved.json()["body"] == row["body"]
    for body in ('{"date":"2026-02-29"}', '{"date":"2026-12-01","steps":-1}', '{"date":"2026-12-01","heart_rate_bpm":true}'):
        invalid = {**row, "body": PREFIX + body}
        response = client.post(REQUESTS, headers=headers, json={"change": "create", "record": invalid})
        assert response.status_code == 422 and response.json()["reason"] == "invalid_wellness_day"
        response = client.put(f"{RECORDS}/{saved.json()['id']}", headers=headers, json={**invalid, "version": 1})
        assert response.status_code == 422 and response.json()["reason"] == "invalid_wellness_day"
    assert client.get(RECORDS, headers=OWNER).json() == [saved.json()]
