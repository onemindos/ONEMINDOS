# SPDX-License-Identifier: Apache-2.0
import pytest

from conftest import ADULT, AGENT, OWNER
from onemind_core.continuity import MAX_PER_PERSON, TTL

PATH = "/v1/me/continuity"


def publish(client, headers, device="mac-1", kind="mac", link="onemind://spaces/barn", title="Barn Space", pointer_kind="space"):
    return client.put(PATH, headers=headers, json={"device": {"id": device, "label": device, "kind": kind},
                                                    "pointer": {"kind": pointer_kind, "link": link, "title": title}})


def test_another_device_sees_the_pointer_and_the_publisher_does_not(client):
    assert publish(client, ADULT, "mac-1").status_code == 200
    seen = client.get(PATH, params={"device": "phone-1"}, headers=ADULT)
    assert seen.status_code == 200
    assert seen.headers["cache-control"] == "no-store"
    [item] = seen.json()["items"]
    assert (item["device"]["id"], item["pointer"]["link"], item["pointer"]["title"]) == ("mac-1", "onemind://spaces/barn", "Barn Space")
    assert client.get(PATH, params={"device": "mac-1"}, headers=ADULT).json() == {"items": []}


def test_nothing_shows_when_nothing_was_published(client):
    assert client.get(PATH, params={"device": "phone-1"}, headers=ADULT).json() == {"items": []}


def test_no_other_person_not_even_the_owner_can_read_it(client):
    publish(client, ADULT, "mac-1")
    assert client.get(PATH, params={"device": "phone-1"}, headers=OWNER).json() == {"items": []}
    publish(client, OWNER, "hub-1", kind="hub", link="onemind://legacy")
    assert [i["device"]["id"] for i in client.get(PATH, params={"device": "x"}, headers=ADULT).json()["items"]] == ["mac-1"]
    assert [i["device"]["id"] for i in client.get(PATH, params={"device": "x"}, headers=OWNER).json()["items"]] == ["hub-1"]


def test_only_a_person_has_devices(client):
    assert client.get(PATH, params={"device": "a"}).status_code == 401
    assert client.get(PATH, params={"device": "a"}, headers=AGENT).status_code == 403
    assert publish(client, AGENT).status_code == 403


def test_a_pointer_lasts_twelve_hours_then_is_gone_and_is_purged(client, clock):
    publish(client, ADULT, "mac-1")
    clock.advance(TTL.total_seconds() - 1)
    assert len(client.get(PATH, params={"device": "p"}, headers=ADULT).json()["items"]) == 1
    clock.advance(2)
    assert client.get(PATH, params={"device": "p"}, headers=ADULT).json() == {"items": []}
    publish(client, ADULT, "other")
    with client.app.state.gateway.db.session() as session:
        from onemind_core.continuity import ContinuityRow
        assert [r.device_id for r in session.query(ContinuityRow).all()] == ["other"]


def test_one_pointer_per_device_the_newest(client, clock):
    publish(client, ADULT, "mac-1", title="First")
    clock.advance(5)
    publish(client, ADULT, "mac-1", link="onemind://records/42", title="Second", pointer_kind="record")
    [item] = client.get(PATH, params={"device": "p"}, headers=ADULT).json()["items"]
    assert (item["pointer"]["title"], item["pointer"]["kind"]) == ("Second", "record")


def test_newest_first_and_a_ninth_device_replaces_the_oldest(client, clock):
    for n in range(MAX_PER_PERSON + 1):
        publish(client, ADULT, f"d{n}")
        clock.advance(1)
    items = client.get(PATH, params={"device": "p"}, headers=ADULT).json()["items"]
    assert [i["device"]["id"] for i in items] == [f"d{n}" for n in range(MAX_PER_PERSON, 0, -1)]


def test_turning_sharing_off_deletes_the_pointer_now(client):
    publish(client, ADULT, "mac-1")
    assert client.delete(PATH, params={"device": "mac-1"}, headers=ADULT).status_code == 204
    assert client.get(PATH, params={"device": "p"}, headers=ADULT).json() == {"items": []}
    assert client.delete(PATH, params={"device": "mac-1"}, headers=ADULT).status_code == 204
    assert client.delete(PATH, params={"device": "mac-1"}, headers=OWNER).status_code == 204


@pytest.mark.parametrize("link", [
    "https://example.org/x", "javascript:alert(1)", "onemind://", "onemind://Spaces", "onemind://a/../b",
    "onemind://a b", "onemind://a?x=<script>", "file:///etc/passwd", "onemind://a/" + "x" * 300,
])
def test_only_onemind_links_are_kept(client, link):
    assert publish(client, ADULT, link=link).status_code == 422


@pytest.mark.parametrize("body", [
    {"device": {"id": "bad id", "label": "x"}, "pointer": {"kind": "space", "link": "onemind://a", "title": "t"}},
    {"device": {"id": "d", "label": ""}, "pointer": {"kind": "space", "link": "onemind://a", "title": "t"}},
    {"device": {"id": "d", "label": "x"}, "pointer": {"kind": "draft", "link": "onemind://a", "title": "t"}},
    {"device": {"id": "d", "label": "x"}, "pointer": {"kind": "space", "link": "onemind://a", "title": "t\nx"}},
    {"device": {"id": "d", "label": "x"}, "pointer": {"kind": "space", "link": "onemind://a", "title": "t", "contents": "my draft"}},
])
def test_nothing_but_a_pointer_is_accepted(client, body):
    assert client.put(PATH, headers=ADULT, json=body).status_code == 422
