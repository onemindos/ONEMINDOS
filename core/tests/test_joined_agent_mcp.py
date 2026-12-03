# SPDX-License-Identifier: Apache-2.0
"""Resource grant enforcement through the mounted MCP route."""

import json
from dataclasses import replace

import pytest

from conftest import OWNER
from onemind_core.agent_access import JoinedAgent
from onemind_core.mcp import tools
from test_mcp import rpc

PID = "agent:scoped-fixture"
SCOPES = frozenset({"apps:read", "instance:read", "nodes:read", "actions:read:own", "audit:read:own",
                    "actions:request:app.install", "builtin-records:read", "actions:request:builtin_record.change"})
HEADER = {"Authorization": "Bearer fixture-joined-agent"}


@pytest.fixture
def grant(client):
    current = [JoinedAgent(PID, "agent", "agent", scopes=SCOPES)]
    client.app.state.gateway.authenticators.insert(0, lambda _, token: current[0] if token == "fixture-joined-agent" else None)

    def set_grant(**changes):
        current[0] = replace(current[0], **changes)

    return set_grant


def invoke(client, method, params=None):
    response = rpc(client, method, params, headers=HEADER)
    assert response.status_code == 200, response.text
    return response.json()


def call(client, name, **arguments):
    return invoke(client, "tools/call", {"name": name, "arguments": arguments})["result"]["structuredContent"]


def test_app_scope_filters_catalogues_and_own_market_actions(client, grant, monkeypatch):
    hidden = call(client, "request_action", type="app.install", app_id="uptime-kuma")["action_id"]
    grant(apps=frozenset({"whoami"}))
    monkeypatch.setattr(tools, "APPS_PAGE", 1)
    available = {t["name"] for t in invoke(client, "tools/list")["result"]["tools"]}
    assert available == {"get_app", "list_apps", "get_action", "list_actions", "request_action"}
    listing = call(client, "list_apps")
    assert [row["id"] for row in listing["apps"]] == ["whoami"] and "next_cursor" not in listing
    assert call(client, "get_app", app_id="uptime-kuma")["error"] == "not_found"
    assert call(client, "request_action", type="app.install", app_id="uptime-kuma")["error"] == "permission_denied"
    assert call(client, "list_nodes")["error"] == "permission_denied"

    catalogue = invoke(client, "resources/read", {"uri": "onemind://catalog"})["result"]["contents"][0]["text"]
    assert [row["id"] for row in json.loads(catalogue)["apps"]] == ["whoami"]
    assert "error" in invoke(client, "resources/read", {"uri": "onemind://catalog/uptime-kuma"})
    resources = invoke(client, "resources/list")["result"]["resources"]
    assert [r["uri"] for r in resources] == ["onemind://catalog"]
    assert "error" in invoke(client, "resources/read", {"uri": "onemind://nodes"})

    allowed = call(client, "request_action", type="app.install", app_id="whoami")
    assert allowed["state"] == "awaiting_approval"
    assert [a["id"] for a in call(client, "list_actions")["actions"]] == [allowed["action_id"]]
    assert call(client, "get_action", action_id=hidden)["error"] == "not_found"
    assert "error" in invoke(client, "resources/read", {"uri": f"onemind://actions/{hidden}"})


def test_record_scope_filters_by_app_and_place_before_paging_and_proposals(client, grant):
    grant(apps=frozenset({"notes"}), places=frozenset({"yard"}))
    url = "/v1/builtin-apps/notes/records"
    attrs = {"kind": "note", "title": "Equipment", "place_id": "other", "shared_agents": [PID]}
    saved = []
    for index in range(22):
        response = client.post(url, headers={**OWNER, "Idempotency-Key": f"note-{index}"}, json=attrs)
        assert response.status_code == 201, response.text
        saved.append(response.json()["id"])
    # The only visible note comes after the first full page of hidden notes in store order.
    visible, hidden = max(saved), min(saved)
    assert client.put(f"{url}/{visible}", headers=OWNER, json={**attrs, "version": 1, "place_id": "yard"}).status_code == 200
    names = {tool["name"] for tool in invoke(client, "tools/list")["result"]["tools"]}
    assert names == {"list_notes_records", "get_notes_records", "request_notes_records"}
    page = call(client, "list_notes_records")
    assert [record["id"] for record in page["items"]] == [visible] and page["after"] is None
    assert call(client, "get_notes_records", id=visible)["place_id"] == "yard"
    assert call(client, "get_notes_records", id=hidden)["error"] == "not_found"
    assert call(client, "get_legacy_records", id=hidden)["error"] == "permission_denied"
    assert call(client, "request_notes_records", change="delete", record_id=hidden, version=1)["error"] == "not_found"
    draft = {"kind": "note", "title": "Proposal", "place_id": "other"}
    assert call(client, "request_notes_records", change="update", record_id=visible,
                record={**draft, "version": 2})["error"] == "permission_denied"
    assert call(client, "request_notes_records", change="create", record=draft)["error"] == "permission_denied"
    assert call(client, "request_notes_records", change="create", record={**draft, "place_id": "yard"})["state"] == "awaiting_approval"

    grant(places=frozenset())
    assert invoke(client, "tools/list")["result"]["tools"] == []
