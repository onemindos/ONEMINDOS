# SPDX-License-Identifier: Apache-2.0
"""One notification, every leg (docs/architecture/NOTIFICATIONS.md; issue: unified notifications).

`POST /v1/notifications/test` (the CLI's `onemind notify test`) must reach, with fakes on the far side:
1. the dashboard inbox (`GET /v1/notifications`, the same read the dashboard and the SDK use),
2. the phone as a push: an ids-only ping to the person's UnifiedPush endpoint (the box's ntfy) and a
   readable ntfy channel message carrying ntfy's own token,
3. the desktop app's banner source: the inbox read and the `notification.created` event
   (desktop/src-tauri/src/inbox.rs reads `/v1/notifications` and `/v1/events`).
A failing leg is reported and never hides the others.
"""

from __future__ import annotations

import json
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from conftest import ADULT, GUEST, OWNER
from fakes import FakeHttp, FakeSmtp
from onemind_core.app import create_app
from onemind_core.notify import NotifySettings
from test_notify import ADDR_FROM, ADDR_TO

NTFY_TOKEN = "tk_phone_" + "y" * 20
DESKTOP_INBOX = {"unread": "true", "limit": 20}  # desktop/src-tauri/src/api.rs INBOX_UNREAD_PATH


@pytest.fixture
def box(settings, clock, executor, tmp_path):
    s = replace(settings, sections={"notify": NotifySettings(worker=False, dir=tmp_path / "keys")})
    with TestClient(create_app(s, clock=clock, executor=executor)) as c:
        yield c


@pytest.fixture
def ntfy():  # the box's own ntfy, as the far end of both the channel and the UnifiedPush endpoint
    srv = FakeHttp()
    yield srv
    srv.close()


@pytest.fixture
def mail():
    srv = FakeSmtp()
    yield srv
    srv.close()


def post_test(box, headers=OWNER):
    r = box.post("/v1/notifications/test", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def register_phone(box, url):
    r = box.post("/v1/push/registrations", headers=OWNER,
                 json={"platform": "unifiedpush", "endpoint": url, "label": "S24"})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_one_test_reaches_inbox_phone_and_desktop_with_fakes(box, ntfy, mail):
    seen = []
    box.app.state.events.subscribe("notification.created", seen.append)
    channel = box.post("/v1/notifications/channels", headers=OWNER, json={
        "kind": "ntfy", "label": "ntfy", "config": {"url": ntfy.url + "/onemind"}, "secret": NTFY_TOKEN}).json()
    phone = register_phone(box, ntfy.url + "/upPHONE")
    mailbox = box.post("/v1/notifications/channels", headers=OWNER, json={
        "kind": "email", "label": "mail", "content_level": "full",
        "config": {"host": "127.0.0.1", "port": mail.port, "security": "none", "from": ADDR_FROM, "to": ADDR_TO}})
    assert mailbox.status_code == 201, mailbox.text

    out = post_test(box)
    nid = out["notification_id"]
    assert out["failed"] == 0 and out["delivered"] == 4
    assert [x["leg"] for x in out["legs"]] == ["inbox", "channel", "channel", "push"]
    assert all(x["delivered"] for x in out["legs"])
    assert {x["id"] for x in out["legs"]} >= {nid, channel["id"], phone}

    # 1. dashboard inbox: the item is there, unread, with the link the dashboard opens
    [item] = box.get("/v1/notifications", headers=OWNER).json()
    assert item["id"] == nid and item["title"] == "Test from OneMind" and item["read_at"] is None
    assert item["link"] == "/settings/notifications"

    # 2. phone: ntfy channel message with the token; UnifiedPush ping with ids only (D-005)
    by_path = {r["path"]: r for r in ntfy.requests}
    assert set(by_path) == {"/onemind", "/upPHONE"}
    assert by_path["/onemind"]["headers"]["Authorization"] == f"Bearer {NTFY_TOKEN}"
    assert by_path["/onemind"]["headers"]["Title"] == "[info] Test from OneMind"
    ping = by_path["/upPHONE"]
    assert json.loads(ping["body"]) == {"notification_id": nid, "box_id": box.app.state.notify.box_id}
    assert b"Test from OneMind" not in ping["body"] and "Authorization" not in ping["headers"]
    assert len(mail.messages) == 1 and "If you can read this" in mail.messages[0]["data"]

    # 3. desktop banner: its unread read finds the same item, and the live event names it
    unread = box.get("/v1/notifications", headers=OWNER, params=DESKTOP_INBOX).json()
    assert [n["id"] for n in unread] == [nid]
    assert {"id", "severity", "topic", "title", "body", "link", "created_at", "read_at"} <= set(unread[0])
    assert [e["data"]["payload"]["notification_id"] for e in seen] == [nid]
    assert box.post(f"/v1/notifications/{nid}/read", headers=OWNER).status_code == 200
    assert box.get("/v1/notifications", headers=OWNER, params=DESKTOP_INBOX).json() == []


def test_a_failing_leg_is_reported_and_the_others_still_arrive(box, ntfy):
    dead = FakeHttp()
    dead.status = 503
    box.post("/v1/notifications/channels", headers=OWNER, json={"kind": "webhook", "label": "hook", "config": {"url": dead.url}})
    register_phone(box, ntfy.url + "/upPHONE")
    out = post_test(box)
    dead.close()
    assert (out["delivered"], out["failed"]) == (2, 1)
    [bad] = [x for x in out["legs"] if not x["delivered"]]
    assert bad["kind"] == "webhook" and bad["error"] == "HTTP 503" and "latency_ms" in bad
    assert len(ntfy.requests) == 1 and len(box.get("/v1/notifications", headers=OWNER).json()) == 1


def test_no_channels_is_an_honest_inbox_only_result(box):
    out = post_test(box)
    assert out["failed"] == 0 and [x["leg"] for x in out["legs"]] == ["inbox"]


def test_it_sends_only_to_the_callers_own_places_and_ignores_routing(box, ntfy):
    register_phone(box, ntfy.url + "/upOWNER")
    box.put("/v1/notifications/preferences", headers=OWNER, json={"silence": {"until": "2099-01-01T00:00:00Z"}})
    out = post_test(box, ADULT)  # an adult with no channels: the owner's phone is not theirs
    assert [x["leg"] for x in out["legs"]] == ["inbox"] and ntfy.requests == []
    assert box.get("/v1/notifications", headers=OWNER).json() == []
    assert post_test(box)["delivered"] == 2  # the owner's own rules (silence) do not stop a test
    assert len(ntfy.requests) == 1


def test_test_is_rate_limited_and_needs_a_person(box):
    for _ in range(5):
        post_test(box)
    r = box.post("/v1/notifications/test", headers=OWNER)
    assert r.status_code == 429 and int(r.headers["Retry-After"]) >= 1
    assert box.post("/v1/notifications/test").status_code == 401
    assert post_test(box, GUEST)["failed"] == 0
