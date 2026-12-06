# SPDX-License-Identifier: Apache-2.0
"""Moments (ONEMIND-EXPERIENCE §2.8, task X3a): declared kinds, real refs, expiry, the rail of five,
mode filters, people's own mutes and the attention budget of three pushes a day."""
import json
from datetime import timedelta

import pytest

from conftest import ADULT, AGENT, GUEST, OWNER, action_body
from onemind_core.builtin_apps import MomentKind
from onemind_core.moments import MomentOffer

RAIL = "/v1/me/moments"
SETTINGS = "/v1/me/moments/settings"
CALENDAR = "/v1/builtin-apps/calendar/records"


@pytest.fixture(autouse=True)
def hand_made_moments(client):
    """These tests offer their own moments by hand; the Agents app's automatic proposal card has its own test."""
    client.app.state.actions.proposal_listeners.clear()


def rail(client, credential=OWNER, **params):
    response = client.get(RAIL, headers=credential, params=params)
    assert response.status_code == 200, response.text
    return response.json()


def offer(client, clock, app_id, kind, klass, ref, title="A moment", hours=2, **extra):
    body = {"kind": kind, "class": klass, "ref": ref, "title": title,
            "expires_at": (clock.now + timedelta(hours=hours)).isoformat(), **extra}
    return client.app.state.moments.offer(app_id, MomentOffer.model_validate(body))


def proposal(client, clock, key):
    response = client.post("/v1/actions", headers=AGENT, json=action_body(clock, key=key))
    assert response.status_code == 201, response.text
    return {"kind": "action", "id": response.json()["id"]}


def calendar_record(client, key="event"):
    starts = "2026-11-12T09:00:00+00:00"
    fields = {"schema_version": "onemind.calendar-event/v1", "starts_at": starts, "ends_at": "2026-11-12T10:00:00+00:00"}
    response = client.post(CALENDAR, headers={**OWNER, "Idempotency-Key": key},
                           json={"kind": "event", "title": "Standup", "body": json.dumps(fields)})
    assert response.status_code == 201, response.text
    return response.json()["id"]


def moment_pushes(client):
    rows = client.get("/v1/notifications", headers=OWNER).json()
    return [row for row in rows if row["title"].startswith("Proposal")]


def test_apps_declare_moment_kinds_in_the_registry_manifest(client):
    apps = {app["id"]: app for app in client.get("/v1/builtin-apps", headers=OWNER).json()}
    assert apps["calendar"]["moments"] == [{"kind": "next_event", "class": "timely", "title": "Next event"}]
    assert apps["agents"]["moments"] == [{"kind": "proposal", "class": "attention", "title": "Proposal waiting"}]
    assert apps["notes"]["moments"] == []


def test_offers_are_refused_unless_declared_real_and_expiring(client, clock):
    ref = proposal(client, clock, "p1")
    with pytest.raises(ValueError, match="declares no moment kind"):
        offer(client, clock, "agents", "gossip", "attention", ref)
    with pytest.raises(ValueError, match="declared as attention"):
        offer(client, clock, "agents", "proposal", "info", ref)
    with pytest.raises(ValueError, match="within seven days"):
        offer(client, clock, "agents", "proposal", "attention", ref, hours=-1)
    with pytest.raises(ValueError, match="within seven days"):
        offer(client, clock, "agents", "proposal", "attention", ref, hours=24 * 8)
    with pytest.raises(ValueError, match="exists"):
        offer(client, clock, "agents", "proposal", "attention", {"kind": "action", "id": "act_missing"})
    with pytest.raises(ValueError, match="exists"):
        offer(client, clock, "calendar", "next_event", "timely",
              {"kind": "record", "id": "00000000-0000-4000-8000-000000000000"})
    assert rail(client)["moments"] == []


def test_a_moment_opens_its_record_and_goes_when_the_record_or_its_time_goes(client, clock):
    record_id = calendar_record(client)
    made = offer(client, clock, "calendar", "next_event", "timely", {"kind": "record", "id": record_id},
                 title="Standup at 09:00", action={"label": "Directions", "href": "/map"})
    shown = rail(client)
    assert shown["mode"] == "calm" and [m["id"] for m in shown["moments"]] == [made.id]
    card = shown["moments"][0]
    assert card["class"] == "timely" and card["why"] == "Shown because Calendar: Next event"
    assert card["actions"] == [{"label": "Open", "href": f"/apps/calendar/records/{record_id}"},
                               {"label": "Directions", "href": "/map"}]
    assert rail(client, GUEST)["moments"] == []  # the audience defaults to owners
    clock.advance(3 * 3600)
    assert rail(client)["moments"] == []  # expired
    offer(client, clock, "calendar", "next_event", "timely", {"kind": "record", "id": record_id})
    assert len(rail(client)["moments"]) == 1
    deleted = client.delete(f"{CALENDAR}/{record_id}?version=1", headers={**OWNER, "Idempotency-Key": "gone"})
    assert deleted.status_code in (200, 204), deleted.text
    assert rail(client)["moments"] == []  # an orphan is never shown


def test_the_rail_shows_five_attention_first_and_the_mode_filters_it(client, clock):
    client.app.state.builtin_apps.registry["calendar"].moments.append(MomentKind(kind="tip", class_="info", title="Tip"))
    for n in range(3):
        offer(client, clock, "agents", "proposal", "attention", proposal(client, clock, f"a{n}"), title=f"Proposal {n}")
    for n in range(3):
        record = {"kind": "record", "id": calendar_record(client, f"e{n}")}
        offer(client, clock, "calendar", "next_event", "timely", record, title=f"Event {n}")
        offer(client, clock, "calendar", "tip", "info", record, title=f"Tip {n}")
    calm = rail(client)
    assert [m["class"] for m in calm["moments"]] == ["attention"] * 3 + ["timely"] * 2
    assert (calm["held"], calm["more"]) == (0, 4)
    assert client.put("/v1/instance/mode", headers=OWNER, json={"mode": "focus"}).status_code == 200
    focus = rail(client)
    assert focus["mode"] == "focus" and {m["class"] for m in focus["moments"]} == {"attention"} and focus["held"] == 6
    assert len(rail(client, mode="calm")["moments"]) == 5  # a device may preview another mode
    assert client.put("/v1/instance/mode", headers=OWNER, json={"mode": "night"}).status_code == 200
    assert rail(client)["moments"] == [] and rail(client)["held"] == 9


def test_attention_moments_push_at_most_three_a_day_and_never_at_night(client, clock):
    for n in range(4):
        offer(client, clock, "agents", "proposal", "attention", proposal(client, clock, f"b{n}"), title=f"Proposal {n}")
    assert len(moment_pushes(client)) == 3
    budget = client.get(SETTINGS, headers=OWNER).json()
    assert budget["pushes_used"] == 3 and budget["push_limit"] == 3
    assert budget["push_window_resets_at"].startswith("2026-11-12T22:00:00")
    assert len(rail(client)["moments"]) == 4  # over budget: the card still waits in the rail

    clock.advance(25 * 3600)
    ref = proposal(client, clock, "c0")
    offer(client, clock, "agents", "proposal", "attention", ref, title="Proposal again")
    offer(client, clock, "agents", "proposal", "attention", ref, title="Proposal again")  # a refresh, not new
    assert len(moment_pushes(client)) == 4
    assert client.put(SETTINGS, headers=OWNER, json={"push_limit": 0, "muted": []}).status_code == 200
    offer(client, clock, "agents", "proposal", "attention", proposal(client, clock, "c1"), title="Proposal quiet")
    assert len(moment_pushes(client)) == 4
    assert client.put(SETTINGS, headers=OWNER, json={"push_limit": 3, "muted": []}).status_code == 200
    assert client.put("/v1/instance/mode", headers=OWNER, json={"mode": "night"}).status_code == 200
    offer(client, clock, "agents", "proposal", "attention", proposal(client, clock, "c2"), title="Proposal at night")
    assert len(moment_pushes(client)) == 4
    assert client.put(SETTINGS, headers=OWNER, json={"push_limit": 4, "muted": []}).status_code == 422


def test_people_hide_a_card_mute_a_kind_or_an_app_for_themselves_only(client, clock):
    audience = {"roles": ["owner", "adult"]}
    first = offer(client, clock, "agents", "proposal", "attention", proposal(client, clock, "d0"), audience=audience)
    offer(client, clock, "agents", "proposal", "attention", proposal(client, clock, "d1"), audience=audience)
    hide = client.post(f"{RAIL}/{first.id}/dismiss", headers=OWNER, json={"scope": "this"})
    assert hide.status_code == 200, hide.text
    assert len(rail(client)["moments"]) == 1 and len(rail(client, ADULT)["moments"]) == 2
    other = rail(client)["moments"][0]["id"]
    muted = client.post(f"{RAIL}/{other}/dismiss", headers=OWNER, json={"scope": "kind"}).json()
    assert muted["muted"] == ["agents:proposal"] and rail(client)["moments"] == []
    assert client.post(f"{RAIL}/{other}/dismiss", headers=OWNER, json={"scope": "app"}).status_code == 404
    app_muted = client.post(f"{RAIL}/{other}/dismiss", headers=ADULT, json={"scope": "app"}).json()
    assert app_muted["muted"] == ["agents"] and rail(client, ADULT)["moments"] == []
    assert client.get(RAIL, headers=AGENT).status_code == 403


def test_a_box_where_nothing_offers_moments_says_the_rail_is_not_available(client):
    # With no producer registered the rail says so instead of reading as finished.
    client.app.state.moments.producers.clear()
    empty = rail(client)
    assert empty["available"] is False and "no app on this box offers moments yet" in empty["reason"]
    client.app.state.moments.register_producer("calendar")
    ready = rail(client)
    assert ready["available"] is True and ready["reason"] is None


def test_an_agents_waiting_request_becomes_a_card_that_goes_when_it_is_decided(client, clock):
    # The Agents app really offers the proposal moment: the rail is available from the start.
    client.app.state.actions.proposal_listeners.append(client.app.state.moments.offer_proposal)
    assert rail(client)["available"] is True
    response = client.post("/v1/actions", headers=AGENT, json=action_body(clock, key="m1"))
    assert response.status_code == 201, response.text
    action_id = response.json()["id"]
    cards = rail(client)["moments"]
    assert [(c["app"], c["kind"], c["ref"]["id"]) for c in cards] == [("agents", "proposal", action_id)]
    assert cards[0]["actions"][-1]["href"] == f"/approvals/{action_id}"
    assert rail(client, GUEST)["moments"] == []
    assert moment_pushes(client) == []  # the approval's own notification is the only push
    denied = client.post(f"/v1/actions/{action_id}/deny", headers=OWNER)
    assert denied.status_code == 200, denied.text
    assert rail(client)["moments"] == []
