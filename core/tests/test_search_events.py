# SPDX-License-Identifier: Apache-2.0
"""I10: record events keep the search index fresh without a stat walk of every record file."""

from __future__ import annotations

from pathlib import Path

from conftest import OWNER
from test_builtin_apps import KIND, NOTES, create


def provider(client):
    # The Actions provider (I8) sits beside the record providers and has no app entry.
    [prov] = [p for p in client.app.state.search.extra if getattr(p, "entry", None) is not None and p.entry.id == "notes"]
    return prov


def ids(client, q):
    return [h["title"] for h in client.get("/v1/search", params={"q": q}, headers=OWNER).json()]


def count_stats(monkeypatch):
    calls = []
    real = Path.stat

    def counting(self, *a, **kw):
        calls.append(self.name)
        return real(self, *a, **kw)

    monkeypatch.setattr(Path, "stat", counting)
    return calls


def test_an_edit_is_searchable_at_once_without_a_full_walk(client, monkeypatch):
    row = create(client)
    assert ids(client, "bench")           # first query walks everything (start-up)
    item = NOTES + "/" + row["id"]
    stats = count_stats(monkeypatch)
    out = client.put(item, headers=OWNER, json={**KIND, "title": "Zebra crossing", "body": "Stripes", "tags": [], "version": 1})
    assert out.status_code == 200
    stats.clear()
    assert ids(client, "zebra") == ["Zebra crossing"]
    assert ids(client, "bench") == []
    assert [n for n in stats if n.endswith((".md", ".json"))] == []   # no record file was stat-ed


def test_a_deleted_record_leaves_the_index_at_once(client):
    row = create(client)
    assert ids(client, "bench")
    assert client.delete(NOTES + "/" + row["id"], headers=OWNER, params={"version": 1}).status_code == 204
    assert ids(client, "bench") == []


def test_a_dropped_event_is_fixed_by_the_timed_walk(client):
    row = create(client)
    assert ids(client, "bench")
    prov = provider(client)
    events = client.app.state.gateway.events
    events._subs[:] = [(p, h) for p, h in events._subs if h != prov.on_event]  # noqa: SLF001  (the bus drops events)
    item = NOTES + "/" + row["id"]
    assert client.put(item, headers=OWNER, json={**KIND, "title": "Quokka", "body": "Island", "tags": [], "version": 1}).status_code == 200
    assert ids(client, "quokka") == []        # stale: no event, no walk yet
    start = prov.clock()
    prov.clock = lambda: start + 601          # ten minutes pass
    assert ids(client, "quokka") == ["Quokka"]
