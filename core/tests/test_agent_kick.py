# SPDX-License-Identifier: Apache-2.0
"""MH-15: Stop and revoke close AGENTS connections through the system account, and the auth callout refuses
them until the owner resumes.

Security: the live test never reloads the broker, so only the kick can drop a connection: Stop -> the
connection is closed and a new sign-in is refused; a non-owner cannot Resume; after the owner's Resume the
agent signs in again. A Stop for one agent closes only that agent's connection.
"""

import asyncio
from dataclasses import replace

import pytest

from conftest import ADULT, AGENT, OWNER
from onemind_core.agent_callout import KICK_SEED, CalloutService, callout_keys
from onemind_core.agent_kick import kick, pick
from onemind_core.natsconf import (KICK_INBOX, KICK_SUBJECT, NodeAccount, ServiceKey, make_service_key, new_user_key,
                                   render_accounts)
from test_agent_callout import Broker, callout_app, connect, needs_server, refused, setter, users_for  # noqa: F401
from test_net import fabric_of, hs, kube, net_settings  # noqa: F401 (pytest fixtures)
from test_stop import apply, resume


def test_the_kick_user_lives_in_the_system_account_with_one_request_only(tmp_path):
    callout = callout_keys(tmp_path / "nats")
    assert callout.kick and (tmp_path / "nats" / KICK_SEED).stat().st_mode & 0o777 == 0o600
    nodes, observer = [NodeAccount("n1", new_user_key()[1])], ServiceKey("observer", new_user_key()[1])
    for services in ([], [observer]):
        on = render_accounts(nodes, services, 0, [], callout).splitlines()
        kick_line = next(line for line in on if callout.kick in line)
        assert kick_line.endswith("# kick") and kick_line.strip().startswith("{nkey:")
        assert (f'permissions: {{publish: {{allow: ["{KICK_SUBJECT}"]}}, subscribe: {{allow: ["{KICK_INBOX}.>"]}}}}'
                in kick_line)
        sys_at, kick_at = on.index("  SYS: {"), on.index(kick_line)
        assert sys_at < kick_at and "system_account: SYS" in on and on.count("system_account: SYS") == 1
        assert (observer.nkey in "\n".join(on)) == bool(services)  # the observer keeps its own read-only line
    # flag off: no kick user, and the observer's line is byte for byte as before
    off = render_accounts(nodes, [observer], 0, [])
    assert callout.kick not in off and off.count(observer.nkey) == 1 and "    users: [{nkey: " in off
    assert "system_account" not in render_accounts(nodes, [], 0, [])


def test_pick_closes_only_the_stopped_keys_or_every_agent():
    rows = [{"cid": 4, "authorized_user": "UA"}, {"cid": 5, "authorized_user": "UB"}, {"cid": "x"}, {}]
    assert pick(rows, {"UA"}) == [4] and pick(rows, None) == [4, 5] and pick(rows, set()) == []


def test_kick_refuses_a_server_id_that_is_not_one_token(tmp_path):
    for bad in ("", "A.B", "*", ">", "NABC DEF"):
        with pytest.raises(ValueError):
            kick("nats://127.0.0.1:1", tmp_path / "none.nk", bad, [1])


@needs_server
def test_live_stop_kicks_agents_and_reconnect_is_refused_until_the_owner_resumes(callout_app, tmp_path):  # noqa: F811
    fabric, stop = fabric_of(callout_app), callout_app.app.state.stop
    make_service_key(tmp_path / "keys", "gateway")
    fabric.d.fabric = replace(fabric.d.fabric, nats_service_keys=tmp_path / "keys")
    seeds, users = users_for(tmp_path, admitted=("aaa", "bbb"), pending=())
    for user in users:
        r = callout_app.put(f"/v1/agents/{user.principal_id}/nats-key", headers=OWNER, json={"nkey": user.nkey})
        assert r.status_code == 200
    path = fabric.d.fabric.nats_accounts_file
    assert "callout-kick" not in path.read_text() and callout_keys(path.parent).kick in path.read_text()
    broker = Broker(tmp_path, include=str(path.relative_to(tmp_path)))
    stop.monitor_url, stop.nats_url = f"http://127.0.0.1:{broker.http}", broker.url  # never reloaded: only kicks

    def nats_target(r):
        assert r.status_code == 200, r.text
        return next(t for t in r.json()["targets"] if t["kind"] == "nats")

    async def verify():
        service = CalloutService(broker.url, path.parent, fabric.broker_agents)
        await service.start()
        await asyncio.sleep(0.5)
        closed, clients = {}, {}

        async def sign_in(*tokens):
            for t in tokens:
                closed[t] = asyncio.Event()
                clients[t] = await connect(broker.url, seeds[t], allow_reconnect=False, closed_cb=setter(closed[t]))

        async def call(*args, **kw):
            return await asyncio.to_thread(*args, **kw)
        try:
            await sign_in("aaa", "bbb")
            # Stop one agent: only its connection is closed, and it cannot sign in again.
            one = await call(apply, callout_app, "started_by", "agent:aaa", key="stop-aaa")
            assert nats_target(one)["status"] == "confirmed", one.json()
            await asyncio.wait_for(closed["aaa"].wait(), timeout=3)
            await asyncio.sleep(0.3)
            assert clients["bbb"].is_connected and not closed["bbb"].is_set()
            assert await refused(broker.url, seeds["aaa"])
            for who in (AGENT, ADULT):  # only the owner resumes
                assert (await call(resume, callout_app, one.json()["id"], who)).status_code == 403
            assert await refused(broker.url, seeds["aaa"])
            assert (await call(resume, callout_app, one.json()["id"])).json()["active"] is False
            await sign_in("aaa")
            # Stop every agent: every connection is closed and refused until the owner resumes.
            every = await call(apply, callout_app, "everything", key="stop-all")
            assert nats_target(every)["status"] == "confirmed", every.json()
            for t in ("aaa", "bbb"):
                await asyncio.wait_for(closed[t].wait(), timeout=3)
                assert await refused(broker.url, seeds[t])
            assert (await call(resume, callout_app, every.json()["id"], AGENT)).status_code == 403
            assert await refused(broker.url, seeds["bbb"])
            assert (await call(resume, callout_app, every.json()["id"])).json()["active"] is False
            await sign_in("aaa", "bbb")
            # The kill switch closes them too.
            on = await call(callout_app.put, "/v1/agents/kill-switch", headers=OWNER, json={"on": True})
            assert on.json()["broker_cutoff_confirmed"] is True
            await asyncio.wait_for(closed["aaa"].wait(), timeout=3)
            assert await refused(broker.url, seeds["aaa"])
            await call(callout_app.put, "/v1/agents/kill-switch", headers=OWNER, json={"on": False})
            await sign_in("aaa")
            # Revoke: removing a key closes its connection, and the removed key never gets back in (not the lobby).
            gone = await call(callout_app.delete, "/v1/agents/agent:aaa/nats-key", headers=OWNER)
            assert gone.status_code == 200 and gone.json()["disconnect_confirmed"] is True
            await asyncio.wait_for(closed["aaa"].wait(), timeout=3)
            assert await refused(broker.url, seeds["aaa"])
        finally:
            for client in clients.values():
                await client.close()
            await service.stop()
    try:
        broker.start()
        asyncio.run(verify())
    finally:
        broker.stop()
