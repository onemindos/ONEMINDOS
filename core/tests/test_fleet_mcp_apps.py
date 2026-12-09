# SPDX-License-Identifier: Apache-2.0
"""OneFleet (GET /v1/fleet) and OneMCP (/v1/mcp/*): the two signature apps of the founder app list, 2026-12-06.

Real gateway, real routes, real heartbeat registry, ledger and audit log. Machines report heartbeats the way
`onemindd` does; the agent talks to the real POST /mcp.
"""

from __future__ import annotations

import json
from datetime import timedelta

from conftest import ADULT, AGENT, GUEST, OWNER

OLD, NEW = "0.1.20261101000000", "0.1.20261118000000"
MCP_H = {**AGENT, "Accept": "application/json, text/event-stream", "MCP-Protocol-Version": "2025-06-18"}


def hb(node_id: str, version: str = OLD, available: str | None = None) -> dict:
    return {"schema": "onemind.node.status/v1", "node_id": node_id, "hostname": f"box-{node_id}", "role": "worker",
            "board": "x86_64-efi", "arch": "amd64",
            "update": {"channel": "stable", "current_version": version, "available_version": available,
                       "state": "idle", "last_check": None, "last_result": "nothing"}}


def report(client, node_id, **kw):
    assert client.app.state.registry.ingest(f"onemind.node.{node_id}.status", json.dumps(hb(node_id, **kw)).encode())


def rpc(client, method, params=None):
    return client.post("/mcp", headers=MCP_H, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}})


def tool_names(client):
    return [t["name"] for t in rpc(client, "tools/list").json()["result"]["tools"]]


# ---- OneFleet ---------------------------------------------------------------------------------------
def test_fleet_lists_every_machine_with_version_health_and_owner_actions(client, settings):
    report(client, "w1", available=NEW)
    report(client, "w2")
    view = client.get("/v1/fleet", headers=OWNER)
    assert view.status_code == 200, view.text
    body = view.json()
    members = {m["id"]: m for m in body["members"]}
    w1, w2 = members["node:w1"], members["node:w2"]
    assert w1["kind"] == "node" and w1["name"] == "box-w1" and w1["role"] == "worker"
    assert w1["health"] == "online" and w1["detail"] == "x86_64-efi · amd64"
    assert w1["os"] == {"version": OLD, "channel": "stable", "update_state": "idle", "available_version": NEW}
    # The update on offer is a request the owner approves, named exactly as POST /v1/actions takes it.
    assert w1["actions"] == [{"id": "os.update.install", "label": f"Update to {NEW}", "kind": "request",
                              "type": "os.update.install", "params": {"node_id": "w1", "version": NEW},
                              "method": None, "path": None, "body": None, "confirm": None}]
    assert w2["actions"] == []  # nothing on offer: nothing to do
    assert {"version": OLD, "count": 2} in body["versions"]
    assert body["counts"]["node"] == 2 and body["counts"]["online"] >= 2
    assert {"name": "rollouts", "state": "ok"} in body["sources"]
    # An agent and an adult read the same machines, with no actions: they ask through request_action / Approvals.
    for who in (ADULT, AGENT):
        other = {m["id"]: m for m in client.get("/v1/fleet", headers=who).json()["members"]}
        assert other["node:w1"]["os"] == w1["os"] and other["node:w1"]["actions"] == []
    assert client.get("/v1/fleet", headers=GUEST).status_code == 403
    assert client.get("/v1/fleet").status_code == 401


def test_fleet_shows_the_active_rollout_state_per_machine(client, clock):
    for n in ("w1", "w2"):
        report(client, n)
    r = client.post("/v1/actions", headers=OWNER, json={
        "type": "os.rollout.start", "params": {"version": NEW, "stages": [100]}, "idempotency_key": "roll-1",
        "expires_at": (clock.now + timedelta(minutes=10)).isoformat()})
    assert r.status_code == 201, r.text
    assert client.post(f"/v1/actions/{r.json()['id']}/approve", headers=OWNER).status_code == 200
    body = client.get("/v1/fleet", headers=OWNER).json()
    rid = body["active_rollout_id"]
    assert rid
    states = {m["id"]: m["rollout"] for m in body["members"] if m["id"] in ("node:w1", "node:w2")}
    assert all(s is not None and s["id"] == rid and s["version"] == NEW for s in states.values())


def test_fleet_vms_offer_the_machine_actions(client):
    from onemind_core.machines.store import MachineRow

    now = client.app.state.gateway.clock()
    client.app.state.machines.repo.add(MachineRow(name="web", node_id="hub", ram_mb=1024, cpus=1, disk_gb=10,
                                                  state="running", created_at=now, updated_at=now))
    vm = next(m for m in client.get("/v1/fleet", headers=OWNER).json()["members"] if m["id"] == "vm:web")
    assert vm["health"] == "online"
    assert [a["id"] for a in vm["actions"]] == ["machine.restart", "machine.stop", "machine.delete"]
    delete = vm["actions"][-1]
    assert delete["type"] == "machine.delete" and delete["confirm"] == "confirm"


def test_get_fleet_is_an_mcp_read_tool_with_the_rest_view_and_no_actions(client):
    report(client, "w1", available=NEW)
    assert "get_fleet" in tool_names(client)
    out = rpc(client, "tools/call", {"name": "get_fleet", "arguments": {}}).json()["result"]
    assert out["isError"] is False
    fleet = out["structuredContent"]
    assert fleet == client.get("/v1/fleet", headers=AGENT).json()
    assert all(m["actions"] == [] for m in fleet["members"])


# ---- OneMCP -------------------------------------------------------------------------------------------
def test_mcp_overview_shows_tools_agents_and_what_each_agent_sees(client):
    r = client.get("/v1/mcp/overview", headers=OWNER)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["server"]["endpoint"] == "/mcp" and "2025-06-18" in body["server"]["protocol_versions"]
    tools = {t["name"]: t for t in body["tools"]}
    assert tools["list_nodes"]["scope"] == "nodes:read" and tools["list_nodes"]["effect"] == "read"
    assert tools["request_action"]["effect"] == "write" and tools["request_action"]["enabled"] is True
    hermes = next(a for a in body["agents"] if a["id"] == "hermes")
    # The same tools POST /mcp lists for that agent: computed with the gateway's own checks.
    assert sorted(hermes["tools"]) == sorted(tool_names(client))
    for who in (ADULT, AGENT, GUEST):
        assert client.get("/v1/mcp/overview", headers=who).status_code == 403


def test_switching_a_tool_off_is_immediate_and_on_again_needs_approval(client, settings):
    assert "list_nodes" in tool_names(client)
    # Only the owner switches; an agent can never change its own grants.
    assert client.post("/v1/mcp/tools/list_nodes/disable", headers=AGENT).status_code == 403
    assert client.post("/v1/mcp/tools/no_such_tool/disable", headers=OWNER).status_code == 404
    off = client.post("/v1/mcp/tools/list_nodes/disable", headers=OWNER)
    assert off.status_code == 200 and off.json() == {"tool": "list_nodes", "enabled": False}
    assert "list_nodes" not in tool_names(client)
    refused = rpc(client, "tools/call", {"name": "list_nodes", "arguments": {}}).json()["result"]
    assert refused["isError"] is True and refused["structuredContent"]["error"] == "tool_disabled"
    assert '"mcp.tool.disabled"' in settings.audit_path.read_text()

    # On again: a request in Approvals. Nothing changes until the owner approves it.
    asked = client.post("/v1/mcp/tools/list_nodes/enable", headers={**OWNER, "Idempotency-Key": "on-1"})
    assert asked.status_code == 202, asked.text
    action = asked.json()
    assert action["type"] == "mcp.tool.enable" and action["state"] == "awaiting_approval"
    assert "list_nodes" not in tool_names(client)
    assert client.post(f"/v1/actions/{action['id']}/approve", headers=AGENT).status_code == 403
    done = client.post(f"/v1/actions/{action['id']}/approve", headers=OWNER)
    assert done.status_code == 200 and done.json()["state"] == "succeeded", done.text
    assert "list_nodes" in tool_names(client)
    # Asking to switch on a tool that is already on is refused.
    assert client.post("/v1/mcp/tools/list_nodes/enable", headers=OWNER).status_code == 409


def test_mcp_calls_are_audited_by_tool_and_outcome_never_arguments(client):
    assert rpc(client, "tools/call", {"name": "list_nodes", "arguments": {}}).status_code == 200
    rpc(client, "tools/call", {"name": "get_node", "arguments": {"node_id": "secret-arg-value"}})
    calls = client.get("/v1/mcp/calls", headers=OWNER)
    assert calls.status_code == 200, calls.text
    rows = calls.json()
    assert rows[0]["tool"] == "get_node" and rows[0]["agent"] == "hermes" and rows[0]["outcome"] in ("ok", "refused")
    assert rows[1] == {**rows[1], "tool": "list_nodes", "outcome": "ok", "event": "mcp.call"}
    assert "secret-arg-value" not in calls.text
    assert client.get("/v1/mcp/calls", headers=OWNER, params={"agent": "nobody"}).json() == []
    # One page at a time, newest first, with a Link to the next (contract §12.1).
    first = client.get("/v1/mcp/calls", headers=OWNER, params={"limit": 1})
    assert [r["tool"] for r in first.json()] == ["get_node"] and 'rel="next"' in first.headers["Link"]
    nxt = first.headers["Link"].split(">")[0].lstrip("<")
    assert [r["tool"] for r in client.get(nxt, headers=OWNER).json()][:1] == ["list_nodes"]
    assert client.get("/v1/mcp/calls", headers=AGENT).status_code == 403
