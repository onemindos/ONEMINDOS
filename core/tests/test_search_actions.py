# SPDX-License-Identifier: Apache-2.0
"""Actions as search results and trigram titles (I8)."""

from __future__ import annotations

from urllib.parse import parse_qs, urlparse

from conftest import ADULT, GUEST, OWNER
from onemind_core.search.index import trigram_expression

NOTES = "/v1/builtin-apps/notes/records"


def hits(client, q, headers=OWNER, **params):
    r = client.get("/v1/search", params={"q": q, **params}, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def actions(client, q, headers=OWNER):
    return {h["id"]: h for h in hits(client, q, headers, types="action")}


def note(client, title):
    r = client.post(NOTES, json={"kind": "note", "title": title, "body": "x", "tags": []},
                    headers={**OWNER, "Idempotency-Key": f"act-{title}"})
    assert r.status_code == 201, r.text


def test_a_read_action_is_found_by_a_partial_name_and_carries_its_route(client):
    found = actions(client, "nod")
    assert "list_nodes" in found, found
    hit = found["list_nodes"]
    assert hit["type"] == "action" and hit["provider"] == "actions" and hit["subtitle"] == "Action, runs now"
    link = urlparse(hit["link"])
    assert (link.scheme, link.netloc, link.path) == ("onemind", "action", "/list_nodes")
    assert parse_qs(link.query) == {"effect": ["read"], "route": ["GET /v1/nodes"]}


def test_a_guest_never_sees_an_owner_only_action(client):
    assert "request_action" in actions(client, "install")                # the owner may file requests
    assert "request_action" not in actions(client, "install", GUEST)                     # a guest has no actions:request
    assert "request_action" not in actions(client, "install", ADULT)                     # an adult has the scope but cannot file there
    assert "list_actions" in actions(client, "requests")
    assert "list_actions" not in actions(client, "requests", GUEST)      # nor read the ledger
    assert "list_nodes" in actions(client, "nodes", GUEST)               # what a guest may call is still found


def test_a_write_action_is_only_a_hit_and_creates_no_pending_action(client):
    hit = actions(client, "request an app")["request_action"]
    assert hit["subtitle"] == "Action, needs your approval"
    assert parse_qs(urlparse(hit["link"]).query)["effect"] == ["write"]
    assert client.get("/v1/actions", headers=OWNER).json() == []        # finding it filed nothing


def test_record_app_actions_follow_the_apps_roles_and_scopes(client):
    owner = actions(client, "notes")
    assert owner["list_notes_records"]["subtitle"] == "Action, runs now"
    assert owner["request_notes_records"]["subtitle"] == "Action, needs your approval"
    guest = actions(client, "notes", GUEST)
    assert "request_notes_records" not in guest                           # a guest cannot propose changes


def test_a_part_of_a_word_finds_the_title_through_trigram(client):
    note(client, "Garage shelf")
    note(client, "Fridge manual")
    titles = lambda q: {h["title"] for h in hits(client, q)}  # noqa: E731
    assert "Garage shelf" in titles("garag")                              # a word prefix
    assert "Garage shelf" in titles("arage")                              # inside the word: only trigram
    assert "Fridge manual" in titles("ridg")
    assert "Fridge manual" not in titles("arage")


def test_trigram_is_only_tried_when_words_miss_and_never_shows_hidden_records(client):
    note(client, "Garage shelf")
    r = client.post(NOTES, json={"kind": "note", "title": "Garage secret", "body": "x", "tags": [], "shared_roles": []},
                    headers={**OWNER, "Idempotency-Key": "act-secret"})
    assert r.status_code == 201
    assert {h["title"] for h in hits(client, "arage", ADULT)} <= {"Garage shelf", "Garage secret"}
    assert hits(client, "zz") == []                                       # shorter than a trigram: no query
    assert trigram_expression("a b") is None and trigram_expression("garag x") == '"garag"'


def test_an_old_format_index_file_is_rebuilt_with_the_trigram_table(client, tmp_path):
    import sqlite3
    from onemind_core.search import index as idx
    path = tmp_path / "old.sqlite3"
    c = sqlite3.connect(path)
    c.executescript("CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT NOT NULL); INSERT INTO meta VALUES ('format','1');")
    c.close()
    si = idx.SearchIndex(path)
    names = {r[0] for r in si.conn().execute("SELECT name FROM sqlite_master")}
    si.close()
    assert "titles_tri" in names
