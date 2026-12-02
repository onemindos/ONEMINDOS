# SPDX-License-Identifier: Apache-2.0
from conftest import GUEST, OWNER


def test_feed_filters_real_audit_facts_by_kind_place_and_node(client):
    gateway = client.app.state.gateway
    events = gateway.events
    events.publish_event("work", "example", {"place_id": "studio", "node_id": "edge_a"})
    events.publish_event("work", "example", {"place_id": "garage", "node_id": "edge_a"})
    events.publish_event("work", "example", {"place_id": "studio", "node_id": "edge_b"})
    events.publish_event("work", "other", {"place_id": "studio", "node_id": "edge_a"})
    path = "/v1/audit/events"
    query = {"event": "work.example", "place_id": "studio", "node_id": "edge_a"}
    result = client.get(path, headers=OWNER, params=query)
    assert result.status_code == 200
    assert len(result.json()) == 1
    assert result.json()[0]["data"]["payload"] == {"place_id": "studio", "node_id": "edge_a"}
    assert client.get(path, headers=GUEST, params=query).status_code == 403
    entries = client.get("/v1/builtin-apps", headers=OWNER).json()
    feed = next(row for row in entries if row["id"] == "feed")
    assert feed["route"] == "/feed" and "search_audit" in feed["mcp_tools"]
