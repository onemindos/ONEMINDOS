# SPDX-License-Identifier: Apache-2.0
"""Lists in order, numbers, bringing back, deleting for good and several at once (WO-103 part 1)."""

import json
import os
import sqlite3
from base64 import urlsafe_b64decode
from urllib.parse import parse_qs, urlparse
from uuid import UUID

import pytest

from conftest import OWNER, make_client, owner_approve
from onemind_core.auth import Principal
from onemind_core.builtin_apps.legacy.record import CHAT_TAG
from onemind_core.builtin_apps.listing import MAX_CURSOR, Shelf, cursor_of, place, read_cursor
from onemind_core.builtin_apps.records import BuiltinRecord, CreateRecordRequest, DeleteRecordRequest, RecordInput
from onemind_core.connectors.import_records import RecordImporter
from test_builtin_apps import BASE, KIND, NOTES, create, credentials, mcp
from test_joined_agent_mcp import PID, call, grant  # noqa: F401 (pytest fixture)

ME = Principal("record-owner", "person", "owner")
OTHER = Principal("other-person", "person", "adult")
COUNTS, DELETED, MANY = (f"{BASE}/notes/{name}" for name in ("record-counts", "deleted-records", "record-changes"))


@pytest.fixture
def people(settings, clock, tmp_path):
    tokens, (adult, agent, _) = credentials(tmp_path)
    with make_client(settings, clock, tokens_file=tokens) as client:
        yield client, adult, agent


def walk(client, path=NOTES, headers=OWNER, between=lambda: None, **params):
    """Every page of a list by its Link header; `between` runs after each page."""
    pages, query = [], params
    while True:
        response = client.get(path, headers=headers, params=query)
        assert response.status_code == 200, response.text
        pages.append(response.json())
        if (link := response.headers.get("Link")) is None:
            return pages
        query = {k: v[0] for k, v in parse_qs(urlparse(link[1:link.index(">")]).query).items()}
        between()


def put(client, row, headers=OWNER, **changes):
    fields = {k: row[k] for k in RecordInput.model_fields} | {"version": row["version"]} | changes
    response = client.put(f"{NOTES}/{row['id']}", headers=headers, json=fields)
    assert response.status_code == 200, response.text
    return response.json()


def delete(client, row, headers=OWNER):
    assert client.delete(f"{NOTES}/{row['id']}", headers=headers, params={"version": row["version"]}).status_code == 204
    return row["version"] + 1


def audit_lines(settings, event):
    return [line for line in map(json.loads, settings.audit_path.read_text().splitlines()) if line["event"] == event]


def titles(rows):
    return [row["title"] for row in rows]


# ---- order ---------------------------------------------------------------------------------------------------

def test_the_last_change_comes_first_and_the_other_orders(client, clock):
    rows = []
    for index, title in enumerate(["banana", "Apple", "cherry"]):
        clock.advance(60)
        rows.append(create(client, {**KIND, "title": title}, key=f"k{index}"))
    clock.advance(60)
    put(client, rows[0], body="changed last")
    assert titles(client.get(NOTES, headers=OWNER).json()) == ["banana", "cherry", "Apple"]
    assert titles(client.get(NOTES, headers=OWNER, params={"order": "created"}).json()) == ["cherry", "Apple", "banana"]
    assert titles(client.get(NOTES, headers=OWNER, params={"order": "title"}).json()) == ["Apple", "banana", "cherry"]
    assert client.get(NOTES, headers=OWNER, params={"order": "size"}).status_code == 422


def test_a_bad_cursor_or_one_of_another_order_is_refused(client):
    for index in range(3):
        create(client, {**KIND, "title": f"Note {index}"}, key=f"k{index}")
    link = client.get(NOTES, headers=OWNER, params={"limit": 1}).headers["Link"]
    cursor = parse_qs(urlparse(link[1:link.index(">")]).query)["cursor"][0]
    assert client.get(NOTES, headers=OWNER, params={"cursor": cursor}).status_code == 200
    for bad in ({"cursor": cursor, "order": "title"}, {"cursor": cursor, "order": "created"}, {"cursor": "00000000-0000-4000-8000-000000000001"}, {"cursor": "WzFd"},
                {"cursor": "é"}, {"cursor": "W1tbW1tb"}):
        response = client.get(NOTES, headers=OWNER, params=bad)
        assert response.status_code == 422 and response.json()["reason"] == "invalid_cursor", (bad, response.text)


@pytest.mark.parametrize("order", ["changed", "created", "title"])
def test_no_item_is_doubled_or_lost_between_pages(client, clock, order):
    same_moment = [create(client, {**KIND, "title": "Same title"}, key=f"same-{i}") for i in range(5)]
    clock.advance(60)
    rest = [create(client, {**KIND, "title": f"Note {i}"}, key=f"rest-{i}") for i in range(6)]
    new = iter(range(100))

    def meanwhile():   # someone adds a note each time the person turns a page
        clock.advance(60)
        create(client, {**KIND, "title": f"New {next(new)}"}, key=f"new-{next(new)}")

    seen = [row["id"] for page in walk(client, limit=2, order=order, between=meanwhile) for row in page]
    assert len(seen) == len(set(seen))
    assert {row["id"] for row in same_moment + rest} <= set(seen)


# ---- a thousand items of two people --------------------------------------------------------------------------

@pytest.fixture
def thousand(people, clock, monkeypatch):
    client, adult, agent = people
    service = client.app.state.builtin_apps
    app, records = service.registry["notes"], service.records
    monkeypatch.setattr(os, "fsync", lambda _fd: None)   # 1000 files: the test is not about a power cut
    for index in range(1000):
        clock.advance(1)
        mine = index % 2 == 0
        shared = index % 10 == 1      # 100 of the other person's 500 are shared with owners and one agent
        records.change(app, ME if mine else OTHER, CreateRecordRequest(change="create", record=RecordInput(
            kind="note", title=f"{'mine' if mine else 'shared' if shared else 'secret'} {index:04}", body=f"text {index}",
            tags=["Bench" if index % 4 else "bench", *([] if mine or shared else ["secret-tag"])],
            place_id="yard" if mine or shared else "secret-place",
            shared_roles=["owner"] if shared else [], shared_agents=["record-reader"] if shared else [])), f"key-{index}")
    return client, adult, agent, records, app


def test_order_pages_and_numbers_over_a_thousand_items(thousand):
    client, adult, agent, _, _ = thousand
    expected = [f"{'mine' if i % 2 == 0 else 'shared'} {i:04}" for i in reversed(range(1000)) if i % 2 == 0 or i % 10 == 1]
    pages = walk(client, limit=100)
    assert [len(page) for page in pages] == [100] * 6
    assert [title for page in pages for title in titles(page)] == expected
    assert titles(client.get(NOTES, headers=OWNER, params={"shared_with_me": True, "limit": 1}).json()) == ["shared 0991"]

    counts = client.get(COUNTS, headers=OWNER).json()
    assert counts == {"all": 600, "shared_with_me": 100, "kinds": [{"id": "note", "count": 600}],
                      "tags": [{"id": "Bench", "count": 600}], "places": [{"id": "yard", "count": 600}], "deleted": 0}
    assert "secret" not in json.dumps(counts)
    other = client.get(COUNTS, headers=adult).json()
    assert (other["all"], other["shared_with_me"]) == (500, 0)
    seen = client.get(COUNTS, headers=agent).json()
    assert (seen["all"], seen["shared_with_me"], seen["deleted"]) == (100, 100, None) and "secret" not in json.dumps(seen)


def test_a_second_list_opens_only_the_files_that_changed(thousand, monkeypatch):
    client, _, _, records, _ = thousand
    opened = []
    real = os.open
    folder = str(records.root / "notes")
    monkeypatch.setattr(os, "open", lambda path, *a, **k: (opened.append(str(path)) if str(path).startswith(folder)
                                                           and str(path).endswith(".md") else None, real(path, *a, **k))[1])
    first = walk(client, limit=100)
    assert len(opened) == 1000
    opened.clear()
    assert walk(client, limit=100) == first
    assert client.get(NOTES, headers=OWNER, params={"q": "text 998"}).json() == [first[0][0]]
    assert client.get(COUNTS, headers=OWNER).status_code == 200
    assert opened == []
    changed = put(client, first[2][5], body="new text")
    opened.clear()
    assert client.get(NOTES, headers=OWNER, params={"limit": 1}).json() == [changed]
    assert opened == [f"{folder}/{changed['id']}.md"]


def test_items_beyond_the_memory_limit_are_read_again_and_checked_again(people, monkeypatch):
    client, adult, _ = people
    rows = [create(client, {**KIND, "title": f"Note {i}", "body": "x" * 100, "shared_roles": ["adult"]}, key=f"k{i}")
            for i in range(3)]
    records, app = client.app.state.builtin_apps.records, client.app.state.builtin_apps.registry["notes"]
    records._shelves["notes"] = shelf = Shelf(records.store, "notes", lambda _: False, keep_chars=150)
    assert sorted(client.get(NOTES, headers=OWNER).json(), key=lambda r: r["title"]) == rows
    assert [kept.whole for kept in shelf.items()].count(True) == 1
    assert len(client.get(NOTES, headers=adult, params={"q": "xxx"}).json()) == 3
    kept = shelf.items()
    for row in rows:    # sharing ends between the look at the shelf and the reading of the text
        put(client, row, shared_roles=[])
    monkeypatch.setattr(shelf, "items", lambda: kept)
    late = list(records.list(app, OTHER))
    assert len(late) == 1    # only the one whose text was already in memory


# ---- bringing back -------------------------------------------------------------------------------------------

def test_a_deleted_item_comes_back_as_it_was(people, settings):
    client, adult, _ = people
    row = create(client, {**KIND, "shared_roles": ["adult"]})
    item = f"{NOTES}/{row['id']}"
    gone = delete(client, row)
    listed = client.get(DELETED, headers=OWNER)
    assert listed.headers["Cache-Control"] == "no-store"
    assert [(r["id"], r["version"], r["deleted"]) for r in listed.json()] == [(row["id"], gone, True)]
    assert client.get(NOTES, headers=OWNER).json() == []
    assert client.get(COUNTS, headers=OWNER).json()["deleted"] == 1
    # The person it was shared with sees nothing of it, and cannot bring it back.
    assert client.get(DELETED, headers=adult).json() == [] and client.get(COUNTS, headers=adult).json()["deleted"] == 0
    assert client.post(item + "/restore", headers=adult, json={"version": gone}).status_code == 404
    assert client.post(item + "/restore", headers=OWNER, json={"version": 1}).status_code == 409

    back = client.post(item + "/restore", headers=OWNER, json={"version": gone})
    assert back.status_code == 200, back.text
    ignore = ("version", "updated_at")
    assert {k: v for k, v in back.json().items() if k not in ignore} == {k: v for k, v in row.items() if k not in ignore}
    assert back.json()["version"] == gone + 1
    assert client.get(item, headers=adult).status_code == 200
    assert client.get(DELETED, headers=OWNER).json() == []
    assert client.get("/v1/search?q=Workshop", headers=OWNER).json()[0]["id"] == row["id"]
    assert client.post(item + "/restore", headers=OWNER, json={"version": gone + 1}).status_code == 409   # not deleted
    [line] = audit_lines(settings, "notes.restored")
    assert line["data"]["payload"] == {"record_id": row["id"], "version": gone + 1}


def test_an_earlier_version_becomes_the_newest_and_the_history_stays(people):
    client, adult, _ = people
    first = create(client, {**KIND, "title": "First", "shared_roles": ["adult"], "place_id": "yard"})
    second = put(client, first, title="Second", body="other", tags=[], place_id=None, shared_roles=[])
    item = f"{NOTES}/{first['id']}"
    before = client.get(item + "/history", headers=OWNER).json()
    back = client.post(item + "/restore", headers=OWNER, json={"version": 2, "from_version": 1}).json()
    assert {k: back[k] for k in ("title", "body", "tags", "place_id", "version")} == {
        "title": "First", "body": first["body"], "tags": first["tags"], "place_id": "yard", "version": 3}
    assert back["shared_roles"] == [] and client.get(item, headers=adult).status_code == 404   # sharing never comes back by itself
    assert client.get(item + "/history", headers=OWNER).json() == [*before, back] and before == [first, second]
    for bad, status in (({"version": 3, "from_version": 9}, 404), ({"version": 3, "from_version": 3}, 409),
                        ({"version": 2, "from_version": 1}, 409), ({"version": 3, "from_version": 0}, 422)):
        assert client.post(item + "/restore", headers=OWNER, json=bad).status_code == status, bad


# ---- deleting for good ----------------------------------------------------------------------------------------

def test_deleting_for_good_leaves_nothing_but_the_id(people, settings):
    client, adult, _ = people
    row = create(client, {**KIND, "body": "a private thought"})
    item, trash = f"{NOTES}/{row['id']}", f"{DELETED}/{row['id']}"
    upload = {"name": "diagram.txt", "content_b64": "AAEC/w=="}
    assert client.post(item + "/attachments", json=upload, headers={**OWNER, "Idempotency-Key": "file"}).status_code == 201
    assert client.delete(trash, headers=OWNER, params={"version": 1}).status_code == 409   # it is not deleted yet
    gone = delete(client, row)
    assert client.delete(trash, headers=adult, params={"version": gone}).status_code == 404
    assert client.delete(trash, headers=OWNER, params={"version": 1}).status_code == 409
    assert client.delete(trash, headers=OWNER, params={"version": gone}).status_code == 204

    folder = client.app.state.builtin_apps.records.root / "notes"
    left = [path for path in folder.rglob("*") if path.is_file()]
    assert sorted(path.name for path in left) == [".write-lock", row["id"]]
    assert all(path.read_bytes() == b"" for path in left)
    for method, path in (("GET", item), ("GET", item + "/history"), ("GET", item + "/attachments")):
        assert client.request(method, path, headers=OWNER).status_code == 404
    assert client.get(DELETED, headers=OWNER).json() == [] and client.get(COUNTS, headers=OWNER).json()["deleted"] == 0
    assert client.post(item + "/restore", headers=OWNER, json={"version": gone}).status_code == 404
    assert client.delete(trash, headers=OWNER, params={"version": gone}).status_code == 404
    again = client.post(NOTES, json={**KIND, "body": "a private thought"}, headers={**OWNER, "Idempotency-Key": "make-record"})
    assert again.status_code == 409 and again.json()["reason"] == "deleted_for_good"
    [line] = audit_lines(settings, "notes.purged")
    assert line["data"]["payload"] == {"record_id": row["id"], "version": gone}
    assert "private thought" not in settings.audit_path.read_text()


def test_the_text_of_the_last_item_deleted_for_good_leaves_the_search_index(client):
    row = create(client, {**KIND, "title": "Zanzibar", "body": "a private thought"})
    index = client.app.state.search.index.path

    def indexed():
        with sqlite3.connect(index) as db:
            return db.execute("SELECT title, body FROM items WHERE provider = 'builtin_notes'").fetchall()

    assert client.get("/v1/search?q=Zanzibar", headers=OWNER).json()[0]["id"] == row["id"]
    assert "private thought" in str(indexed())
    gone = delete(client, row)
    assert client.delete(f"{DELETED}/{row['id']}", headers=OWNER, params={"version": gone}).status_code == 204
    assert client.get("/v1/search?q=Zanzibar", headers=OWNER).json() == []
    assert indexed() == []


def test_an_import_does_not_bring_back_what_was_deleted_for_good(client):
    service = client.app.state.builtin_apps
    app = service.registry["notes"]
    importer = RecordImporter(service.records, service.registry, ME, "drive")
    id = importer.note("doc-1", "Imported", "text")
    row = service.records.current(app, id, ME)
    service.records.change(app, ME, DeleteRecordRequest(change="delete", record_id=id, version=row.version))
    service.records.purge(app, ME, id, 2)
    assert importer.note("doc-1", "Imported", "text") == id
    assert list(service.records.list(app, ME)) == [] and list(service.records.list(app, ME, deleted=True)) == []


# ---- several at once -------------------------------------------------------------------------------------------

def test_several_at_once_each_with_its_own_answer(people, settings):
    client, adult, _ = people
    a, b, c, d = (create(client, {**KIND, "title": name}, key=name) for name in "abcd")
    gone = delete(client, d)
    foreign = client.post(NOTES, json={**KIND, "title": "theirs", "shared_roles": ["owner"]},
                          headers={**adult, "Idempotency-Key": "theirs"}).json()
    old = put(client, b, body="newer")
    lines = len(audit_lines(settings, "notes.updated"))

    answers = client.post(MANY, headers=OWNER, json={"changes": [
        {"change": "delete", "record_id": a["id"], "version": 1},
        {"change": "delete", "record_id": b["id"], "version": 1},            # an old version
        {"change": "delete", "record_id": foreign["id"], "version": 1},      # readable, but another person's
        {"change": "restore", "record_id": d["id"], "version": gone},
        {"change": "add_tag", "record_id": c["id"], "version": 1, "tag": "Garden"},
        {"change": "remove_tag", "record_id": c["id"], "version": 2, "tag": "BENCH"},
        {"change": "add_tag", "record_id": c["id"], "version": 3, "tag": "garden"},   # already there: nothing to save
    ]})
    assert answers.status_code == 200, answers.text
    rows = answers.json()
    assert [(r["record_id"], r["ok"], r["version"], r["error"]) for r in rows] == [
        (a["id"], True, 2, None), (b["id"], False, None, "stale_precondition"), (foreign["id"], False, None, "not_found"),
        (d["id"], True, gone + 1, None), (c["id"], True, 2, None), (c["id"], True, 3, None), (c["id"], True, 3, None)]
    assert {r["title"]: r["tags"] for r in client.get(NOTES, headers=OWNER).json()} == {
        "b": ["bench"], "c": ["Garden"], "d": ["bench"], "theirs": ["bench"]}
    assert client.get(f"{NOTES}/{b['id']}", headers=OWNER).json() == old
    assert len(audit_lines(settings, "notes.deleted")) == 2 and len(audit_lines(settings, "notes.restored")) == 1
    assert len(audit_lines(settings, "notes.updated")) == lines + 2
    assert "Garden" not in settings.audit_path.read_text()


def test_several_at_once_has_its_limits(people, monkeypatch):
    client, _, agent = people
    row = create(client, {**KIND, "tags": [f"t{i}" for i in range(20)]})
    one = {"change": "add_tag", "record_id": row["id"], "version": 1, "tag": "one more"}
    [answer] = client.post(MANY, headers=OWNER, json={"changes": [one]}).json()
    assert not answer["ok"] and "20 tags" in answer["message"]
    assert client.post(MANY, headers=OWNER, json={"changes": [one] * 101}).status_code == 422
    assert client.post(MANY, headers=OWNER, json={"changes": []}).status_code == 422
    assert client.post(MANY, headers=OWNER, json={"changes": [{"change": "purge", "record_id": row["id"], "version": 1}]}
                       ).status_code == 422
    assert client.post(MANY, headers=agent, json={"changes": [one]}).status_code == 403

    other = create(client, key="other")
    store = client.app.state.builtin_apps.records.store
    write = store.write
    monkeypatch.setattr(store, "write", lambda app, id, rows: (_ for _ in ()).throw(OSError("disk full"))
                        if str(id) == row["id"] else write(app, id, rows))
    answers = client.post(MANY, headers=OWNER, json={"changes": [
        {"change": "delete", "record_id": row["id"], "version": 1}, {"change": "delete", "record_id": other["id"], "version": 1}]})
    assert [(r["ok"], r["error"]) for r in answers.json()] == [(False, "unavailable"), (True, None)]


def test_a_damaged_file_does_not_stop_the_others(client, caplog):
    rows = [create(client, {**KIND, "title": name}, key=name) for name in "abc"]
    store = client.app.state.builtin_apps.records.store
    file = store.path("notes", rows[1]["id"])
    for damage in ("not a note at all", "---\n{}\n---\nprivate text", '---\n{"format": "onemind.note/v1", "record": '
                   '{"title": "private text"}, "history": []}\n---\n'):
        file.write_text(damage)
        answers = client.post(MANY, headers=OWNER, json={"changes": [
            {"change": "delete", "record_id": row["id"], "version": store.read("notes", row["id"])[-1].version
             if row is not rows[1] else 1} for row in rows]})
        assert answers.status_code == 200, answers.text
        assert [(r["ok"], r["error"]) for r in answers.json()] == [(True, None), (False, "unavailable"), (True, None)]
        assert file.read_text() == damage and "private text" not in answers.text + caplog.text
        for row in (rows[0], rows[2]):
            last = store.read("notes", row["id"])[-1]
            assert last.deleted
            restored = client.post(f"{NOTES}/{row['id']}/restore", headers=OWNER, json={"version": last.version})
            assert restored.status_code == 200


# ---- agents ------------------------------------------------------------------------------------------------------

def shared_and_deleted(client):
    row = create(client, {**KIND, "title": "Shared once", "shared_agents": ["record-reader"]})
    return row, delete(client, row)


def test_an_agent_never_sees_deleted_items_in_the_api_and_cannot_delete_for_good(people, settings):
    client, _, agent = people
    row, gone = shared_and_deleted(client)
    item, trash = f"{NOTES}/{row['id']}", f"{DELETED}/{row['id']}"
    refused = client.get(DELETED, headers=agent)
    assert refused.status_code == 403 and "Shared once" not in refused.text
    assert client.get(NOTES, headers=agent, params={"deleted": True}).json() == []
    counts = client.get(COUNTS, headers=agent).json()
    assert counts["deleted"] is None and counts["all"] == 0
    assert client.get(item, headers=agent).status_code == client.get(item + "/history", headers=agent).status_code == 404
    assert client.delete(trash, headers=agent, params={"version": gone}).status_code == 403
    assert client.post(item + "/restore", headers=agent, json={"version": gone}).status_code == 403
    # Nor by asking an owner: there is no such request.
    for change in ("purge", "delete_for_good"):
        asked = client.post(f"{BASE}/notes/record-requests", headers={**agent, "Idempotency-Key": change},
                            json={"change": change, "record_id": row["id"], "version": gone})
        assert asked.status_code == 422
    asked = client.post(f"{BASE}/notes/record-requests", headers={**agent, "Idempotency-Key": "delete-again"},
                        json={"change": "delete", "record_id": row["id"], "version": gone})
    assert asked.status_code == 404
    assert client.get(DELETED, headers=OWNER).json()[0]["id"] == row["id"]
    assert audit_lines(settings, "notes.purged") == []


def test_an_agent_never_sees_deleted_items_in_mcp_and_has_no_tool_to_delete_for_good(people):
    client, _, agent = people
    row, gone = shared_and_deleted(client)
    tools = {tool["name"]: tool for tool in mcp(client, agent, "tools/list")["tools"] if tool["name"].endswith("_notes_records")}
    assert set(tools) == {"list_notes_records", "get_notes_records", "request_notes_records"}
    assert "deleted" not in tools["list_notes_records"]["inputSchema"]["properties"]
    assert set(tools["request_notes_records"]["inputSchema"]["discriminator"]["mapping"]) == {"create", "update", "delete", "restore"}

    listed = mcp(client, agent, "tools/call", name="list_notes_records", arguments={"counts": True})
    assert listed["structuredContent"]["items"] == [] and "deleted" not in listed["structuredContent"]["counts"]
    got = mcp(client, agent, "tools/call", name="get_notes_records", arguments={"id": row["id"]})
    assert got["isError"] and "Shared once" not in json.dumps([listed, got])
    # A wrong version of a deleted item answers as an item that is not there.
    for version in (1, gone + 1):
        out = mcp(client, agent, "tools/call", name="request_notes_records",
                  arguments={"change": "restore", "record_id": row["id"], "version": version})
        assert out["structuredContent"]["error"] == "not_found"


def test_an_agent_asks_and_an_owner_approves_bringing_back(people):
    client, adult, agent = people
    row, gone = shared_and_deleted(client)
    item = f"{NOTES}/{row['id']}"
    asked = mcp(client, agent, "tools/call", name="request_notes_records",
                arguments={"change": "restore", "record_id": row["id"], "version": gone})["structuredContent"]
    assert asked["state"] == "awaiting_approval" and client.get(item, headers=OWNER).status_code == 404
    preview = client.get(f"{BASE}/notes/record-requests/{asked['action_id']}", headers=OWNER)
    assert preview.json() == {"change": "restore", "record_id": row["id"], "version": gone, "from_version": None}
    assert client.post(f"/v1/actions/{asked['action_id']}/approve", headers=agent).status_code == 403
    done = owner_approve(client, asked["action_id"])
    assert done.status_code == 200 and done.json()["state"] == "succeeded", done.text
    assert client.get(item, headers=agent).json()["version"] == gone + 1


def test_an_agent_cannot_bring_back_a_version_it_was_never_shown(people):
    client, _, agent = people
    first = create(client, {**KIND, "body": "before it was shared"})
    put(client, first, body="for the agent", shared_agents=["record-reader"])
    ask = {"change": "restore", "record_id": first["id"], "version": 2, "from_version": 1}
    out = mcp(client, agent, "tools/call", name="request_notes_records", arguments=ask)
    assert out["structuredContent"]["error"] == "not_found"
    hidden = create(client, key="hidden")
    ask = {"change": "restore", "record_id": hidden["id"], "version": delete(client, hidden)}
    out = mcp(client, agent, "tools/call", name="request_notes_records", arguments=ask)
    assert out["structuredContent"]["error"] == "not_found"


def test_mcp_lists_in_order_by_kind_and_with_numbers(people, clock):
    client, _, agent = people
    for index in range(23):
        clock.advance(60)
        create(client, {**KIND, "title": f"Note {index:02}", "shared_agents": ["record-reader"]}, key=f"k{index}")
    create(client, {**KIND, "title": "Not shared", "tags": ["hidden"]}, key="private")

    def page(**arguments):
        return mcp(client, agent, "tools/call", name="list_notes_records", arguments=arguments)

    first = page(counts=True)["structuredContent"]
    assert titles(first["items"]) == [f"Note {i:02}" for i in range(22, 2, -1)]
    assert first["counts"] == {"all": 23, "kinds": [{"id": "note", "count": 23}], "tags": [{"id": "bench", "count": 23}],
                               "places": []}
    second = page(after=first["after"])["structuredContent"]
    assert titles(second["items"]) == ["Note 02", "Note 01", "Note 00"] and second["after"] is None and "counts" not in second
    assert titles(page(order="title", kind="note")["structuredContent"]["items"])[0] == "Note 00"
    assert page(after=first["after"], order="title")["isError"]
    for bad in ({"order": "size"}, {"order": ["title"]}, {"kind": "event"}, {"counts": 1}, {"after": 3}):
        response = client.post("/mcp", headers={**agent, "Accept": "application/json, text/event-stream"}, json={
            "jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "list_notes_records", "arguments": bad}})
        assert "error" in response.json(), (bad, response.text)


def test_the_mark_for_the_next_page_holds_nothing_the_answer_hides(people):
    client, _, agent = people
    secrets = [f"password=hunter{i:02}-Zx9QqLw81" for i in range(25)] + [f"Mail person{i:02}@example.org" for i in range(20)]
    made = [create(client, {**KIND, "title": title, "shared_agents": ["record-reader"]}, key=title)["id"]
            for title in [*secrets, *(f"Note {i}" for i in range(5))]]

    def opened(mark):
        return urlsafe_b64decode(mark + "=" * (-len(mark) % 4)).decode()

    seen, after, marks = [], "", []
    while after is not None:
        out = mcp(client, agent, "tools/call", name="list_notes_records", arguments={"order": "title", "after": after})
        seen += [row["id"] for row in out["structuredContent"]["items"]]
        if (after := out["structuredContent"]["after"]) is not None:
            marks.append(opened(after))
        assert "hunter" not in json.dumps(out) and "@" not in json.dumps(out)
    assert len(marks) == 2 and sorted(seen) == sorted(made)      # three pages, nothing lost, nothing twice
    assert marks[0].startswith('["title", "mail [email]"') and marks[1].startswith('["title", "password=[redacted]"')

    # The same list over the API, for the agent and for the person.
    walked = [row["id"] for page in walk(client, headers=agent, limit=20, order="title") for row in page]
    assert walked == seen
    link = client.get(NOTES, headers=agent, params={"order": "title", "limit": 20}).headers["Link"]
    assert "example.org" not in opened(parse_qs(urlparse(link[1:link.index(">")]).query)["cursor"][0])
    mine = [title for page in walk(client, limit=20, order="title") for title in titles(page)]
    assert mine == sorted(mine, key=str.casefold) and len(mine) == 50    # a person's order goes by the real title


def test_a_private_item_is_only_its_authors_in_lists_and_numbers(people):
    client, adult, agent = people
    records = client.app.state.builtin_apps.records
    now = records.gw.clock()
    # Saving refuses to share a private item, so a file like this can only come from elsewhere.
    row = BuiltinRecord(kind="conversation", title="A private talk", tags=[CHAT_TAG], id=UUID(int=0xa << 124), author=ME.id,
                        created_at=now, updated_at=now, version=1, shared_roles=["adult"], shared_agents=["record-reader"])
    records.store.write("legacy", row.id, [row])
    for headers, all_, reads in ((OWNER, 1, 200), (adult, 0, 404), (agent, 0, 404)):
        assert client.get(f"{BASE}/legacy/records/{row.id}", headers=headers).status_code == reads
        listed, counts = (client.get(f"{BASE}/legacy/{path}", headers=headers) for path in ("records", "record-counts"))
        assert (len(listed.json()), counts.json()["all"]) == (all_, all_), listed.text
        assert [kind["count"] for kind in counts.json()["kinds"] if kind["count"]] == [1] * all_


def test_an_agents_places_bound_the_numbers_and_what_it_may_ask_back(client, grant):  # noqa: F811
    grant(apps=frozenset({"notes"}), places=frozenset({"yard"}))
    yard = create(client, {**KIND, "place_id": "yard", "shared_agents": [PID]}, key="yard")
    house = create(client, {**KIND, "place_id": "house", "shared_agents": [PID], "tags": ["indoors"]}, key="house")
    moved = put(client, create(client, {**KIND, "place_id": "house", "shared_agents": [PID]}, key="moved"), place_id="yard")
    out = call(client, "list_notes_records", counts=True)
    assert out["counts"]["all"] == 2 and out["counts"]["places"] == [{"id": "yard", "count": 2}]
    assert "indoors" not in json.dumps(out)
    ask = {"change": "restore", "record_id": house["id"], "version": delete(client, house)}
    assert call(client, "request_notes_records", **ask)["error"] == "not_found"
    ask = {"change": "restore", "record_id": moved["id"], "version": 2, "from_version": 1}   # its old place is not granted
    assert call(client, "request_notes_records", **ask)["error"] == "not_found"
    ask = {"change": "restore", "record_id": yard["id"], "version": delete(client, yard)}
    assert call(client, "request_notes_records", **ask)["state"] == "awaiting_approval"


def test_the_longest_title_still_makes_a_cursor_the_gateway_takes_back(clock):
    title = "\u0390" * 200     # one letter that becomes three in lower case
    row = BuiltinRecord(kind="note", title=title, id=UUID(int=1), author="a", created_at=clock.now, updated_at=clock.now, version=1)
    cursor = cursor_of("title", row, False)
    assert len(cursor) <= MAX_CURSOR and read_cursor("title", cursor) == place("title", row, False)
