# SPDX-License-Identifier: Apache-2.0
"""MH-6: the lobby for unknown agent keys (agent_lobby.py). Security: a candidate cannot publish beyond its
heartbeat, an expired TTL is dropped, and approval needs the owner."""

import asyncio
import re
import signal
from dataclasses import replace
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from conftest import ADULT, AGENT, GUEST, OWNER, ScriptedExecutor
from onemind_core.agent_callout import ISSUER_SEED, CalloutService, Issuer, callout_keys, decide
from onemind_core.agent_lobby import LOBBY_TTL, MAX_PAYLOAD, Candidate, normalize_code, pairing_code
from onemind_core.app import create_app
from onemind_core.natsconf import AgentUser, NodeAccount, make_service_key, new_user_key, render_accounts
from test_agent_callout import Broker, callout_app, claims, connect, needs_server, server_request, setter  # noqa: F401
from test_net import fabric_of, hs, kube, net_settings  # noqa: F401 (pytest fixtures)


def stranger(d, name="stranger"):
    seed, public = new_user_key()
    (d / f"{name}.nk").write_text(seed)
    return d / f"{name}.nk", public


def ask(callout_app, tmp_path, seed, users=(), **kw):
    """One authorization request through the gateway's own lobby; the answer's user claims or None."""
    callout_keys(tmp_path / "callout")
    issuer = Issuer(tmp_path / "callout" / ISSUER_SEED)
    token, who = decide(server_request(tmp_path, seed, **kw), users, issuer, callout_app.app.state.agent_lobby)
    answer = claims(token, issuer.public)["nats"]
    return (claims(answer["jwt"], issuer.public), who) if "jwt" in answer else (None, who)


def test_pairing_code_is_derived_from_the_key_and_read_back_loosely():
    key = new_user_key()[1]
    code = pairing_code(key)
    assert re.fullmatch(r"[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}", code) and code == pairing_code(key)
    assert normalize_code(code.lower().replace("-", " ")) == code and normalize_code("abc") == ""
    assert pairing_code("U" + "A" * 55) == "TGAB-6R7V"  # vector, checked with sha256sum in bash


def test_an_unknown_key_gets_heartbeat_only_rights_and_a_registered_key_is_unchanged(callout_app, tmp_path, clock):
    seed, key = stranger(tmp_path)
    granted, who = ask(callout_app, tmp_path, seed)
    assert isinstance(who, Candidate) and who.nkey == key
    nats = granted["nats"]
    assert granted["aud"] == "AGENTS" and nats["pub"] == {"allow": [f"agents.hb.lobby.{key}.*"]}
    assert nats["sub"] == {"deny": [">"]} and nats["subs"] == -1 and "resp" not in nats  # no subscription, no reply
    assert nats["payload"] == MAX_PAYLOAD and nats["allowed_connection_types"] == ["STANDARD"]
    assert granted["exp"] == int((clock() + LOBBY_TTL).timestamp())  # the broker closes it when the TTL ends
    member_seed, member = stranger(tmp_path, "member")
    user = AgentUser("aaa", member)
    granted, who = ask(callout_app, tmp_path, member_seed, users=[user])
    assert who == user and granted["nats"]["pub"] == {"allow": user.grants()[0]}
    for kw in ({"kind": "Leafnode"}, {"claim": member}):  # a leaf, or a key it cannot sign for: refused
        assert ask(callout_app, tmp_path, seed, **kw) == (None, None)
    assert ask(callout_app, tmp_path, None) == (None, None)


def test_the_lobby_is_limited_and_closed_while_agents_are_stopped_or_for_removed_keys(callout_app, tmp_path):
    lobby = callout_app.app.state.agent_lobby
    lobby.limit = 1
    first, _ = stranger(tmp_path, "first")
    second, _ = stranger(tmp_path, "second")
    assert ask(callout_app, tmp_path, first)[1] is not None and ask(callout_app, tmp_path, second) == (None, None)
    assert ask(callout_app, tmp_path, first)[1] is not None  # its own sign-in again keeps its place
    lobby.limit = 16
    on = callout_app.put("/v1/agents/kill-switch", headers=OWNER, json={"on": True})
    assert on.status_code == 200 and ask(callout_app, tmp_path, second) == (None, None)
    assert callout_app.get("/v1/agents/lobby", headers=OWNER).json()["open"] is False
    assert callout_app.put("/v1/agents/kill-switch", headers=OWNER, json={"on": False}).status_code == 200
    gone, gone_key = stranger(tmp_path, "gone")
    assert callout_app.put("/v1/agents/agent:gone/nats-key", headers=OWNER, json={"nkey": gone_key}).status_code == 200
    callout_app.delete("/v1/agents/agent:gone/nats-key", headers=OWNER)
    assert ask(callout_app, tmp_path, gone) == (None, None)  # a key the owner removed never waits in the lobby


def test_the_epoch_changes_when_the_lobby_closes(tmp_path):
    callout, nodes = callout_keys(tmp_path / "nats"), [NodeAccount("n1", new_user_key()[1])]
    epoch = lambda c: next(x for x in render_accounts(nodes, [], 0, [], c).splitlines() if "epoch" in x)  # noqa: E731
    assert epoch(replace(callout, lobby_open=True)) != epoch(callout)


def test_an_expired_candidate_is_dropped_and_cannot_be_approved(callout_app, tmp_path, clock):
    lobby = callout_app.app.state.agent_lobby
    seed, key = stranger(tmp_path)
    ask(callout_app, tmp_path, seed)
    lobby.heard(key)
    view = callout_app.get("/v1/agents/lobby", headers=OWNER).json()
    assert [c["nkey"] for c in view["candidates"]] == [key] and view["candidates"][0]["last_heartbeat"]
    clock.advance(LOBBY_TTL.total_seconds())
    lobby.heard(key)  # a heartbeat never keeps an entry alive
    assert callout_app.get("/v1/agents/lobby", headers=OWNER).json()["candidates"] == []
    r = callout_app.post("/v1/agents/lobby/approve", headers=OWNER,
                         json={"pairing_code": pairing_code(key), "name": "agent:late"})
    assert r.status_code == 404 and r.json()["reason"] == "lobby_code_unknown"
    assert callout_app.get("/v1/agents/agent:late/nats-key", headers=OWNER).json()["nkey"] is None


def test_approval_needs_the_owner_and_the_agents_code(callout_app, tmp_path):
    seed, key = stranger(tmp_path)
    ask(callout_app, tmp_path, seed)
    body = {"pairing_code": pairing_code(key), "name": "agent:newbie"}
    for headers in (ADULT, GUEST, AGENT):
        assert callout_app.get("/v1/agents/lobby", headers=headers).status_code == 403
        assert callout_app.post("/v1/agents/lobby/approve", headers=headers, json=body).status_code == 403
    assert callout_app.post("/v1/agents/lobby/approve", headers=OWNER,
                            json={**body, "pairing_code": "0000-0000"}).status_code == 404
    assert callout_app.post("/v1/agents/lobby/approve", headers=OWNER,
                            json={**body, "name": "agent:lobby"}).status_code == 422  # the name is reserved
    assert callout_app.get("/v1/agents/agent:newbie/nats-key", headers=OWNER).json()["nkey"] is None
    r = callout_app.post("/v1/agents/lobby/approve", headers=OWNER, json=body)
    assert r.status_code == 200 and r.json()["nkey"] == key and r.json()["id"] == "agent:newbie"
    assert callout_app.get("/v1/agents/lobby", headers=OWNER).json()["candidates"] == []
    granted, who = ask(callout_app, tmp_path, seed, users=fabric_of(callout_app).broker_agents())
    assert isinstance(who, AgentUser) and who.principal_id == "agent:newbie"  # now a registered agent's rights
    assert granted["nats"]["pub"] == {"allow": who.grants()[0]}


def test_without_the_auth_callout_the_lobby_is_off_and_lobby_is_reserved(net_settings, clock):  # noqa: F811
    client = TestClient(create_app(net_settings, clock=clock, executor=ScriptedExecutor()))
    view = client.get("/v1/agents/lobby", headers=OWNER).json()
    assert view["enabled"] is False and view["open"] is False and view["candidates"] == []
    key = new_user_key()[1]
    assert client.put("/v1/agents/agent:lobby/nats-key", headers=OWNER, json={"nkey": key}).status_code == 422
    bound = {"nkey": key, "binding": {"harness": "lobby", "owner": "o", "instance": "i"}}
    assert client.put("/v1/agents/agent:x/nats-key", headers=OWNER, json=bound).status_code == 422


@needs_server
def test_live_candidate_publishes_only_its_heartbeat_then_approval_or_expiry(callout_app, tmp_path, monkeypatch):
    fabric, lobby = fabric_of(callout_app), callout_app.app.state.agent_lobby
    lobby.clock = lambda: datetime.now(UTC)  # nats-server checks the JWT expiry against real time
    make_service_key(tmp_path / "keys", "gateway")
    fabric.d.fabric = replace(fabric.d.fabric, nats_service_keys=tmp_path / "keys")
    fabric.write_accounts()
    path = fabric.d.fabric.nats_accounts_file
    broker = Broker(tmp_path, include=str(path.relative_to(tmp_path)))
    original = fabric.write_accounts

    def reload_on_write(**options):
        changed = original(**options)
        if changed:
            broker.hub.send_signal(signal.SIGHUP)
        return changed
    monkeypatch.setattr(fabric, "write_accounts", reload_on_write)
    (late, late_key), (newbie, newbie_key) = stranger(tmp_path, "late"), stranger(tmp_path, "newbie")

    async def verify():
        service = CalloutService(broker.url, path.parent, fabric.broker_agents, lobby)
        await service.start()
        await asyncio.sleep(0.5)
        hub = await connect(broker.url, tmp_path / "keys" / "gateway.nk", allow_reconnect=False)
        heard: list[str] = []

        async def note(msg):
            heard.append(msg.subject)
            if msg.reply:
                await msg.respond(b"x")
        await hub.subscribe("agents.>", cb=note)
        await hub.subscribe("onemind.request.agent.>", cb=note)
        errors, closed, back = asyncio.Queue(), asyncio.Event(), asyncio.Event()
        agent = await connect(broker.url, newbie, errors, reconnected_cb=setter(back), reconnect_time_wait=0.2)
        short = None
        try:
            await agent.publish(f"agents.hb.lobby.{newbie_key}.main", b"{}")
            for subject in ("agents.hb.aaa.o.d", f"agents.status.lobby.{newbie_key}.main",
                            "onemind.request.agent.x.mcp"):
                await agent.publish(subject, b"no")
            await agent.subscribe("agents.prompt.>")
            await agent.flush()
            await asyncio.sleep(0.5)
            assert heard == [f"agents.hb.lobby.{newbie_key}.main"]  # the heartbeat, and nothing else
            seen = []
            while not errors.empty():
                seen.append(await errors.get())
            for refused in ('publish to "agents.hb.aaa.o.d"', f'publish to "agents.status.lobby.{newbie_key}.main"',
                            'publish to "onemind.request.agent.x.mcp"', 'subscription to "agents.prompt.>"'):
                # nats-py lower-cases the server's error text
                assert f"nats: permissions violation for {refused}".lower() in seen, (refused, seen)
            # Approval: the owner types the agent's code; the broker asks again and the key is a registered agent.
            r = await asyncio.to_thread(callout_app.post, "/v1/agents/lobby/approve", headers=OWNER,
                                        json={"pairing_code": pairing_code(newbie_key), "name": "agent:newbie"})
            assert r.status_code == 200
            await asyncio.wait_for(back.wait(), timeout=5)
            await agent.publish("agents.status.newbie.o.d", b"{}")
            await agent.flush()
            await asyncio.sleep(0.3)
            assert "agents.status.newbie.o.d" in heard
            # Expiry (after the approval's reload, which signs every agent in again): the broker closes the
            # candidate when its TTL ends and the gateway drops it.
            lobby.ttl = timedelta(seconds=2)
            short = await connect(broker.url, late, allow_reconnect=False, closed_cb=setter(closed))
            assert late_key in [c["nkey"] for c in lobby.view()["candidates"]]
            await asyncio.wait_for(closed.wait(), timeout=6)
            assert late_key not in [c["nkey"] for c in lobby.view()["candidates"]]
            # Stop everything closes the lobby. With no registered agent left, only the lobby's state changes the
            # epoch, so the broker asks again for the candidate, and the callout cuts it off.
            callout_app.app.state.stop.monitor_url = f"http://127.0.0.1:{broker.http}"
            await agent.close()
            gone = await asyncio.to_thread(callout_app.delete, "/v1/agents/agent:newbie/nats-key", headers=OWNER)
            assert gone.status_code == 200 and fabric.broker_agents() == []
            lobby.ttl, closed = timedelta(minutes=5), asyncio.Event()
            short = await connect(broker.url, late, allow_reconnect=False, closed_cb=setter(closed))
            stop = await asyncio.to_thread(callout_app.put, "/v1/agents/kill-switch", headers=OWNER, json={"on": True})
            assert stop.status_code == 200 and stop.json()["broker_cutoff_confirmed"] is True
            await asyncio.wait_for(closed.wait(), timeout=3)
        finally:
            for client in (hub, agent, short):
                if client is not None:
                    await client.close()
            await service.stop()
    try:
        broker.start()
        asyncio.run(verify())
    finally:
        broker.stop()
