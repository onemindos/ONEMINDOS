# SPDX-License-Identifier: Apache-2.0
from dataclasses import replace
import asyncio
import base64
import hashlib
import json
import shutil
import time

import pytest

from conftest import ADULT, AGENT, OWNER, action_body, make_client
from sqlalchemy import text

from onemind_core.agent_discovery import (AgentJoinRow, MAX_OBSERVATIONS, MAX_SIGNAL_BYTES, OBSERVATION_TTL,
                                          active_join, registration)
from onemind_core import bus as bus_module
from onemind_core.agent_identity import SENDER_HEADER, id_input, sender_header
from onemind_core.agent_principals import SCHEMA
from onemind_core.agents_nats import AgentNatsKeyRow, agent_users
from onemind_core.ledger import iso, make_engine
from onemind_core.store import Database, migrate
from onemind_core.bus import SeedClient
from onemind_core.natsconf import AgentBinding, AgentUser, ServiceKey, load_seed, new_user_key, render_accounts
from onemind_core.netconf import FabricSettings
from test_agent_identity import (VECTOR_HB, VECTOR_HB_HEADER, VECTOR_HB_SUBJECT, VECTOR_ID, VECTOR_ID_PROMPT,
                                 VECTOR_TS, VECTOR_USER, info)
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
    # MH-3: a subject no registered key can publish never takes a slot, so it cannot evict a real agent.
    for i in range(MAX_OBSERVATIONS):
        discovery.ingest(f"agents.hb.unregistered-{i}.fixture-owner.fixture-session", b"{}")
    assert [agent.id for agent in discovery.view("live").agents] == [PID]
    gw = client.app.state.gateway
    with gw.db.session.begin() as session:
        for i in range(MAX_OBSERVATIONS):
            session.add(AgentNatsKeyRow(principal_id=f"agent:filler-{i}", nkey=new_user_key()[1],
                                        added_by="fixture", added_at=gw.clock()))
    for i in range(MAX_OBSERVATIONS):
        discovery.ingest(f"agents.hb.filler-{i}.fixture-owner.fixture-session", b"{}")
    seen = [agent.id for agent in discovery.view("live").agents]
    assert len(seen) == MAX_OBSERVATIONS and PID not in seen  # the oldest observation was evicted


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


# ---- MH-3: discovery by key registration, not by the third subject token --------------------------
MAC = {"harness": "cc", "owner": "zeus", "instance": "mac"}


def test_bound_agents_are_found_by_their_key_not_the_third_token(client, clock):
    for pid, binding in (("agent:cc-mac", MAC), ("agent:cc-laptop", {**MAC, "instance": "laptop"}),
                         ("agent:hermes-box", {"harness": "hermes", "owner": "zeus", "instance": "*"})):
        r = client.put(f"/v1/agents/{pid}/nats-key", headers=OWNER, json={"nkey": new_user_key()[1], "binding": binding})
        assert r.status_code == 200, r.text
    discovery = client.app.state.agent_discovery
    for subject in ("agents.hb.cc-mac.zeus.mac",       # its principal token is not its subject any more
                    "agents.hb.cc.zeus.studio",         # no key holds this instance
                    "agents.hb.cc.ann.mac",             # nor this owner
                    "agents.hb.hermes.ann.chat-1"):
        discovery.ingest(subject, b"{}")
    assert discovery.view("live").agents == []

    discovery.ingest("agents.hb.cc.zeus.mac", b"{}")
    discovery.ingest("agents.hb.hermes.zeus.chat-1", b"{}")
    clock.advance(1)
    discovery.ingest("agents.status.cc.zeus.laptop", b"{}")
    discovery.ingest("agents.hb.hermes.zeus.chat-2", b"{}")  # one key, many sessions: one agent
    agents = {a.id: a for a in discovery.view("live").agents}
    assert sorted(agents) == ["agent:cc-laptop", "agent:cc-mac", "agent:hermes-box"]
    assert agents["agent:cc-mac"].binding.model_dump() == MAC and agents["agent:cc-mac"].signal == "heartbeat"
    assert agents["agent:cc-laptop"].signal == "status"
    assert agents["agent:hermes-box"].binding.instance == "*"
    assert agents["agent:hermes-box"].last_seen > agents["agent:hermes-box"].first_seen
    assert all(a.state == "asks_to_join" for a in agents.values())

    # The registration covers the binding, so an approval names exactly these subjects.
    with client.app.state.gateway.db.session() as session:
        row = session.get(AgentNatsKeyRow, "agent:cc-mac")
        unbound = hashlib.sha256(f"{row.nkey}\n{iso(row.added_at)}".encode()).hexdigest()
    assert agents["agent:cc-mac"].registration == registration(row) != unbound
    with client.app.state.gateway.db.session.begin() as session:
        session.add(AgentJoinRow(principal_id="agent:cc-mac", registration=agents["agent:cc-mac"].registration,
                                 scopes=["nodes:read"]))
    states = {a.id: a.state for a in discovery.view("live").agents}
    assert states == {"agent:cc-mac": "joined", "agent:cc-laptop": "asks_to_join", "agent:hermes-box": "asks_to_join"}
    users = {u.principal_id: u for u in agent_users(client.app.state.gateway.db)}
    assert users["agent:cc-mac"].admitted and not users["agent:cc-laptop"].admitted
    assert users["agent:cc-laptop"].permissions().startswith(
        'permissions: {publish: {allow: ["agents.status.cc.zeus.laptop", "agents.hb.cc.zeus.laptop", '
        '"onemind.request.agent.cc-laptop.mcp"]}')


def test_pre_mh3_grants_keep_working_after_the_upgrade(tmp_path):
    """A box approved an agent before MH-3: after the schema upgrade its key reads as unbound, its
    approval hash is unchanged, and the broker keeps agents.*.<token>.*.* for it."""
    engine = make_engine("sqlite:///" + str(tmp_path / "agents-v2.db"))
    nkey = new_user_key()[1]
    try:
        with engine.begin() as conn:
            conn.execute(text("CREATE TABLE schema_versions (feature VARCHAR(40) PRIMARY KEY, "
                              "version INTEGER NOT NULL, updated_at DATETIME NOT NULL)"))
            conn.execute(text("INSERT INTO schema_versions VALUES ('agents', 2, CURRENT_TIMESTAMP)"))
            conn.execute(text("CREATE TABLE agents_nats_keys (principal_id VARCHAR(80) PRIMARY KEY, "
                              "nkey VARCHAR(56) NOT NULL, added_by VARCHAR(100) NOT NULL, added_at DATETIME NOT NULL)"))
            conn.execute(text("INSERT INTO agents_nats_keys VALUES ('agent:aaa', :nkey, 'usr_owner', '2026-11-01 10:00:00')"),
                         {"nkey": nkey})
        assert migrate(engine, schemas=[SCHEMA])["agents"] == SCHEMA.head == 3
        db = Database(engine)
        with db.session() as session:
            row = session.get(AgentNatsKeyRow, "agent:aaa")
            assert (row.harness, row.owner_label, row.instance) == (None, None, None)
            old_hash = hashlib.sha256(f"{nkey}\n{iso(row.added_at)}".encode()).hexdigest()
        assert registration(row) == old_hash
        with db.session.begin() as session:  # the approval as the pre-MH-3 gateway wrote it
            session.add(AgentJoinRow(principal_id="agent:aaa", registration=old_hash, scopes=["nodes:read"]))
        assert active_join(db, "agent:aaa").scopes == ["nodes:read"]
        [user] = agent_users(db)
        assert user.admitted and user.binding is None
        assert user.subjects() == ["agents.prompt.aaa.*.*", "agents.status.aaa.*.*", "agents.hb.aaa.*.*", "_INBOX_aaa.>"]
        assert migrate(engine, schemas=[SCHEMA])["agents"] == 3
    finally:
        engine.dispose()


# ---- MH-4: §13 verification of heartbeats and registrations ---------------------------------------
DEMO = {"harness": "demo-agent", "owner": "alice", "instance": "example"}  # the upstream vectors' subjects


def test_signed_heartbeats_read_verified_and_forgeries_or_replays_are_discarded(client, clock, tmp_path):
    clock.now = VECTOR_TS
    r = client.put("/v1/agents/agent:demo/nats-key", headers=OWNER, json={"nkey": VECTOR_USER, "binding": DEMO})
    assert r.status_code == 200, r.text
    discovery = client.app.state.agent_discovery
    discovery.ingest(VECTOR_HB_SUBJECT, VECTOR_HB)  # unsigned: the subject alone is a claim at the gateway
    [unsigned] = discovery.view("live").agents
    assert unsigned.trust == "claimed"

    fields = json.loads(VECTOR_HB_HEADER)
    other_seed, other_public = new_user_key()
    (tmp_path / "other.nk").write_text(other_seed)
    _, other_sign = load_seed(tmp_path / "other.nk")
    clock.advance(1)
    for header in (json.dumps({**fields, "sig": "A" + fields["sig"][1:]}),  # forged signature
                   sender_header(other_sign, other_public, "AGENTS", VECTOR_HB_SUBJECT, VECTOR_HB, clock()),  # other key
                   json.dumps({**fields, "sub": "agents.hb.demo-agent.alice.other"}),  # signed for another subject
                   "{not json"):
        discovery.ingest(VECTOR_HB_SUBJECT, VECTOR_HB, headers={SENDER_HEADER: header})
    assert discovery.view("live").agents == [unsigned]  # discarded: not verified, not even a newer signal

    discovery.ingest(VECTOR_HB_SUBJECT, VECTOR_HB, headers={SENDER_HEADER: VECTOR_HB_HEADER})
    [verified] = discovery.view("live").agents
    assert verified.trust == "verified" and verified.last_seen > unsigned.last_seen
    assert client.get(PATH, headers=OWNER).json()["agents"][0]["trust"] == "verified"
    clock.advance(1)
    discovery.ingest(VECTOR_HB_SUBJECT, VECTOR_HB, headers={SENDER_HEADER: VECTOR_HB_HEADER})  # replayed
    assert discovery.view("live").agents == [verified]
    discovery.ingest(VECTOR_HB_SUBJECT, b'{"agent":"demo-agent"}', headers={SENDER_HEADER: VECTOR_HB_HEADER})
    assert discovery.view("live").agents == [verified]  # the signature does not cover another payload
    discovery.ingest(VECTOR_HB_SUBJECT, VECTOR_HB)
    assert discovery.view("live").agents[0].trust == "claimed"  # the latest signal decides; a claim is no proof


def test_registration_counts_only_with_a_valid_id_sig_from_the_registered_key(client, clock):
    laptop, key = {"harness": "cc", "owner": "alice", "instance": "laptop"}, "/v1/agents/agent:cc-laptop/nats-key"
    assert client.put(key, headers=OWNER, json={"nkey": new_user_key()[1], "binding": laptop}).status_code == 200
    discovery = client.app.state.agent_discovery
    discovery.ingest("agents.hb.cc.alice.laptop", b"{}")
    valid = json.dumps(info(VECTOR_ID)).encode()
    discovery.ingest_registration(valid)  # a good id_sig, but by a key that does not own this subject
    assert discovery.view("live").agents[0].prompt_subject is None

    clock.advance(1)
    assert client.put(key, headers=OWNER, json={"nkey": VECTOR_USER, "binding": laptop}).status_code == 200
    discovery.ingest("agents.hb.cc.alice.laptop", b"{}")
    for claim in (info({**VECTOR_ID, "owner": "mallory"}), info({k: v for k, v in VECTOR_ID.items() if k != "id_sig"}),
                  info(VECTOR_ID, prompt="agents.prompt.cc.alice.mac")):
        discovery.ingest_registration(json.dumps(claim).encode())
    for junk in (b"not json", b"[" * 60000, b"x" * (MAX_SIGNAL_BYTES + 1)):
        discovery.ingest_registration(junk)
    assert discovery.view("live").agents[0].prompt_subject is None

    discovery.ingest_registration(valid)
    [agent] = discovery.view("live").agents
    assert agent.prompt_subject == VECTOR_ID_PROMPT and agent.trust == "claimed"  # its heartbeats are still unsigned
    clock.advance(OBSERVATION_TTL.total_seconds() + 1)
    discovery.ingest("agents.hb.cc.alice.laptop", b"{}")
    assert discovery.view("live").agents[0].prompt_subject is None  # an old registration is not kept as current


@pytest.mark.skipif(shutil.which("nats-server") is None, reason="needs nats-server")
def test_gateway_verifies_a_signed_agent_over_real_nats(settings, clock, tmp_path, monkeypatch):
    monkeypatch.setattr(bus_module, "REGISTRATION_SWEEP_S", 0.2)
    gw_seed, gw_public = new_user_key()
    agent_seed, agent_public = new_user_key()
    (tmp_path / "gateway.nk").write_text(gw_seed)
    (tmp_path / "agent.nk").write_text(agent_seed)
    _, sign = load_seed(tmp_path / "agent.nk")
    mac, hb, prompt = AgentBinding("cc", "zeus", "mac"), "agents.hb.cc.zeus.mac", "agents.prompt.cc.zeus.mac"
    server = Server(tmp_path, 0)
    server.conf.write_text(f'listen: "127.0.0.1:{server.port}"\n' + render_accounts(
        [], [ServiceKey("gateway", gw_public)], agents=[AgentUser("cc-mac", agent_public, binding=mac)]))
    fabric = replace(settings.section(FabricSettings), nats_nkey_seed=tmp_path / "gateway.nk")
    settings = replace(settings, sections={**settings.sections, "fabric": fabric})
    meta = {"agent": "claude-code", "owner": "zeus", "user_nkey": agent_public, "account": "AGENTS",
            "id_sig": base64.urlsafe_b64encode(sign(id_input(agent_public, "AGENTS", "claude-code", "zeus", prompt)))
            .rstrip(b"=").decode()}

    async def run_agent(client):
        agent = SeedClient()
        await agent.connect(server.url, nkeys_seed=str(tmp_path / "agent.nk"), inbox_prefix=b"_INBOX_cc-mac")
        record = json.dumps(info(meta, prompt=prompt)).encode()

        async def answer(msg):
            await msg.respond(record)

        try:
            await agent.subscribe("$SRV.INFO.agents", cb=answer)
            for _ in range(100):
                payload = json.dumps({"agent": "claude-code", "owner": "zeus", "ts": clock().isoformat()}).encode()
                await agent.publish(hb, payload, headers={SENDER_HEADER: sender_header(
                    sign, agent_public, "AGENTS", hb, payload, clock())})
                await asyncio.sleep(0.1)
                seen = await asyncio.to_thread(lambda: client.get(PATH, headers=OWNER).json()["agents"])
                if seen and seen[0]["trust"] == "verified" and seen[0]["prompt_subject"]:
                    return seen[0]
            pytest.fail(f"the gateway never verified the agent: {seen}")
        finally:
            await agent.close()

    try:
        server.start()
        with make_client(settings, clock, nats_url=server.url) as client:
            r = client.put("/v1/agents/agent:cc-mac/nats-key", headers=OWNER,
                           json={"nkey": agent_public, "binding": {"harness": "cc", "owner": "zeus", "instance": "mac"}})
            assert r.status_code == 200, r.text
            agent = asyncio.run(run_agent(client))
            assert (agent["id"], agent["trust"], agent["prompt_subject"]) == ("agent:cc-mac", "verified", prompt)
    finally:
        server.stop()
