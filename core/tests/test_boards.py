# SPDX-License-Identifier: Apache-2.0
import json

import pytest

from conftest import OWNER, make_client
from test_builtin_apps import credentials, mcp

BOARDS = "/v1/builtin-apps/boards/records"
ELEMENT = {"id": "label", "type": "text", "x": -42, "y": 20, "width": 200, "height": 30,
           "angle": 0, "text": "Workshop shelving"}
SCENE = {"type": "excalidraw", "version": 2, "source": "OneMind Boards",
         "elements": [ELEMENT], "files": {}, "appState": {"viewBackgroundColor": "#ffffff"}}


def test_boards_records_preserve_versions_permissions_search_and_event_ids(settings, clock, tmp_path):
    tokens, (adult, agent, _) = credentials(tmp_path)
    with make_client(settings, clock, tokens_file=tokens) as client:
        events = []
        client.app.state.gateway.events.publish = lambda subject, data: events.append((subject, json.loads(data)["data"]))
        headers = {**OWNER, "Idempotency-Key": "workshop-board"}
        fields = {"kind": "board", "title": "Planning", "body": json.dumps(SCENE)}
        response = client.post(BOARDS, headers=headers, json=fields)
        assert response.status_code == 201, response.text
        record = response.json()
        assert json.loads(record["body"]) == SCENE
        path = BOARDS + "/" + record["id"]
        assert client.get(path, headers=adult).status_code == 404
        assert client.get("/v1/search", params={"q": "shelving"}, headers=adult).json() == []
        assert client.get("/v1/search", params={"q": "shelving"}, headers=OWNER).json()[0]["id"] == record["id"]
        change = {**fields, "version": 1, "shared_roles": ["adult"], "shared_agents": ["record-reader"]}
        edited = client.put(path, headers=OWNER, json=change)
        assert edited.status_code == 200, edited.text
        assert client.put(path, headers=OWNER, json=change).status_code == 409
        assert client.get(path, headers=adult).json()["version"] == 2
        assert [r["version"] for r in client.get(path + "/history", headers=OWNER).json()] == [1, 2]
        available = {tool["name"] for tool in mcp(client, agent, "tools/list")["tools"]}
        assert "list_boards_records" in available
        assert "request_boards_records" in available
        result = mcp(client, agent, "tools/call", name="get_boards_records", arguments={"id": record["id"]})
        assert result["structuredContent"]["title"] == "Planning"
        assert events == [
            ("onemind.event.boards.created", {"record_id": record["id"], "version": 1}),
            ("onemind.event.boards.updated", {"record_id": record["id"], "version": 2}),
        ]


@pytest.mark.parametrize("overrides", [
    {"type": "other"},
    {"files": {"file": {"dataURL": "data:image/png;base64,AAAA"}}},
    {"elements": [{**ELEMENT, "type": "iframe"}]},
    {"elements": [{**ELEMENT, "link": "https://example.invalid"}]},
    {"appState": {"viewBackgroundColor": "url(https://example.invalid)"}},
    {"elements": [{**ELEMENT, "angle": float("nan")}]},
])
def test_boards_refuse_nonportable_elements_and_values(client, overrides):
    response = client.post(BOARDS, headers={**OWNER, "Idempotency-Key": "reject-board"},
                           json={"kind": "board", "title": "Planning", "body": json.dumps({**SCENE, **overrides})})
    assert response.status_code == 422, response.text
    assert client.get(BOARDS, headers=OWNER).json() == []
