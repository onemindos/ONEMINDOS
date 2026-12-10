# SPDX-License-Identifier: Apache-2.0
import json
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

import pytest
import yaml

from conftest import OWNER, make_client
from onemind_core.builtin_apps.notes.record import decode_revisions
from onemind_core.routers import builtin_apps
from test_identity import csrf, enrol, idc, setup_owner  # noqa: F401 (pytest fixture)

BASE = "/v1/builtin-apps"
NOTES = BASE + "/notes/records"
KIND = {"kind": "note", "title": "Workshop", "body": "Desk drawing", "tags": ["bench"]}


def create(client, record=KIND, key="make-record", path=NOTES):
    response = client.post(path, json=record, headers={**OWNER, "Idempotency-Key": key})
    assert response.status_code == 201, response.text
    return response.json()


def credentials(tmp_path):
    path = tmp_path / "tokens.yaml"
    tokens = {
        OWNER["Authorization"].split()[1]: {"id": "record-owner", "kind": "person", "role": "owner"},
        "test-record-adult-only-123": {"id": "other-person", "kind": "person", "role": "adult"},
        "test-record-agent-only-123": {"id": "record-reader", "kind": "agent", "role": "agent",
                                       "scopes": ["builtin-records:read", "actions:request:builtin_record.change"]},
        "test-unscoped-agent-only-123": {"id": "unscoped", "kind": "agent", "role": "agent"},
    }
    path.write_text(yaml.safe_dump({"tokens": tokens}), encoding="utf-8")
    return path, [{"Authorization": f"Bearer {t}"} for t in list(tokens)[1:]]


def mcp(client, credential, method, **params):
    response = client.post("/mcp", headers={**credential, "Accept": "application/json, text/event-stream"},
                           json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
    assert response.status_code == 200, response.text
    return response.json()["result"]


def test_registry_records_and_search(client):
    assert client.get(BASE).status_code == 401
    apps = {x["id"]: x for x in client.get(BASE, headers=OWNER).json()}
    assert apps["find"]["roles"] == ["owner"]
    assert len(apps) == 43  # + OneFleet and OneMCP (founder app list, 2026-12-06)
    assert apps["calls"]["route"] == "/apps/calls"
    assert apps["weather"]["roles"] == ["owner", "adult"]
    assert apps["nearby"]["route"] == "/apps/nearby"
    assert {"clock", "calculator"} <= apps.keys()
    assert {"media", "news", "library"} <= apps.keys()
    assert apps["projects"]["route"] == "/work"
    assert apps["cameras"]["state"] == "existing"
    assert apps["cameras"]["route"] == "/cameras"
    assert apps["cameras"]["roles"] == ["owner", "adult"]
    assert client.get(BASE + "/cameras/records", headers=OWNER).status_code == 409
    store = client.app.state.builtin_apps.records
    row = create(client)
    saved = store.root / "notes" / f"{row['id']}.md"
    assert decode_revisions(saved.read_text())[0].model_dump(mode="json") == row
    assert saved.stat().st_mode & 0o777 == 0o600
    headers = {**OWNER, "Idempotency-Key": "make-record"}
    assert client.post(NOTES, json=KIND, headers=headers).status_code == 200
    assert client.post(NOTES, json={**KIND, "title": "A different note"}, headers=headers).status_code == 409
    assert client.get(NOTES, params={"q": "bench"}, headers=OWNER).json() == [row]
    assert client.get("/v1/search", params={"q": "bench"}, headers=OWNER).json()[0]["id"] == row["id"]
    item = NOTES + "/" + row["id"]
    assert client.put(item, headers=OWNER, json={**KIND, "title": "Version two", "version": 1}).status_code == 200
    assert client.put(item, headers=OWNER, json={**KIND, "title": "Stale edit", "version": 1}).status_code == 409
    page = client.get(item + "/history", headers=OWNER, params={"limit": 1})
    assert page.json() == [row]
    assert 'cursor=1' in page.headers["Link"]
    assert client.delete(item, headers=OWNER, params={"version": 2}).status_code == 204
    assert client.get(item, headers=OWNER).status_code == 404
    assert client.get("/v1/search", params={"q": "bench"}, headers=OWNER).json() == []
    assert client.get(item + "/history", headers=OWNER).json()[-1]["deleted"]


def test_sharing_and_scoped_tools(settings, clock, tmp_path):
    tokens, (adult, agent, unscoped) = credentials(tmp_path)
    with make_client(settings, clock, tokens_file=tokens) as client:
        row = create(client)
        item = NOTES + "/" + row["id"]
        assert client.get(item, headers=adult).status_code == 404
        assert client.get("/v1/search?q=Workshop", headers=adult).json() == []
        names = {tool["name"] for tool in mcp(client, agent, "tools/list")["tools"]}
        assert {"list_notes_records", "get_notes_records", "request_notes_records"} <= names
        assert "get_notes_records" not in {t["name"] for t in mcp(client, unscoped, "tools/list")["tools"]}
        assert mcp(client, agent, "tools/call", name="get_notes_records", arguments={"id": row["id"]})["isError"]
        shared = {**KIND, "version": 1, "shared_roles": ["adult"], "shared_agents": ["record-reader"]}
        assert client.put(item, json=shared, headers=OWNER).status_code == 200
        assert client.get(item, headers=adult).json()["version"] == 2
        assert client.get(item + "/history", headers=adult).json()[0]["version"] == 2
        assert client.put(item, headers=adult, json=shared).status_code == 404
        assert client.put(item, headers=agent, json=shared).status_code in (403, 404)
        out = mcp(client, agent, "tools/call", name="get_notes_records", arguments={"id": row["id"]})
        assert "Desk drawing" in out["structuredContent"]["body"] and out["_meta"]
        assert client.delete(item, headers=OWNER, params={"version": 2}).status_code == 204
        assert client.get(item, headers=adult).status_code == 404
        assert client.get(item + "/history", headers=adult).status_code == 404


def test_sample_manifest_one_api_and_event_path(settings, clock, tmp_path, monkeypatch):
    sample = tmp_path / "sample" / "manifest.yaml"
    sample.parent.mkdir()
    sample.write_text(yaml.safe_dump({
        "id": "sample", "name": "Sample", "icon": "Cube", "color": "#665544", "route": "/apps/sample",
        "panels": ["sample"], "cli_group": "sample", "state": "records", "kinds": ["note"], "roles": ["owner"],
    }), encoding="utf-8")
    load = builtin_apps.load_registry
    monkeypatch.setattr(builtin_apps, "load_registry", lambda schema: load(schema, tmp_path))
    tokens, (_, agent, _) = credentials(tmp_path)
    with make_client(settings, clock, tokens_file=tokens) as client:
        assert client.get(BASE, headers=OWNER).json()[0]["id"] == "sample"
        assert {t["name"] for t in mcp(client, agent, "tools/list")["tools"]} >= {"get_sample_records"}
        seen = []
        client.app.state.gateway.events.publish = lambda subject, data: seen.append((subject, json.loads(data)))
        path = BASE + "/sample/records"
        row = create(client, path=path)
        with ThreadPoolExecutor(2) as pool:
            responses = list(pool.map(lambda title: client.put(f"{path}/{row['id']}", headers=OWNER,
                                                               json={**KIND, "title": title, "version": 1}),
                                      ("Version A", "Version B")))
        assert sorted(r.status_code for r in responses) == [200, 409]
        assert [subject for subject, _ in seen] == ["onemind.event.sample.created", "onemind.event.sample.updated"]
        assert seen[0][1]["data"] == {"record_id": row["id"], "version": 1}


def test_agent_proposes_owner_reviews_and_approval_applies(settings, clock, tmp_path):
    tokens, (adult, agent, _) = credentials(tmp_path)
    with make_client(settings, clock, tokens_file=tokens) as client:
        proposed = {**KIND, "body": "Proposal contents stay outside the audit"}
        request = {"change": "create", "record": proposed}
        action = mcp(client, agent, "tools/call", name="request_notes_records", arguments=request)["structuredContent"]
        assert action["state"] == "awaiting_approval"
        action_id = action["action_id"]
        assert client.get(NOTES, headers=OWNER).json() == []
        preview = BASE + f"/notes/record-requests/{action_id}"
        assert client.get(preview, headers=OWNER).json()["record"]["body"] == proposed["body"]
        assert client.get(preview, headers=adult).status_code == 403
        assert client.post(f"/v1/actions/{action_id}/approve", headers=agent).status_code == 403
        plan = client.get(f"/v1/actions/{action_id}", headers=OWNER).json()["plan_sha256"]
        run = client.post(f"/v1/actions/{action_id}/approve", headers=OWNER, json={"plan_sha256": plan})
        assert run.status_code == 200 and run.json()["state"] == "succeeded", run.text
        assert client.get(NOTES, headers=OWNER).json()[0]["body"] == proposed["body"]
        assert proposed["body"] not in settings.audit_path.read_text()
        assert client.get(preview, headers=OWNER).status_code == 409


def test_record_request_replay_after_approval(client):
    row = create(client)
    request = {"change": "delete", "record_id": row["id"], "version": 1}
    path = BASE + "/notes/record-requests"
    headers = {**OWNER, "Idempotency-Key": "delete-record"}
    first = client.post(path, headers=headers, json=request)
    assert first.status_code == 201, first.text
    action = first.json()
    run = client.post(f"/v1/actions/{action['id']}/approve", headers=OWNER)
    assert run.status_code == 200 and run.json()["state"] == "succeeded", run.text
    replay = client.post(path, headers=headers, json=request)
    assert replay.status_code == 200 and replay.json()["id"] == action["id"], replay.text
    assert list(client.app.state.builtin_apps.pending.iterdir()) == []


def test_household_session_and_issued_read_only_agent(idc):
    setup_owner(idc)
    guest = enrol(idc, "guest", "visitor")
    cred = csrf(idc)
    token = idc.post("/v1/tokens", headers=cred, json={
        "name": "Record reader", "principal": {"kind": "agent", "id": "agent:record-reader"},
        "scopes": ["builtin-records:read"],
    })
    assert token.status_code == 201, token.text
    agent = {"Authorization": "Bearer " + token.json()["one_time"]["token"]}
    assert idc.post(NOTES, headers={**cred, "Idempotency-Key": "private-note"}, json=KIND).status_code == 201
    shared = idc.post(NOTES, headers={**cred, "Idempotency-Key": "shared-note"},
                      json={**KIND, "title": "Shared note", "shared_roles": ["guest"],
                            "shared_agents": ["agent:record-reader"]})
    assert shared.status_code == 201, shared.text
    assert [row["id"] for row in guest.get(NOTES).json()] == [shared.json()["id"]]
    assert [row["id"] for row in idc.get(NOTES, headers=agent).json()] == [shared.json()["id"]]
    names = {tool["name"] for tool in mcp(idc, agent, "tools/list")["tools"]}
    assert "get_notes_records" in names
    assert "request_notes_records" not in names
    assert idc.put(BASE + "/notes/records/" + shared.json()["id"], headers=agent,
                   json={**KIND, "version": 1}).status_code == 403


@pytest.mark.nats
@pytest.mark.xdist_group("nats")
def test_record_changes_reach_real_nats(settings, clock):
    import asyncio
    import os
    from threading import Event, Thread

    from onemind_core.bus import connect  # its flush() returns only once the SUB is live

    url = os.environ.get("ONEMIND_TEST_NATS_URL")
    if not url:
        pytest.skip("ONEMIND_TEST_NATS_URL not set")
    subjects = []
    ready, done, stop = Event(), Event(), Event()

    async def subscribe():
        nc = await connect(url)

        async def receive(msg):
            envelope = json.loads(msg.data)
            subjects.append((msg.subject, envelope["data"]))
            if len(subjects) == 3:
                done.set()

        await nc.subscribe("onemind.event.notes.>", cb=receive)
        await nc.flush()
        ready.set()
        while not stop.is_set():
            await asyncio.sleep(0.02)
        await nc.drain()

    thread = Thread(target=lambda: asyncio.run(subscribe()), daemon=True)
    thread.start()
    assert ready.wait(10)
    try:
        with make_client(settings, clock, nats_url=url) as client:
            import time

            bus = client.app.state.gateway.bus
            end = time.monotonic() + 10
            while not bus.connected and time.monotonic() < end:
                time.sleep(0.02)
            assert bus.connected
            row = create(client)
            item = NOTES + "/" + row["id"]
            assert client.put(item, headers=OWNER, json={**KIND, "version": 1}).status_code == 200
            assert client.delete(item, headers=OWNER, params={"version": 2}).status_code == 204
            assert done.wait(10)
    finally:
        stop.set()
        thread.join(10)
    assert subjects == [
        (f"onemind.event.notes.{change}", {"record_id": row["id"], "version": version})
        for version, change in enumerate(("created", "updated", "deleted"), 1)
    ]


def test_a_record_app_is_a_search_provider_only_once_it_holds_a_record(client):
    def providers():
        return client.get("/v1/search", params={"q": "bench"}, headers=OWNER).headers["OneMind-Search-Providers"].split(",")

    assert not [name for name in providers() if name.startswith("builtin_")]
    create(client)
    assert [name for name in providers() if name.startswith("builtin_")] == ["builtin_notes"]


def test_the_schema_loads_from_the_package_when_the_gateway_is_installed(tmp_path, monkeypatch):
    """An installed gateway has no sdk/ folder beside it: the registry must load from the packaged copy."""
    import onemind_core.builtin_apps as registry

    packaged = registry.PACKAGED_SCHEMA
    assert packaged.parent == Path(registry.__file__).resolve().parent  # inside the wheel's package
    assert packaged.read_bytes() == registry.REPO_SCHEMA.read_bytes()   # sdk/schema stays the source of truth
    monkeypatch.setattr(registry, "REPO_SCHEMA", tmp_path / "sdk" / "schema" / registry.SCHEMA)
    assert registry.schema_path(None) == packaged
    assert registry.schema_path(tmp_path) == packaged                  # a schema folder without this schema
    assert "notes" in registry.load_registry(None)
