# SPDX-License-Identifier: Apache-2.0
"""GET /v1/graph: relation edges in the search index, filtered per person (I6)."""

from __future__ import annotations

import sqlite3

from conftest import ADULT, OWNER
from onemind_core.search import index as idx

NOTES = "/v1/builtin-apps/notes/records"


def note(client, title, *, tags=(), place=None, node=None, shared=(), key=None):
    row = {"kind": "note", "title": title, "body": "x", "tags": list(tags), "shared_roles": list(shared)}
    if place:
        row["place_id"] = place
    if node:
        row["node_id"] = node
    r = client.post(NOTES, json=row, headers={**OWNER, "Idempotency-Key": key or f"graph-{title}"})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def graph(client, ref, headers=OWNER, **params):
    return client.get("/v1/graph", params={"item": ref, **params}, headers=headers)


def ref(record_id):
    return f"builtin_notes:{record_id}"


def shape(body):
    return {"nodes": sorted((n["id"], n["degree"]) for n in body["nodes"]),
            "edges": sorted((e["source"], e["target"], e["rel"]) for e in body["edges"]), "truncated": body["truncated"]}


def test_a_shared_tag_and_place_link_two_records(client):
    a = note(client, "Bench plan", tags=["Shop"], place="garage")
    b = note(client, "Bench order", tags=["shop"], place="garage")
    c = note(client, "Unrelated", tags=["kitchen"])
    r = graph(client, ref(a))
    assert r.status_code == 200, r.text
    body = r.json()
    ids = {n["id"] for n in body["nodes"]}
    assert ids == {ref(a), "#shop", "onemap:garage"}                 # depth 1: the record's own links
    assert {(e["source"], e["target"], e["rel"]) for e in body["edges"]} == {
        (ref(a), "#shop", "tag"), (ref(a), "onemap:garage", "at")}
    by_id = {n["id"]: n for n in body["nodes"]}
    assert by_id[ref(a)]["kind"] == "item" and by_id[ref(a)]["link"] == f"onemind://app/notes/records/{a}"
    assert by_id["#shop"]["kind"] == "tag" and by_id["onemap:garage"]["kind"] == "ref"
    two = graph(client, ref(a), depth=2).json()
    assert {n["id"] for n in two["nodes"]} == {ref(a), ref(b), "#shop", "onemap:garage"}
    assert ref(c) not in {n["id"] for n in two["nodes"]} and not two["truncated"]
    assert {n["id"]: n["degree"] for n in two["nodes"]}["#shop"] == 2
    tag_start = graph(client, "#shop", depth=1).json()
    assert {n["id"] for n in tag_start["nodes"]} == {"#shop", ref(a), ref(b)}


def test_another_persons_private_record_never_appears_and_changes_no_count(client):
    a = note(client, "Shared bench", tags=["shop"], place="garage", shared=["adult"])
    before = graph(client, ref(a), ADULT, depth=2)
    assert before.status_code == 200, before.text
    hidden = note(client, "Private bench", tags=["shop"], place="garage")
    after = graph(client, ref(a), ADULT, depth=2)
    assert after.status_code == 200
    assert ref(hidden) not in after.text and "Private bench" not in after.text
    assert shape(after.json()) == shape(before.json())               # same nodes, links, degrees, truncated
    assert graph(client, ref(hidden), ADULT).status_code == 404      # the start itself is hidden: same as missing
    assert graph(client, "builtin_notes:nope", ADULT).status_code == 404
    assert ref(hidden) in {n["id"] for n in graph(client, ref(a), OWNER, depth=2).json()["nodes"]}  # the owner sees it


def test_a_hidden_record_does_not_bridge_two_visible_ones(client):
    a = note(client, "Visible one", tags=["x"], place="p1", shared=["adult"])
    h = note(client, "Hidden", tags=["x"], place="p2")
    b = note(client, "Visible two", tags=["y"], place="p2", shared=["adult"])
    seen = {n["id"] for n in graph(client, ref(a), ADULT, depth=2).json()["nodes"]}
    assert ref(b) not in seen and ref(h) not in seen
    owner = {n["id"] for n in graph(client, ref(a), OWNER, depth=2).json()["nodes"]}
    assert ref(h) in owner and ref(b) not in owner                   # b is three hops away for the owner too


def test_delete_removes_edges(client):
    a = note(client, "Gone soon", tags=["shop"], place="garage")
    b = note(client, "Stays", tags=["shop"])
    assert ref(a) in {n["id"] for n in graph(client, "#shop").json()["nodes"]}
    assert client.delete(f"{NOTES}/{a}", headers=OWNER, params={"version": 1}).status_code == 204
    nodes = {n["id"] for n in graph(client, "#shop").json()["nodes"]}
    assert nodes == {"#shop", ref(b)}
    svc = client.app.state.search
    row = svc.index.conn().execute("SELECT count(*) FROM edges WHERE dst_key = 'onemap:garage'").fetchone()
    assert row[0] == 0


def test_depth_above_two_is_refused_and_a_bad_start_is_422(client):
    a = note(client, "Any", tags=["t"])
    assert graph(client, ref(a), depth=3).status_code == 422
    assert graph(client, ref(a), depth=0).status_code == 422
    assert graph(client, "no-colon").status_code == 422
    assert client.get("/v1/graph", params={"item": ref(a)}).status_code == 401


def test_an_old_format_file_is_rebuilt_with_its_edges(client):
    a = note(client, "Survivor", tags=["shop"])
    assert graph(client, ref(a)).status_code == 200
    svc = client.app.state.search
    path = svc.index.path
    svc.index.close()
    old = sqlite3.connect(path)
    old.execute("UPDATE meta SET value = '1' WHERE key = 'format'")
    old.execute("DROP TABLE edges")
    old.commit()
    old.close()
    r = graph(client, ref(a))
    assert r.status_code == 200, r.text
    assert {n["id"] for n in r.json()["nodes"]} == {ref(a), "#shop"}
    assert svc.index.conn().execute("SELECT value FROM meta WHERE key = 'format'").fetchone()[0] == idx.FORMAT


def test_the_walk_stops_at_its_cap_and_says_so(client, monkeypatch):
    first = note(client, "Hub 0", tags=["hub"])
    for i in range(1, 6):
        note(client, f"Hub {i}", tags=["hub"])
    body = graph(client, "#hub", max_nodes=3).json()
    assert len(body["nodes"]) == 3 and body["truncated"] is True
    assert all(e["source"] in {n["id"] for n in body["nodes"]} for e in body["edges"])
    assert ref(first) not in graph(client, "#nothing").text
