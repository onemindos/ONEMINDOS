# SPDX-License-Identifier: Apache-2.0
from dataclasses import replace
import asyncio
import json
import shutil
import time

import pytest

from conftest import ADULT, AGENT, OWNER, action_body, make_client
from onemind_core.agent_discovery import AgentJoinRow, MAX_OBSERVATIONS, MAX_SIGNAL_BYTES, OBSERVATION_TTL
from onemind_core.bus import SeedClient
from onemind_core.natsconf import AgentUser, ServiceKey, new_user_key, render_accounts
from onemind_core.netconf import FabricSettings
from test_identity import SoftAuthenticator, csrf, setup_owner
from test_identity_levels import AttestedAuthenticator, add_key, approve, file_action, grant, lvc, root  # noqa: F401 (fixtures)
from test_jetstream_core import Server

PATH = "/v1/agents/discovered"
PID = "agent:fixture-legacy"
KEY = f"/v1/agents/{PID}/nats-key"
HB = "agents.hb.fixture-legacy.fixture-owner.fixture-session"
STATUS = "agents.status.fixture-legacy.fixture-owner.fixture-session"
TOKEN = {"name": "Fixture Legacy", "principal": {"kind": "agent", "id": PID}}


def test_discovery_uses_registered_subjects_and_actual_grants(client, clock):
    assert client.get(PATH).status_code == 401
    for who in (ADULT, AGENT):
        assert client.get(PATH, headers=who).status_code == 403
    assert client.get(PATH, headers=OWNER).json() == {"connection": "off", "agents": []}
    assert client.put(KEY, headers=OWNER, json={"nkey": new_user_key()[1]}).status_code == 200
    discovery = client.app.state.agent_discovery
    discovery.ingest(STATUS, b"", reply="_INBOX_fixture.query")
    discovery.ingest("agents.hb.unknown.fixture-owner.fixture-session", b"{}")
    discovery.ingest("agents.hb.fixture-legacy.fixture-owner.fixture-session.extra", b"{}")
    discovery.ingest(HB, b"x" * (MAX_SIGNAL_BYTES + 1))
    assert client.get(PATH, headers=OWNER).json()["agents"] == []

    discovery.ingest(HB, b'{"agent":"forged", "scopes":["*"]}')
    clock.advance(1)
    discovery.ingest(STATUS, b'{"status":"ready"}')
    pending = client.get(PATH, headers=OWNER).json()["agents"]
    assert len(pending) == 1
    assert pending[0]["id"] == PID and pending[0]["signal"] == "status"
    assert pending[0]["state"] == "asks_to_join" and pending[0]["scopes"] == []
    assert pending[0]["last_seen"] > pending[0]["first_seen"]

    denied = client.post("/v1/tokens", headers=OWNER, json={**TOKEN, "scopes": ["nodes:read"]})
    assert denied.status_code == 409 and denied.json()["reason"] == "agent_join_required"
    response = client.get(PATH, headers=OWNER)
    assert response.json()["agents"] == pending
    assert "fixture-owner" not in response.text and "fixture-session" not in response.text
    assert client.delete(KEY, headers=OWNER).status_code == 200
    assert client.get(PATH, headers=OWNER).json()["agents"] == []


def test_existing_enrolled_agents_keep_their_grants(client):
    token = client.post("/v1/tokens", headers=OWNER, json={**TOKEN, "scopes": ["nodes:read"]})
    assert token.status_code == 201
    assert client.put(KEY, headers=OWNER, json={"nkey": new_user_key()[1]}).status_code == 200
    client.app.state.agent_discovery.ingest(HB, b"{}")
    response = client.get(PATH, headers=OWNER)
    agent = response.json()["agents"][0]
    assert (agent["state"], agent["scopes"], agent["credential_issued"]) == ("joined", ["nodes:read"], True)
    assert token.json()["one_time"]["token"] not in response.text


def test_join_requires_a_proven_owner_approval_and_limits_new_credentials(lvc, root, clock):  # noqa: F811
    setup_owner(lvc)
    phone, bio = SoftAuthenticator(), AttestedAuthenticator(root)
    add_key(lvc, phone, "phone")
    add_key(lvc, bio, "proven")
    public_key = new_user_key()[1]
    # Registering a key gives the agent the bus: a body-bound L2 step-up (#1322 review).
    assert lvc.put(KEY, headers=csrf(lvc), json={"nkey": public_key}).status_code == 401
    g = grant(lvc, bio, "agents.nats_key.set", PID, {"nkey": public_key})
    assert lvc.put(KEY, headers={**csrf(lvc), "OneMind-Step-Up": g}, json={"nkey": public_key}).status_code == 200
    discovery = lvc.app.state.agent_discovery
    discovery.ingest(HB, b"{}")
    params = {"agent_id": PID, "registration": discovery.view("live").agents[0].registration,
              "scopes": ["nodes:read", "instance:read", "nodes:read"]}
    bad = lvc.post("/v1/actions", headers=csrf(lvc), json={**action_body(clock, type_="agent.join", key="wide"),
                   "params": {**params, "scopes": ["actions:approve"]}})
    assert bad.status_code == 422
    denied = lvc.post("/v1/actions", headers=AGENT, json={**action_body(clock, type_="agent.join", key="agent"), "params": params})
    assert denied.status_code == 403
    action_id = file_action(lvc, clock, "agent.join", params, "join")
    duplicate = file_action(lvc, clock, "agent.join", params, "duplicate")
    assert approve(lvc, action_id, phone).status_code == 401
    assert lvc.post("/v1/tokens", headers=csrf(lvc), json=TOKEN).status_code == 409
    approved = approve(lvc, action_id, bio)
    assert approved.status_code == 200 and approved.json()["state"] == "succeeded"
    assert approved.json()["params"]["scopes"] == ["instance:read", "nodes:read"]
    assert "one_time" not in approved.json() and approve(lvc, duplicate, bio).status_code == 409
    joined = discovery.view("live").agents[0]
    assert joined.state == "joined" and not joined.credential_issued
    wide = lvc.post("/v1/tokens", headers=csrf(lvc), json={**TOKEN, "scopes": ["apps:read"]})
    assert wide.status_code == 403 and wide.json()["reason"] == "exceeds_agent_join"
    token = lvc.post("/v1/tokens", headers=csrf(lvc), json=TOKEN)
    assert token.status_code == 201 and token.json()["scopes"] == joined.scopes
    assert discovery.view("live").agents[0].credential_issued
    first_registration = joined.registration
    assert lvc.put(KEY, headers=csrf(lvc), json={"nkey": public_key}).status_code == 200
    assert discovery.view("live").agents[0].registration == first_registration
    bearer = {"Authorization": f"Bearer {token.json()['one_time']['token']}"}
    assert lvc.get("/v1/nodes", headers=bearer).status_code == 200

    clock.advance(1)
    replacement = new_user_key()[1]
    assert lvc.put(KEY, headers=csrf(lvc), json={"nkey": replacement}).status_code == 401
    g = grant(lvc, bio, "agents.nats_key.set", PID, {"nkey": replacement})
    assert lvc.put(KEY, headers={**csrf(lvc), "OneMind-Step-Up": g}, json={"nkey": replacement}).status_code == 200
    assert discovery.view("live").agents == []
    assert lvc.get("/v1/nodes", headers=bearer).status_code == 401
    discovery.ingest(HB, b"{}")
    assert discovery.view("live").agents[0].state == "asks_to_join"
    assert lvc.post("/v1/tokens", headers=csrf(lvc), json=TOKEN).status_code == 409


def test_registry_expires_and_caps_observations(client, clock):
    assert client.put(KEY, headers=OWNER, json={"nkey": new_user_key()[1]}).status_code == 200
    discovery = client.app.state.agent_discovery
    discovery.ingest(HB, b"{}")
    assert discovery.view("disconnected").agents
    clock.advance(OBSERVATION_TTL.total_seconds() + 1)
    assert discovery.view("disconnected").agents == []
    discovery.ingest(HB, b"{}")
    for i in range(MAX_OBSERVATIONS):
        discovery.ingest(f"agents.hb.unregistered-{i}.fixture-owner.fixture-session", b"{}")
    assert discovery.view("live").agents == []  # the oldest observation was evicted


@pytest.mark.skipif(shutil.which("nats-server") is None, reason="needs nats-server")
def test_registered_agent_signal_crosses_real_nats_account_import(settings, clock, tmp_path):
    gw_seed, gw_public = new_user_key()
    agent_seed, agent_public = new_user_key()
    gateway_key, agent_key = tmp_path / "gateway.nk", tmp_path / "agent.nk"
    gateway_key.write_text(gw_seed)
    agent_key.write_text(agent_seed)
    server = Server(tmp_path, 0)
    server.conf.write_text(f'listen: "127.0.0.1:{server.port}"\n' + render_accounts(
        [], [ServiceKey("gateway", gw_public)], agents=[AgentUser("fixture-legacy", agent_public, admitted=False)]))
    fabric = replace(settings.section(FabricSettings), nats_nkey_seed=gateway_key)
    settings = replace(settings, sections={**settings.sections, "fabric": fabric})

    async def agent_rpc(method, args=None):
        agent = SeedClient()
        await agent.connect(server.url, nkeys_seed=str(agent_key), inbox_prefix=b"_INBOX_fixture-legacy")
        try:
            await agent.publish(HB, b"{}")
            payload = json.dumps({"jsonrpc": "2.0", "id": 7, "method": method, "params": args or {}}).encode()
            reply = await agent.request("onemind.request.agent.fixture-legacy.mcp", payload, timeout=3)
            return json.loads(reply.data)
        finally:
            await agent.close()

    try:
        server.start()
        with make_client(settings, clock, nats_url=server.url) as client:
            assert client.put(KEY, headers=OWNER, json={"nkey": agent_public}).status_code == 200
            for _ in range(60):
                if client.get(PATH, headers=OWNER).json()["connection"] == "live":
                    break
                time.sleep(0.05)
            else:
                pytest.fail("gateway never connected to NATS")
            pending = asyncio.run(agent_rpc("tools/list"))
            assert pending["error"]["code"] == -32003
            for _ in range(60):
                view = client.get(PATH, headers=OWNER).json()
                if view["agents"]:
                    assert view["agents"][0]["id"] == PID and view["agents"][0]["signal"] == "heartbeat"
                    break
                time.sleep(0.05)
            else:
                pytest.fail("gateway did not observe the registered heartbeat")
            discovery_row = view["agents"][0]
            with client.app.state.gateway.db.session.begin() as session:
                session.add(AgentJoinRow(principal_id=PID, registration=discovery_row["registration"],
                                         scopes=["nodes:read"]))
            reply = asyncio.run(agent_rpc("tools/list"))
            names = {row["name"] for row in reply["result"]["tools"]}
            assert "list_nodes" in names and "list_apps" not in names and "request_action" not in names
            refused = asyncio.run(agent_rpc("tools/call", {"name": "list_apps"}))
            assert refused["result"]["isError"]
            assert client.delete(KEY, headers=OWNER).status_code == 200
            assert asyncio.run(agent_rpc("tools/list"))["error"]["code"] == -32003

    finally:
        server.stop()


def test_joined_http_credential_cannot_bypass_place_scope(client):
    assert client.put(KEY, headers=OWNER, json={"nkey": new_user_key()[1]}).status_code == 200
    discovery = client.app.state.agent_discovery
    discovery.ingest(HB, b"{}")
    grant = discovery.view("live").agents[0]
    with client.app.state.gateway.db.session.begin() as session:
        session.add(AgentJoinRow(principal_id=PID, registration=grant.registration,
                                 scopes=["nodes:read", "builtin-records:read"], apps=["notes"], places=["yard"]))
    issued = client.post("/v1/tokens", headers=OWNER, json=TOKEN)
    assert issued.status_code == 201, issued.text
    bearer = {"Authorization": f"Bearer {issued.json()['one_time']['token']}"}
    assert client.get("/v1/nodes", headers=bearer).status_code == 403
    tools = client.post("/mcp", headers=bearer, json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert tools.status_code == 200, tools.text
    assert {tool["name"] for tool in tools.json()["result"]["tools"]} == {"list_notes_records", "get_notes_records"}
