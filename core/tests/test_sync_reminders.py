# SPDX-License-Identifier: Apache-2.0
"""OneMind Sync (D-033) on its first app, Reminders: /v1/sync/reminders/changes and /push (docs/design/SYNC.md)."""

from __future__ import annotations

import json
from dataclasses import replace

import pytest

from conftest import ADULT, AGENT, OWNER, make_client
from onemind_core import systemlist
from onemind_core.appstore.service import AppStoreSettings
from onemind_core.sync.log import SyncChangeRow
from test_appstore import run
from test_builtin_conformance import live, problems

FEED, PUSH = "/v1/sync/reminders/changes", "/v1/sync/reminders/push"
# D-037: item ids are UUIDs made on the device. R[n] are fixed ones so the tests read like r0, r1, ...
R = [f"00000000-0000-4000-8000-{n:012x}" for n in range(10)]


def op(key, item_id, base=None, title="Buy milk", kind="upsert", **data):
    return {"key": key, "item_id": item_id, "op": kind, "base_version": base,
            "data": None if kind == "delete" else {"title": title, **data}}


def push(c, *ops, who=OWNER):
    r = c.post(PUSH, json={"ops": list(ops)}, headers=who)
    assert r.status_code == 200, r.text
    return r.json()["results"]


def feed(c, cursor=None, who=OWNER, limit=200):
    r = c.get(FEED, params={k: v for k, v in {"cursor": cursor, "limit": limit}.items() if v}, headers=who)
    assert r.status_code == 200, r.text
    return r.json()


def latest(changes) -> dict:
    """What a device holds after applying the feed in order: id -> newest change."""
    out = {}
    for ch in changes:
        out[ch["item_id"]] = ch
    return out


def test_two_devices_edit_the_same_item_and_both_copies_survive(client):
    assert push(client, op("phone-0001", R[1], title="Buy milk", due_at="2026-11-12T09:00:00Z"))[0]["version"] == 1
    # The phone and the laptop both saw version 1, then edited offline.
    a = push(client, op("phone-0002", R[1], base=1, title="Buy oat milk"))[0]
    b = push(client, op("laptop-0001", R[1], base=1, title="Buy milk and eggs"))[0]
    assert a == {"key": "phone-0002", "status": "applied", "item_id": R[1], "version": 2, "conflict_of": None, "replayed": False}
    assert b["status"] == "conflict" and b["conflict_of"] == R[1] and b["item_id"] != R[1]
    items = latest(feed(client))
    assert items[R[1]]["data"]["title"] == "Buy oat milk" and items[R[1]]["version"] == 2
    copy = items[b["item_id"]]
    assert copy["data"]["title"] == "Buy milk and eggs" and copy["conflict_of"] == R[1]
    assert copy["data"]["updated_at"] == "2026-11-11T22:00:00Z" and copy["data"]["id"] == b["item_id"]
    # Two devices that create the same new id offline: the second becomes a copy too.
    push(client, op("phone-0003", R[2], title="Call Ana"))
    assert push(client, op("laptop-0002", R[2], title="Call Ana back"))[0]["status"] == "conflict"
    # A stale delete never removes the newer edit.
    gone = push(client, op("laptop-0003", R[1], base=1, kind="delete"))[0]
    assert gone["status"] == "conflict" and latest(feed(client))[R[1]]["deleted"] is False


def test_a_delete_is_a_tombstone_in_the_feed(client):
    push(client, op("phone-0001", R[1]))
    assert push(client, op("phone-0002", R[1], base=1, kind="delete"))[0] == {
        "key": "phone-0002", "status": "applied", "item_id": R[1], "version": 2, "conflict_of": None, "replayed": False}
    tomb = feed(client)[-1]
    assert tomb["deleted"] is True and tomb["data"] is None and tomb["version"] == 2
    # Deleting again (another device's outbox) changes nothing.
    assert push(client, op("laptop-0001", R[1], base=1, kind="delete"))[0]["status"] == "applied"
    assert len(feed(client)) == 2


def test_a_replayed_push_is_applied_once(client, settings):
    body = [op("phone-0001", R[1]), op("phone-0002", R[1], base=1, title="Buy oat milk")]
    first = push(client, *body)
    again = push(client, *body)  # the answer was lost on the way back; the outbox sends it again
    assert [r["replayed"] for r in again] == [True, True]
    assert [{**r, "replayed": False} for r in again] == first
    assert [(c["item_id"], c["version"]) for c in feed(client)] == [(R[1], 1), (R[1], 2)]
    # The same key for a different change is refused, and nothing in that push is applied.
    r = client.post(PUSH, json={"ops": [op("phone-0003", R[9]), op("phone-0001", R[1], title="Other")]}, headers=OWNER)
    assert r.status_code == 409 and r.json()["reason"] == "key_reused"
    r = client.post(PUSH, json={"ops": [op("phone-0004", R[8]), op("phone-0004", R[7])]}, headers=OWNER)
    assert r.status_code == 422 and r.json()["reason"] == "duplicate_key"
    assert {c["item_id"] for c in feed(client)} == {R[1]}


def test_another_person_never_sees_your_items(client, settings):
    push(client, op("phone-0001", R[1], title="Owner's secret"))
    assert feed(client, who=ADULT) == []
    # The same item id is simply the adult's own item: no conflict, so an id tells nothing about others.
    assert push(client, op("adult-0001", R[1], title="Mine"), who=ADULT)[0]["status"] == "applied"
    assert [c["data"]["title"] for c in feed(client, who=ADULT)] == ["Mine"]
    assert [c["data"]["title"] for c in feed(client)] == ["Owner's secret"]
    # An agent syncs nothing (AI never writes a person's items directly) and the refusal is audited.
    for r in (client.get(FEED, headers=AGENT), client.post(PUSH, json={"ops": [op("agent-0001", R[1])]}, headers=AGENT)):
        assert r.status_code == 403 and r.json()["error"] == "permission_denied"
    audit = [json.loads(x) for x in settings.audit_path.read_text().splitlines()]
    assert sum(1 for e in audit if e.get("event") == "authz.denied" and "sync" in json.dumps(e)) >= 2
    assert client.get(FEED).status_code == 401


def test_the_cursor_resumes_where_it_stopped(client):
    push(client, *[op(f"phone-000{i}", R[i]) for i in range(5)])
    r = client.get(FEED, params={"limit": 2}, headers=OWNER)
    page = r.json()
    assert [c["item_id"] for c in page] == [R[0], R[1]] and 'rel="next"' in r.headers["link"]
    rest = feed(client, cursor=page[-1]["cursor"])
    assert [c["item_id"] for c in rest] == [R[2], R[3], R[4]]
    caught_up = rest[-1]["cursor"]
    assert feed(client, cursor=caught_up) == []
    push(client, op("phone-0009", R[0], base=1, done=True))
    assert [(c["item_id"], c["data"]["done"]) for c in feed(client, cursor=caught_up)] == [(R[0], True)]
    assert int(rest[0]["cursor"]) < int(rest[-1]["cursor"])  # monotonic
    assert client.get(FEED, params={"cursor": "abc"}, headers=OWNER).status_code == 422


def test_bad_operations_are_refused(client):
    for bad in (op("short", R[1]), op("phone-0001", "a/b"), op("phone-0001", "-r1"), op("phone-0001", "r1"),
                op("phone-0001", "0000000A-0000-4000-8000-00000000000B"), op("phone-0001", R[1] + "-conflict-zz"), {**op("phone-0001", R[1]), "data": None},
                {**op("phone-0001", R[1]), "data": {"title": "x", "done": 1}},
                op("phone-0001", R[1], due_at="2026-11-12T09:00:00")):  # no time zone
        assert client.post(PUSH, json={"ops": [bad]}, headers=OWNER).status_code == 422, bad
    assert client.post(PUSH, json={"ops": []}, headers=OWNER).status_code == 422


@pytest.fixture
def with_reminders(settings, tmp_path):
    """The signed list plus reminders, as it will be once Reminders ships as a built-in."""
    doc = json.loads(systemlist.REPO_FILE.read_text())
    doc["apps"].append({"id": "reminders", "name": "Reminders", "class": "native", "update": "os", "disable": "allowed"})
    lst = tmp_path / "system-apps.json"
    lst.write_text(json.dumps(doc))
    lst.chmod(0o644)
    return replace(settings, sections={**settings.sections, "appstore": AppStoreSettings(system_apps_file=lst)})


def test_a_switched_off_reminders_app_answers_409_and_its_descriptor_conforms(with_reminders, clock):
    with make_client(with_reminders, clock) as c:
        found = c.app.state.builtins.descriptors
        tables, types = live(c)
        assert problems(found["reminders"], list(found.values()), tables, types) == []
        push(c, op("phone-0001", R[1]))
        assert run(c, clock, "app.disable", {"app_id": "reminders"}).json()["state"] == "succeeded"
        for r in (c.get(FEED, headers=OWNER), c.post(PUSH, json={"ops": [op("phone-0002", R[2])]}, headers=OWNER)):
            assert r.status_code == 409 and r.json()["reason"] == "app_disabled", r.text
        assert c.get(FEED, headers={"Authorization": "Bearer om_made_up"}).status_code == 401
        assert run(c, clock, "app.enable", {"app_id": "reminders"}).json()["state"] == "succeeded"
        assert [ch["item_id"] for ch in feed(c)] == [R[1]]
        db = c.app.state.gateway.db
        with db.session() as s:
            assert s.query(SyncChangeRow).count() == 1


# ---- production rules on top of the spike (D-033, D-037; SYNC.md section 8) -------------------------------
def test_every_item_names_the_hub_it_was_created_on(client, settings):
    """D-037: the hub stays with the item for life, edits and tombstones included; a conflict copy is made here."""
    hub = client.app.state.gateway.settings.node_id
    assert hub
    push(client, op("phone-0001", R[1]))
    push(client, op("phone-0002", R[1], base=1, title="Edited"))
    copy = push(client, op("laptop-0001", R[1], base=1, title="Clash"))[0]["item_id"]
    push(client, op("phone-0003", R[1], base=2, kind="delete"))
    changes = feed(client)
    assert {c["origin_hub"] for c in changes} == {hub}
    assert [c["deleted"] for c in changes if c["item_id"] == R[1]] == [False, False, True]
    assert copy == f"{R[1]}-conflict-{copy[-12:]}"


def test_a_copy_of_a_conflict_copy_keeps_one_id_shape(client):
    push(client, op("phone-0001", R[1]))
    push(client, op("phone-0002", R[1], base=1, title="Phone"))
    copy = push(client, op("laptop-0001", R[1], base=1, title="Laptop"))[0]["item_id"]
    push(client, op("phone-0003", copy, base=1, title="Tidied"))
    again = push(client, op("laptop-0002", copy, base=1, title="Tidied too"))[0]
    assert again["status"] == "conflict" and again["conflict_of"] == copy
    assert again["item_id"].startswith(R[1] + "-conflict-") and len(again["item_id"]) == len(copy)


def test_a_cursor_past_the_end_of_the_log_is_410_so_the_device_starts_again(client):
    """The box was restored from an older backup: the device's cursor points past the log it has now."""
    push(client, *[op(f"phone-000{i}", R[i]) for i in range(3)])
    head = feed(client)[-1]["cursor"]
    assert feed(client, cursor=head) == []
    r = client.get(FEED, params={"cursor": str(int(head) + 50)}, headers=OWNER)
    assert r.status_code == 410, r.text
    assert (r.json()["error"], r.json()["reason"]) == ("expired", "cursor_expired")
    assert [c["item_id"] for c in feed(client)] == [R[0], R[1], R[2]]  # from the start still works


def test_old_receipts_age_out_and_a_late_replay_never_overwrites(client, clock):
    from onemind_core.sync.log import RECEIPT_DAYS, SyncReceiptRow

    push(client, op("phone-0001", R[1]))
    stale = op("phone-0002", R[1], base=1, title="Edit from a phone that went quiet")
    push(client, stale)
    push(client, op("laptop-0001", R[1], base=2, title="Newer edit"))
    clock.advance(RECEIPT_DAYS * 86400 + 60)
    late = push(client, stale)[0]  # its receipt is gone, so it is applied again: as a copy, not over the newer edit
    assert late["status"] == "conflict" and late["replayed"] is False
    items = latest(feed(client))
    assert items[R[1]]["data"]["title"] == "Newer edit" and items[R[1]]["version"] == 3
    db = client.app.state.gateway.db
    with db.session() as s:
        keys = {r.key for r in s.query(SyncReceiptRow)}
    assert "phone-0001" not in keys and "phone-0002" in keys  # pruned on that push, then written again
