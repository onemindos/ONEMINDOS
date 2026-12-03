# SPDX-License-Identifier: Apache-2.0
"""MH-11: agents_found in the node heartbeat, and the owner-approved agent.connect action."""

import json
import re
from pathlib import Path

from conftest import ADULT, AGENT, OWNER, action_body
from onemind_core.agent_connect import clean_found
from onemind_core.apimodels import HARNESSES
from test_identity import SoftAuthenticator, csrf, setup_owner
from test_identity_levels import AttestedAuthenticator, add_key, approve, file_action, lvc, root  # noqa: F401 (fixtures)

NODE = "box-1"


def beat(found, node=NODE):
    return json.dumps({"schema": "onemind.node.status/v1", "node_id": node, "hostname": "box", "role": "node",
                       "agents_found": found}).encode()


def test_harness_list_equals_the_go_probe_list():
    go = (Path(__file__).parents[2] / "internal/heartbeat/heartbeat.go").read_text()
    listed = re.search(r"AgentHarnesses = \[\]string\{([^}]*)\}", go).group(1)
    assert tuple(re.findall(r'"([a-z]+)"', listed)) == HARNESSES


def test_clean_found_keeps_known_names_once_and_drops_the_rest():
    assert clean_found("claude") == [] and clean_found(None) == []
    raw = [{"harness": "codex", "via": "login_shell"}, {"harness": "claude", "via": "path"},
           {"harness": "claude", "via": "login_shell"}, {"harness": "rm-rf", "via": "path"},
           {"harness": "pi", "via": "/home/alex/.nvm/bin"}, {"harness": "pi"}, "gemini", 7,
           {"harness": "grok", "via": "path", "path": "/home/alex/bin/grok"}]
    assert clean_found(raw) == [{"harness": "claude", "via": "path"}, {"harness": "codex", "via": "login_shell"},
                                {"harness": "grok", "via": "path"}]


def test_nodes_route_serves_agents_found_from_the_heartbeat(client):
    reg = client.app.state.registry
    assert reg.ingest(f"onemind.node.{NODE}.status", beat([{"harness": "hermes", "via": "path"},
                                                            {"harness": "evil", "via": "path"}]))
    node = client.get("/v1/nodes", headers=OWNER).json()[0]
    assert node["agents_found"] == [{"harness": "hermes", "via": "path"}]
    assert reg.ingest("onemind.node.box-2.status", json.dumps(
        {"schema": "onemind.node.status/v1", "node_id": "box-2"}).encode())
    other = [n for n in client.get("/v1/nodes", headers=OWNER).json() if n["node_id"] == "box-2"][0]
    assert not other.get("agents_found")


def test_connect_is_refused_unless_the_machine_reports_the_program(client, clock):
    params = {"node_id": NODE, "harness": "claude"}
    body = {**action_body(clock, type_="agent.connect", key="c1"), "params": params}
    assert client.post("/v1/actions", headers=OWNER, json=body).status_code == 409  # unknown machine
    client.app.state.registry.ingest(f"onemind.node.{NODE}.status", beat([{"harness": "codex", "via": "path"}]))
    assert client.post("/v1/actions", headers=OWNER, json=body).status_code == 409  # codex only
    assert client.post("/v1/actions", headers=OWNER, json={**body, "params": {**params, "harness": "nope"}}).status_code == 422
    assert client.post("/v1/actions", headers=OWNER, json={**body, "params": {**params, "path": "/x"}}).status_code == 422
    for who in (ADULT, AGENT):  # AI never starts it
        assert client.post("/v1/actions", headers=who, json={**body, "params": {**params, "harness": "codex"}}).status_code == 403


def test_connect_waits_for_the_owner_passkey_then_names_the_steps(lvc, root, clock):  # noqa: F811
    setup_owner(lvc)
    phone, bio = SoftAuthenticator(), AttestedAuthenticator(root)
    add_key(lvc, phone, "phone")
    add_key(lvc, bio, "proven")
    lvc.app.state.registry.ingest(f"onemind.node.{NODE}.status", beat([{"harness": "claude", "via": "login_shell"}]))
    aid = file_action(lvc, clock, "agent.connect", {"node_id": NODE, "harness": "claude"}, "connect")
    assert lvc.get(f"/v1/actions/{aid}", headers=csrf(lvc)).json()["state"] == "awaiting_approval"
    assert approve(lvc, aid, phone).status_code == 401  # a phone passkey without proof is not enough
    done = approve(lvc, aid, bio)
    assert done.status_code == 200 and done.json()["state"] == "succeeded"
    assert "onemind agent join --name claude" in json.dumps(done.json())
    audit = lvc.get("/v1/audit/events?limit=200", headers=csrf(lvc))
    assert audit.status_code == 200 and "agent.connect_approved" in audit.text
