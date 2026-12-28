# SPDX-License-Identifier: Apache-2.0
"""Recent file changes, cursor scope and bounded ordering on a large catalogue."""

import re
from datetime import timedelta
from time import perf_counter
from urllib.parse import parse_qs, urlsplit

from sqlalchemy import insert, select, text

from onemind_core.files.index import IndexRootRow, IndexRow

from files_support import ADULT, AGENT, GUEST, OWNER, fc, files_root, files_settings, ok, upload  # noqa: F401


def recent(fc, headers=OWNER, **params):
    response = fc.get("/v1/files/recent", headers=headers, params=params)
    files = ok(response)
    assert isinstance(files, list)
    link = response.links.get("next")
    assert (link is None) == ("link" not in response.headers)
    cursor = None
    if link:
        location = urlsplit(link["url"])
        assert location.path == "/v1/files/recent"
        query = parse_qs(location.query)
        assert query["limit"] == [str(params.get("limit", 50))]
        [cursor] = query["cursor"]
    return {"files": files, "next_cursor": cursor}


def test_recent_paginates_only_readable_additions_and_changes(fc, clock):
    ok(upload(fc, OWNER, "shared", "/", "earlier.txt", b"earlier"), 204)
    clock.advance(1)
    ok(upload(fc, OWNER, "home:owner", "/", "mine.txt", b"mine"), 204)
    clock.advance(1)
    ok(upload(fc, ADULT, "home:adult", "/", "private.txt", b"private"), 204)

    first = recent(fc, limit=1)
    [mine] = first["files"]
    assert mine["root"] == "home:owner" and mine["name"] == "mine.txt"
    cursor = first["next_cursor"]
    assert cursor
    wrong_person = fc.get("/v1/files/recent", headers=GUEST, params={"cursor": cursor})
    assert wrong_person.status_code == 422 and wrong_person.json()["reason"] == "invalid_cursor"
    tampered = ("x" if cursor[0] != "x" else "y") + cursor[1:]
    invalid = fc.get("/v1/files/recent", headers=OWNER, params={"cursor": tampered})
    assert invalid.status_code == 422 and invalid.json()["reason"] == "invalid_cursor"
    assert fc.get("/v1/files/recent").status_code == 401
    assert recent(fc, AGENT) == {"files": [], "next_cursor": None}

    clock.advance(1)
    ok(upload(fc, OWNER, "shared", "/", "new.txt", b"new"), 204)
    second = recent(fc, limit=1, cursor=cursor)
    [earlier] = second["files"]
    assert earlier["name"] == "earlier.txt" and second["next_cursor"] is None
    newest = fc.get("/v1/files/recent", headers=GUEST, params={"limit": 1})
    [before_link] = ok(newest)
    continuation = fc.get(newest.links["next"]["url"], headers=GUEST)
    assert ok(continuation) == [earlier]
    assert before_link["id"] != earlier["id"] and "link" not in continuation.headers
    assert [f["name"] for f in recent(fc, GUEST)["files"]] == ["new.txt", "earlier.txt"]
    assert [f["name"] for f in recent(fc, ADULT)["files"]] == ["new.txt", "private.txt", "earlier.txt"]

    q = {"root": "shared", "path": "/earlier.txt"}
    db = fc.app.state.files_service.index.db
    with db.session.begin() as session:
        row = session.get(IndexRow, earlier["id"])
        row.hash = None
        revision = row.revision
    clock.advance(1)
    ok(fc.get("/v1/files/preview", headers=OWNER, params=q))
    ok(fc.get("/v1/files/download", headers=OWNER, params=q))
    observed = ok(fc.get("/v1/files/stat", headers=OWNER, params=q))
    assert observed["hash"] and observed["revision"] > revision
    assert recent(fc, GUEST)["files"][-1] == earlier
    ok(upload(fc, OWNER, "shared", "/", "earlier.txt", b"changed", overwrite=True), 204)
    assert recent(fc, GUEST)["files"][0]["id"] == earlier["id"]
    ok(fc.post("/v1/files/ops", headers=OWNER, json={"op": "trash", **q}))
    assert [f["name"] for f in recent(fc, GUEST)["files"]] == ["new.txt"]


def test_recent_uses_bounded_index_order_on_one_hundred_thousand_files(fc, clock):
    db = fc.app.state.files_service.index.db
    now = clock()
    with db.session.begin() as session:
        session.add(IndexRootRow(root="shared", revision=100_000, floor=0, key="11" * 32, updated_at=now))
        for start in range(0, 100_000, 2_000):
            session.execute(insert(IndexRow), [
                {"file_id": f"fil_fixture{i:06d}", "root": "shared", "path": f"/item-{i}.txt",
                 "name": f"item-{i}.txt", "type": "file", "size": 1, "mtime_ns": 0,
                 "revision": i + 1, "deleted": False, "changed_at": now - timedelta(seconds=100_000 - i)}
                for i in range(start, start + 2_000)
            ])
    with db.session() as session:
        assert session.scalar(select(IndexRootRow.revision)) == 100_000
        postgres = db.engine.dialect.name == "postgresql"
        if postgres:
            session.execute(text("ANALYZE files_index"))  # its planner goes by these counts
        explain, live = ("EXPLAIN", "deleted IS FALSE") if postgres else ("EXPLAIN QUERY PLAN", "deleted IS 0")
        plans = [
            [str(row[-1]) for row in session.execute(text(
                f"{explain} SELECT file_id FROM files_index "
                f"WHERE root='shared' AND {live} AND type='file' AND changed_at <= CURRENT_TIMESTAMP "
                + boundary + " ORDER BY changed_at DESC, file_id DESC LIMIT 101"
            ))]
            for boundary in ("", "AND (changed_at, file_id) < (CURRENT_TIMESTAMP, 'fil_bound')")
        ]
    # Both databases seek in the index and read it in order: no table scan and no sorting.
    for plan in plans:
        if postgres:
            assert any(re.search(r"Index (Only )?Scan using ix_files_index_recent ", line) for line in plan), plan
            assert any("Index Cond:" in line and "root" in line and "changed_at" in line for line in plan), plan
            assert not any("Sort" in line or "Seq Scan" in line for line in plan), plan
        else:
            assert any("SEARCH" in line and "ix_files_index_recent" in line for line in plan), plan
            assert all("TEMP B-TREE" not in line for line in plan), plan

    start = perf_counter()
    first = recent(fc, limit=100)
    second = recent(fc, limit=100, cursor=first["next_cursor"])
    elapsed = perf_counter() - start
    print(f"Recent 100,000 rows: two HTTP pages of 100 in {elapsed:.3f}s, indexed keyset seeks")
    assert [f["name"] for f in first["files"] + second["files"]] == [
        f"item-{i}.txt" for i in range(99_999, 99_799, -1)
    ]
    feed = ok(fc.get("/v1/sync/changes", headers=OWNER, params={"root": "shared", "limit": 2}))
    assert [f["revision"] for f in feed["changes"]] == [1, 2]


def test_recent_openapi_declares_list_pagination_and_typed_private_errors(fc):
    route = fc.app.openapi()["paths"]["/v1/files/recent"]["get"]
    assert route["security"] == [{"bearer": ["files:use"]}]
    assert route["responses"]["200"]["headers"]["Link"]["schema"] == {"type": "string"}
    content = route["responses"]["200"]["content"]["application/json"]["schema"]
    assert content["type"] == "array" and content["items"]["$ref"].endswith("/File")
    for status in ("401", "403", "422", "503"):
        error = route["responses"][status]["content"]["application/json"]["schema"]
        assert error["$ref"].endswith("/ErrorBody")
