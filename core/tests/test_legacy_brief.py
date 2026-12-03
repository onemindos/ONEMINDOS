# SPDX-License-Identifier: Apache-2.0
"""The brief made by rules from real box views (ONEMIND-EXPERIENCE §2.4, task X2): no model needed."""
import json
from datetime import UTC, datetime, timedelta

import pytest

from conftest import ADULT, AGENT, GUEST, OWNER, action_body, make_client
from onemind_core.builtin_apps.weather import Forecast, ForecastDay
from onemind_core.legacy import brief
from onemind_core.legacy.model import LegacySettings, ModelError
from onemind_core.legacy.context import Context

BRIEF = "/v1/legacy/briefing"
CALENDAR = "/v1/builtin-apps/calendar/records"


def get(client, credential=OWNER, **params):
    response = client.get(BRIEF, headers=credential, params=params)
    assert response.status_code == 200, response.text
    return response.json()


def by_id(body):
    return {section["id"]: section for section in body["sections"]}


def event(client, title, starts, key):
    fields = {"schema_version": "onemind.calendar-event/v1", "starts_at": starts.isoformat(),
              "ends_at": (starts + timedelta(hours=1)).isoformat()}
    response = client.post(CALENDAR, headers={**OWNER, "Idempotency-Key": key},
                           json={"kind": "event", "title": title, "body": json.dumps(fields)})
    assert response.status_code == 201, response.text
    return response.json()["id"]


def test_plain_brief_works_without_a_model_and_shows_honest_empty_states(client):
    body = get(client, timezone="Asia/Tokyo")  # the test clock is 07:00 the next day in Tokyo
    assert body["period"] == "morning"
    assert body["text"] == "Good morning. 0 alerts · 0 approvals."
    assert (body["legacy"], body["worded_by"], body["summary"]) == ("not_set_up", "rules", None)
    sections = by_id(body)
    assert list(sections) == ["waiting", "overnight", "day", "backups", "updates"]  # weather is not set up
    assert sections["waiting"]["state"] == "ok" and sections["waiting"]["lines"][0]["text"] == "Nothing needs you."
    assert sections["day"]["lines"][0]["text"] == "Nothing else on your calendar today."
    assert sections["backups"]["state"] == "not_set_up"
    assert sections["backups"]["lines"][0]["href"] == "/backups"
    assert sections["updates"]["state"] == "not_set_up"
    assert body["generated_at"].startswith("2026-11-11T22:00:00")


def test_brief_counts_real_decisions_overnight_activity_and_the_next_event(client, clock):
    clock.advance(-1800)
    approved = client.post("/v1/actions", headers=AGENT, json=action_body(clock, key="overnight"))
    assert approved.status_code == 201, approved.text
    assert client.post(f"/v1/actions/{approved.json()['id']}/approve", headers=OWNER).status_code == 200
    clock.advance(1800)
    waiting = client.post("/v1/actions", headers=AGENT, json=action_body(clock, key="waiting", app_id="whoami"))
    assert waiting.status_code == 201, waiting.text
    record_id = event(client, "Dentist", datetime(2026, 11, 12, 1, 0, tzinfo=UTC), "dentist")
    event(client, "Yesterday", datetime(2026, 11, 10, 1, 0, tzinfo=UTC), "old")

    body = get(client, timezone="Asia/Tokyo")
    sections = by_id(body)
    assert body["text"] == "Good morning. 0 alerts · 1 approval."
    assert sections["waiting"]["state"] == "attention"
    assert sections["waiting"]["lines"] == [{"text": "1 decision waits for you.", "href": "/approvals", "as_of": None}]
    assert {"text": "1 request approved.", "href": "/feed", "as_of": None} in sections["overnight"]["lines"]
    assert sections["day"]["lines"][0]["text"] == "Next: Dentist, today at 10:00."
    assert sections["day"]["lines"][0]["href"] == f"/apps/calendar/records/{record_id}"


def test_evening_brief_reads_today_and_tomorrows_first_event(client):
    event(client, "Standup", datetime(2026, 11, 12, 9, 0, tzinfo=UTC), "standup")
    event(client, "Review", datetime(2026, 11, 12, 15, 0, tzinfo=UTC), "review")
    body = get(client)
    sections = by_id(body)
    assert body["period"] == "evening"
    assert "today" in sections and "overnight" not in sections
    assert sections["day"]["title"] == "Tomorrow"
    assert [line["text"] for line in sections["day"]["lines"]] == ["Next: Standup, tomorrow at 09:00.", "Then 1 more event."]


def test_weather_appears_only_once_set_up_and_never_invents_a_reading(client):
    weather = client.app.state.weather
    assert "weather" not in by_id(get(client))
    weather.settings = type(weather.settings)(asset_id="outdoor")
    assert by_id(get(client))["weather"]["state"] == "unavailable"
    weather._forecast = Forecast(fetched_at=datetime(2026, 11, 11, 21, 0, tzinfo=UTC),
                                 days=[ForecastDay(date=datetime(2026, 11, 11).date(), min_c=3.4, max_c=9.6)])
    lines = by_id(get(client))["weather"]["lines"]
    assert lines == [{"text": "Today: 3 to 10 °C.", "href": "/apps/weather", "as_of": "2026-11-11T21:00:00Z"}]


def test_views_the_person_may_not_open_are_left_out_and_failures_say_unavailable(client, monkeypatch):
    real = Context.fetch

    async def fetch(self, source, path, **params):
        if source == "backups":
            return 403, None
        if source == "updates":
            return 500, None
        return await real(self, source, path, **params)

    monkeypatch.setattr(Context, "fetch", fetch)
    sections = by_id(get(client, ADULT))
    assert "backups" not in sections
    assert sections["updates"] == {"id": "updates", "title": "Updates", "state": "unavailable", "source": "updates",
                                   "lines": [{"text": "Updates could not be read.", "href": "/updates", "as_of": None}]}
    assert client.get(BRIEF, headers=GUEST).status_code == 403
    assert client.get(BRIEF, headers=AGENT).status_code == 403


def test_update_rules_name_each_machine_and_never_count_unreported_ones():
    nodes = [{"node_id": "a", "hostname": "dell", "reported": True, "current_version": "1.0", "available_version": "1.1",
              "state": "idle", "last_check": "2026-11-11T20:00:00Z"},
             {"node_id": "b", "hostname": None, "reported": True, "current_version": "1.0", "available_version": None,
              "state": "rolled_back", "last_check": None},
             {"node_id": "c", "reported": False}]
    found = brief.updates({"nodes": nodes})
    assert found["state"] == "attention"
    assert [line["text"] for line in found["lines"]] == ["dell: version 1.1 is ready to install.",
                                                         "b: the last update rolled back."]
    calm = brief.updates({"nodes": [{**nodes[0], "available_version": "1.0"}]})
    assert calm["lines"][0]["text"] == "1 machine up to date."


class FakeModel:
    def __init__(self, frames=None, fail=False):
        self.calls, self.frames, self.fail = [], frames or [{"content": "Quiet night. One decision waits."}], fail

    async def stream(self, messages, tools):
        self.calls.append((messages, tools))
        if self.fail:
            raise ModelError
        for frame in self.frames:
            yield frame


@pytest.fixture
def legacy(settings, clock, executor):
    sections = {**settings.sections, "legacy": LegacySettings(model="fake-model")}
    with make_client(settings, clock, executor, sections=sections) as client:
        yield client


def test_legacy_words_the_same_facts_when_a_model_is_present(legacy):
    model = FakeModel()
    legacy.app.state.legacy.model = model
    plain = get(legacy)
    assert (plain["legacy"], plain["worded_by"], plain["summary"]) == ("ready", "rules", None)
    assert model.calls == []  # wording is asked for, never automatic
    worded = get(legacy, words="legacy")
    assert (worded["worded_by"], worded["summary"]) == ("legacy", "Quiet night. One decision waits.")
    assert worded["sections"] == plain["sections"]
    messages, tools = model.calls[0]
    assert tools == []  # the brief can never file a request
    data = messages[1]["content"]
    assert "Nothing needs you." in data and "/backups" not in data and "href" not in data


def test_a_failing_model_leaves_the_plain_brief(legacy):
    legacy.app.state.legacy.model = FakeModel(fail=True)
    body = get(legacy, words="legacy")
    assert (body["legacy"], body["worded_by"], body["summary"]) == ("unavailable", "rules", None)
    assert by_id(body)["waiting"]["state"] == "ok"
