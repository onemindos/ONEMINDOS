# SPDX-License-Identifier: Apache-2.0
import json
from datetime import timedelta

from conftest import ADULT, AGENT, GUEST, OWNER, action_body

PATH = "/v1/glance"
CALENDAR = "/v1/builtin-apps/calendar/records"


def add_event(client, clock, title, start_in_hours, key):
    start = clock.now + timedelta(hours=start_in_hours)
    body = {"schema_version": "onemind.calendar-event/v1", "starts_at": start.isoformat(),
            "ends_at": (start + timedelta(hours=1)).isoformat()}
    r = client.post(CALENDAR, headers={**OWNER, "Idempotency-Key": key},
                    json={"kind": "event", "title": title, "body": json.dumps(body)})
    assert r.status_code == 201, r.text


def test_an_idle_box_says_nothing_needs_you(client):
    g = client.get(PATH, headers=OWNER)
    assert g.status_code == 200, g.text
    body = g.json()
    assert body["schema"] == "onemind.glance/v1"
    assert body["needs_you"]["count"] == 0 and body["needs_you"]["items"] == []
    assert body["stop"] == {"active": False, "holds": 0}
    assert body["mode"]["mode"] == "calm"
    assert body["brief"].startswith("Nothing needs you")


def test_a_waiting_approval_is_counted_for_the_owner_only(client, clock):
    made = client.post("/v1/actions", headers=OWNER, json=action_body(clock))
    assert made.status_code == 201, made.text
    owner = client.get(PATH, headers=OWNER).json()
    assert owner["needs_you"]["count"] == 1
    assert owner["needs_you"]["items"][0]["id"] == made.json()["id"]
    assert owner["needs_you"]["items"][0]["kind"] == "approval"
    assert "1 needs you" in owner["brief"]
    adult = client.get(PATH, headers=ADULT).json()
    assert adult["needs_you"]["count"] == 0
    assert adult["stop"] is None


def test_stop_state_follows_a_real_stop(client):
    applied = client.post("/v1/stop", headers={**OWNER, "Idempotency-Key": "glance-stop"},
                          json={"scope": {"kind": "everything"}, "level": "pause", "duration": "until_resumed"})
    assert applied.status_code in (200, 201), applied.text
    g = client.get(PATH, headers=OWNER).json()
    assert g["stop"]["active"] is True and g["stop"]["holds"] == 1
    assert g["brief"].startswith("Stop is on")


def test_next_event_is_the_soonest_upcoming_one(client, clock):
    assert client.get(PATH, headers=OWNER).json()["next_event"] is None
    add_event(client, clock, "Later", 5, "later")
    add_event(client, clock, "Soon", 2, "soon")
    add_event(client, clock, "Past", -6, "past")
    g = client.get(PATH, headers=OWNER).json()
    assert g["calendar"] == "ready"
    assert g["next_event"]["title"] == "Soon"
    assert "next: Soon" in g["brief"]


def test_agents_are_refused_and_a_guest_gets_only_what_it_may_read(client):
    assert client.get(PATH, headers=AGENT).status_code == 403
    guest = client.get(PATH, headers=GUEST)
    assert guest.status_code == 200, guest.text
    assert guest.json()["stop"] is None and guest.json()["needs_you"]["count"] == 0
    assert client.get(PATH).status_code == 401
