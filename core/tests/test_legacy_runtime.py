# SPDX-License-Identifier: Apache-2.0
import json
from copy import deepcopy
from datetime import UTC, datetime
from uuid import UUID

import anyio
import pytest

from conftest import ADULT, AGENT, OWNER, action_body, make_client
from onemind_core.agent_discovery import AgentDiscoveryView, AgentObservation
from onemind_core.legacy.model import LegacySettings
from test_geo import SITE

TURNS = "/v1/legacy/turns"
RECORDS = "/v1/builtin-apps/legacy/records"


class FakeModel:
    def __init__(self):
        self.calls = []
        self.frames = [[{"content": "Local "}, {"content": "answer."}]]

    async def stream(self, messages, tools):
        self.calls.append((deepcopy(messages), deepcopy(tools)))
        for frame in self.frames.pop(0):
            yield frame


@pytest.fixture
def legacy(settings, clock, executor):
    sections = {**settings.sections, "legacy": LegacySettings(model="fake-model")}
    with make_client(settings, clock, executor, sections=sections) as client:
        model = FakeModel()
        client.app.state.legacy.model = model
        yield client, model


def turn(client, body, key="turn", credential=OWNER):
    return client.post(TURNS, headers={**credential, "Idempotency-Key": key}, json=body)


def events(response):
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "application/x-ndjson"
    return [json.loads(line) for line in response.iter_lines()]


def test_attention_reads_real_approvals_and_saves_private_idempotent_turn(legacy, clock, settings):
    client, model = legacy
    requested = client.post("/v1/actions", headers=AGENT, json=action_body(clock))
    assert requested.status_code == 201, requested.text
    action = requested.json()
    assert [row["type"] for row in client.get("/v1/alerts", headers=OWNER).json()] == ["approval.requested"]

    body = {"prompt": "What needs me?", "intent": "attention"}
    reply = events(turn(client, body))
    assert [event["type"] for event in reply] == ["sources", "text", "text", "done"]
    assert set(reply[0]["sources"]) == {"approvals", "alerts"}
    messages, tools = model.calls[0]
    assert not tools
    data = json.loads(messages[1]["content"].partition(": ")[2])
    assert data == {"approvals": [{"id": action["id"], "type": action["type"],
                                  "created_at": action["created_at"]}], "alerts": []}

    conversation = reply[-1]["conversation_id"]
    url = f"{RECORDS}/{conversation}"
    record = client.get(url, headers=OWNER).json()
    assert record["kind"] == "conversation" and record["version"] == 1
    assert json.loads(record["body"])["turns"][0]["answer"] == "Local answer."
    assert client.get(url, headers=ADULT).status_code == 404
    assert turn(client, {**body, "conversation_id": conversation}, credential=ADULT).status_code == 404
    replay = events(turn(client, {**body, "conversation_id": conversation}))
    assert replay[-2:] == [{"type": "text", "text": "Local answer."}, reply[-1]]
    assert turn(client, {**body, "prompt": "A different question"}).status_code == 409
    assert client.get(url, headers=OWNER).json()["version"] == 1
    assert len(model.calls) == 1
    audit = settings.audit_path.read_text()
    reads = [row["data"]["source"] for row in map(json.loads, audit.splitlines()) if row["event"] == "legacy.read"]
    assert {"conversation", "approvals", "alerts"} <= set(reads)
    assert body["prompt"] not in audit and "Local answer." not in audit


def test_saved_chat_cannot_be_shared_or_opened_by_another_person(legacy):
    client, _ = legacy
    conversation = events(turn(client, {"prompt": "Private question"}))[-1]["conversation_id"]
    url = f"{RECORDS}/{conversation}"
    opened = client.get(url, headers=OWNER)
    assert opened.headers["Cache-Control"] == "no-store"
    record = opened.json()
    update = {key: record[key] for key in ("kind", "title", "body", "version")}
    assert client.put(url, headers=OWNER, json={**update, "shared_roles": ["adult"]}).status_code == 422

    # A pre-existing box could have shared a chat and removed its tag through the generic editor.
    builtin = client.app.state.builtin_apps
    path = builtin.records.path(builtin.registry["legacy"], UUID(conversation))
    original = json.loads(path.read_text())[0]
    path.write_text(json.dumps([original, {**original, "tags": [], "shared_roles": ["adult"], "version": 2}]))
    assert client.get(url, headers=OWNER).status_code == 200
    assert client.get(url, headers=ADULT).status_code == 404
    assert client.get(url + "/history", headers=ADULT).status_code == 404
    assert client.get(RECORDS, headers=ADULT).json() == []

    notes = client.post(RECORDS, headers={**OWNER, "Idempotency-Key": "manual"}, json={
        "kind": "conversation", "title": "Shared notes", "body": "Minutes", "shared_roles": ["adult"],
    })
    assert notes.status_code == 201
    assert client.get(f"{RECORDS}/{notes.json()['id']}", headers=ADULT).status_code == 200


def test_disconnecting_mid_reply_closes_the_model_and_releases_the_turn(legacy):
    client, model = legacy

    async def disconnect():
        partial = anyio.Event()
        closed = anyio.Event()
        body_sent = False

        async def model_stream(*_):
            try:
                yield {"content": "Partial reply"}
                await anyio.sleep_forever()
            finally:
                closed.set()

        async def receive():
            nonlocal body_sent
            if not body_sent:
                body_sent = True
                return {"type": "http.request", "body": b'{"prompt":"Question"}', "more_body": False}
            await partial.wait()
            return {"type": "http.disconnect"}

        async def send(message):
            if message.get("body") and json.loads(message["body"])["type"] == "text":
                partial.set()

        scope = {
            "type": "http", "asgi": {"version": "3.0", "spec_version": "2.3"}, "http_version": "1.1",
            "method": "POST", "scheme": "http", "path": TURNS, "query_string": b"", "root_path": "",
            "headers": [(name.lower().encode(), value.encode()) for name, value in {
                **OWNER, "Content-Type": "application/json", "Idempotency-Key": "stop"}.items()],
            "client": ("testclient", 50000), "server": ("testserver", 80), "state": {},
        }
        client.app.state.legacy.model.stream = model_stream
        with anyio.fail_after(3):
            await client.app(scope, receive, send)
        assert partial.is_set() and closed.is_set()

    stream = model.stream
    client.portal.call(disconnect)
    model.stream = stream
    assert client.get(RECORDS, headers=OWNER).json() == []
    assert events(turn(client, {"prompt": "Question"}, key="stop"))[-1]["type"] == "done"


def test_place_context_only_sends_rows_for_the_selected_place(legacy):
    client, model = legacy
    site = {**SITE, "address": "Private address text"}
    for body in (site, {**SITE, "id": "other", "name": "Other place"}):
        assert client.post("/v1/sites", headers=OWNER, json=body).status_code == 201
    records = {}
    for place, title in (("yard", "Yard equipment"), ("other", "Other equipment")):
        saved = client.post("/v1/builtin-apps/notes/records", headers={**OWNER, "Idempotency-Key": place},
                            json={"kind": "note", "title": title, "place_id": place, "body": "Private note body"})
        assert saved.status_code == 201, saved.text
        records[place] = saved.json()["id"]
    spaces = client.get("/v1/me/spaces", headers=OWNER)
    assert spaces.status_code == 200
    doc = spaces.json()
    next(space for space in doc["spaces"] if space["id"] == "work")["place_id"] = "yard"
    assert client.put("/v1/me/spaces", headers={**OWNER, "If-Match": spaces.headers["ETag"]}, json=doc).status_code == 200
    reply = events(turn(client, {"prompt": "Summarise this place", "intent": "place", "place_id": "yard"}))
    assert reply[-1]["type"] == "done"
    assert reply[0]["references"] == [
        {"kind": "panel", "label": "Work · work", "href": "/spaces?show=work", "id": "work"},
        {"kind": "panel", "label": "Work · approvals", "href": "/spaces?show=work", "id": "approvals"},
        {"kind": "record", "label": "Yard equipment", "href": "/apps/notes", "id": records["yard"], "app_id": "notes"},
    ]
    context = model.calls[0][0][1]["content"]
    assert "Service yard" in context and "Yard equipment" in context
    assert all(text not in context for text in ("Other place", "Other equipment", "Private address text", "Private note body"))


def test_model_can_propose_but_an_owner_must_approve(legacy, executor):
    client, model = legacy
    model.frames = [[{"tool_calls": [{"function": {"name": "request_action", "arguments": {
        "type": "app.install", "app_id": "whoami", "reason": "The caller asked to install this app.",
    }}}]}], [{"content": "The approval is ready for review."}]]
    reply = events(turn(client, {"prompt": "Install Whoami", "allow_action_request": True}))
    assert [event["type"] for event in reply] == ["sources", "approval", "text", "done"]
    assert reply[1]["state"] == "awaiting_approval"
    assert [tool["function"]["name"] for tool in model.calls[0][1]] == ["request_action"]
    assert executor.calls == []
    url = f"/v1/actions/{reply[1]['action_id']}"
    action = client.get(url, headers=OWNER).json()
    assert action["requested_by"]["id"] == "agent:legacy"
    assert client.post(url + "/approve", headers=AGENT).status_code == 403
    assert executor.calls == []
    approved = client.post(url + "/approve", headers=OWNER, json={"plan_sha256": action["plan_sha256"]})
    assert approved.status_code == 200, approved.text
    assert executor.calls == [("app.install", "whoami")]


@pytest.mark.parametrize("body", [
    {"prompt": " "},
    {"prompt": "Night report", "intent": "overnight", "timezone": "Fake/Zone"},
    {"prompt": "Place report", "intent": "place"},
])
def test_invalid_turn_is_refused_before_model(legacy, body):
    client, model = legacy
    assert turn(client, body).status_code == 422
    assert model.calls == []
    assert client.get(RECORDS, headers=OWNER).json() == []


def test_overnight_matches_person_timezone_and_omits_sensitive_event_fields(legacy, clock):
    client, model = legacy
    audit = client.app.state.audit
    for hour, event in ((22, "app.unhealthy"), (23, "app.healthy")):
        clock.now = datetime(2026, 11, 10, hour, 0, tzinfo=UTC)
        audit.append(event, None, None, {"secret": "untrusted private payload"})
    clock.now = datetime(2026, 11, 11, 18, 0, tzinfo=UTC)
    reply = events(turn(client, {"prompt": "What happened overnight?", "timezone": "America/New_York"}))
    assert reply[0]["sources"] == ["feed"] and reply[-1]["type"] == "done"
    content = model.calls[0][0][1]["content"]
    assert "app.healthy" in content
    assert "app.unhealthy" not in content and "untrusted private payload" not in content


def test_agent_tools_are_offered_only_to_an_owner_who_opted_in_and_never_run_for_an_unknown_agent(legacy):
    client, model = legacy
    tools = client.app.state.legacy_agent_tools
    assert not tools.available()  # no joined agent on this hub: an honest empty state, no tools offered
    now = datetime.now(UTC)
    class Roster:
        def view(self, connection):
            return AgentDiscoveryView(connection=connection, agents=[AgentObservation(
                id="agent:cc", first_seen=now, last_seen=now, signal="heartbeat", state="joined", scopes=[],
                registration="0" * 64, credential_issued=True, tools_ready=True,
                prompt_subject="agents.prompt.cc.owner.one", trust="verified")])
    tools.discovery = Roster()
    assert tools.available()
    model.frames = [[{"content": "plain"}], [{"content": "owner"}], [{"content": "adult"}],
                    [{"tool_calls": [{"function": {"name": "prompt", "arguments": {"agent": "ghost", "text": "hello"}}}]}],
                    [{"content": "nobody answered"}]]
    assert events(turn(client, {"prompt": "plain"}, "k1"))[-1]["type"] == "done"
    assert events(turn(client, {"prompt": "owner", "allow_action_request": True}, "k2"))[-1]["type"] == "done"
    assert events(turn(client, {"prompt": "adult", "allow_action_request": True}, "k3", ADULT))[-1]["type"] == "done"
    names = [[tool["function"]["name"] for tool in tools] for _, tools in model.calls]
    assert names[0] == [] and names[2] == []
    assert set(names[1]) == {"request_action", "discover", "prompt", "wait", "cancel", "list", "answer_agent"}
    reply = events(turn(client, {"prompt": "ask the ghost", "allow_action_request": True}, "k4"))
    assert [event["type"] for event in reply] == ["sources", "text", "done"]
    result = model.calls[-1][0][-1]  # the tool reply the model saw: honest refusal, nothing was sent
    assert result["tool_name"] == "prompt" and "not joined" in json.loads(result["content"])["error"]

