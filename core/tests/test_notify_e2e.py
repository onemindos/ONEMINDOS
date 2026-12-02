# SPDX-License-Identifier: Apache-2.0
"""One event reaches the dashboard inbox, the phone through the box's ntfy, and the desktop banner
(docs/architecture/NOTIFICATIONS.md; notifications end to end). Every outside system is a fake."""

from __future__ import annotations

import json
import re
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from conftest import OWNER
from fakes import FakeHttp
from onemind_core.app import create_app
from onemind_core.notify import NotifySettings

DESKTOP_INBOX_RS = Path(__file__).resolve().parents[2] / "desktop" / "src-tauri" / "src" / "inbox.rs"
SAFE_ID = re.compile(r"^[A-Za-z0-9_-]{1,128}$")   # desktop/src-tauri/src/api.rs safe_id


@pytest.fixture
def nclient(settings, clock, executor, tmp_path):
    s = replace(settings, sections={"notify": NotifySettings(worker=False, dir=tmp_path / "keys")})
    with TestClient(create_app(s, clock=clock, executor=executor)) as c:
        yield c


@pytest.fixture
def ntfy():
    srv = FakeHttp()   # the box's ntfy server: records every publish
    yield srv
    srv.close()


@pytest.fixture
def phone():
    srv = FakeHttp()   # a UnifiedPush endpoint the phone registered
    yield srv
    srv.close()


def desktop_banner(box: str, item: dict) -> dict:
    """What desktop/src-tauri/src/inbox.rs `parse` + `item_banner` make of one inbox row (same rules)."""
    assert SAFE_ID.match(item["id"])
    title = (item.get("title") or "")[:200] or "New notification"
    body = (item.get("body") or "")[:1000]
    return {"title": f"{box}: {title}", "body": (body[:180] if body else "Open OneMind for details.")}


def test_desktop_reads_the_same_inbox_path_the_gateway_serves():
    """The desktop's list path is the gateway's route with the filters it supports: if one moves, this fails."""
    src = DESKTOP_INBOX_RS.read_text()
    assert re.search(r'LIST_PATH: &str = "/v1/notifications\?limit=30";', src)
    assert 'matches!(s.as_str(), "info" | "warning" | "critical")' in src


def test_one_event_reaches_inbox_ntfy_phone_and_desktop(nclient, ntfy, phone):
    c, svc = nclient, nclient.app.state.notify
    ch = c.post("/v1/notifications/channels", headers=OWNER,
                json={"kind": "ntfy", "label": "box ntfy", "config": {"url": ntfy.url + "/up-owner"},
                      "secret": "tk_fake_" + "a" * 20})
    assert ch.status_code == 201, ch.text
    dev = c.post("/v1/push/registrations", headers=OWNER,
                 json={"platform": "unifiedpush", "endpoint": phone.url + "/up/phone", "label": "Pixel"})
    assert dev.status_code == 201, dev.text

    c.app.state.events.publish_event("node", "offline", {"node_id": "n1", "hostname": "kitchen-hub", "age_s": 300},
                                     severity="warning")
    assert svc.pump() == 2   # the ntfy channel and the phone, one delivery each

    # 1. dashboard inbox: the row, unread, with a link the dashboard opens
    r = c.get("/v1/notifications", headers=OWNER, params={"limit": 30})
    assert r.status_code == 200
    [item] = r.json()
    assert item["title"] == "kitchen-hub is offline" and item["severity"] == "warning" and item["read_at"] is None
    assert item["link"].startswith("/nodes/")
    assert c.get("/v1/notifications/summary", headers=OWNER).json()["unread"] == 1

    # 2. phone through the box's ntfy: title-level text, the person's own token, the topic from the channel
    [pub] = ntfy.requests
    assert pub["path"] == "/up-owner" and pub["headers"]["Title"] == "[warning] kitchen-hub is offline"
    assert pub["headers"]["Authorization"] == "Bearer tk_fake_" + "a" * 20
    assert b"300" not in pub["body"]

    #    ... and the registered UnifiedPush device gets the content-free ping with ids only (D-005)
    [ping] = phone.requests
    assert ping["path"] == "/up/phone"
    sent = json.loads(ping["body"])
    assert sent["notification_id"] == item["id"] and "kitchen-hub" not in ping["body"].decode()

    # 3. desktop banner: made from the very inbox row the dashboard shows
    assert desktop_banner("Home box", item) == {"title": "Home box: kitchen-hub is offline", "body": item["body"][:180]}


def test_notify_test_reaches_inbox_every_channel_and_every_phone(nclient, ntfy, phone):
    c = nclient
    c.post("/v1/notifications/channels", headers=OWNER,
           json={"kind": "ntfy", "label": "box ntfy", "config": {"url": ntfy.url + "/t"}})
    c.post("/v1/push/registrations", headers=OWNER,
           json={"platform": "unifiedpush", "endpoint": phone.url + "/up/p", "label": "Pixel"})
    r = c.post("/v1/notifications/test", headers=OWNER)
    assert r.status_code == 200, r.text
    out = r.json()
    assert [x["kind"] for x in out["results"]] == ["inbox", "unifiedpush", "unifiedpush"]
    assert all(x["delivered"] for x in out["results"]), out
    [pub] = ntfy.requests
    assert pub["headers"]["Title"] == "[info] Test from OneMind"
    [ping] = phone.requests
    assert ping["path"] == "/up/p"
    [item] = c.get("/v1/notifications", headers=OWNER).json()
    assert item["id"] == out["notification_id"] and item["title"] == "Test from OneMind"
    assert desktop_banner("Home box", item)["title"] == "Home box: Test from OneMind"


def test_notify_test_reports_each_failure_and_keeps_going(nclient, ntfy, phone):
    c = nclient
    c.post("/v1/notifications/channels", headers=OWNER, json={"kind": "ntfy", "label": "down", "config": {"url": ntfy.url + "/t"}})
    c.post("/v1/push/registrations", headers=OWNER,
           json={"platform": "unifiedpush", "endpoint": phone.url + "/up/p", "label": "Pixel"})
    ntfy.status = 401   # ntfy refusing: the app-proxy sign-in blocker looked like this to the box
    out = c.post("/v1/notifications/test", headers=OWNER).json()
    by_label = {x["label"]: x for x in out["results"]}
    assert by_label["Dashboard inbox and desktop banner"]["delivered"] is True
    assert by_label["down"]["delivered"] is False and by_label["down"]["error"]
    assert by_label["Pixel"]["delivered"] is True   # the failure of one channel did not stop the phone


def test_notify_test_with_nothing_set_up_still_lands_in_the_inbox(nclient):
    out = nclient.post("/v1/notifications/test", headers=OWNER).json()
    assert [x["kind"] for x in out["results"]] == ["inbox"]
    assert len(nclient.get("/v1/notifications", headers=OWNER).json()) == 1


def test_notify_test_is_per_person_and_rate_limited(nclient):
    from conftest import ADULT
    assert nclient.post("/v1/notifications/test", headers=ADULT).status_code == 200
    assert nclient.get("/v1/notifications", headers=OWNER).json() == []   # only the caller's own inbox
    codes = [nclient.post("/v1/notifications/test", headers=OWNER).status_code for _ in range(6)]
    assert codes[:5] == [200] * 5 and codes[5] == 429
    from conftest import AGENT
    assert nclient.post("/v1/notifications/test", headers=AGENT).status_code in (401, 403)
