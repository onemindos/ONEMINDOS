# SPDX-License-Identifier: Apache-2.0
"""Admission changes the same live broker connection, and revocation closes only the target."""

import asyncio
import shutil
import signal
import socket
from dataclasses import replace

import httpx
import pytest
from nats.errors import Error as NatsError

from conftest import OWNER
from onemind_core.agent_discovery import AgentJoinRow, registration
from onemind_core.agents_nats import AgentNatsKeyRow, disconnect_pending
from onemind_core.bus import SeedClient
from onemind_core.natsconf import make_service_key, new_user_key
from test_agents_nats import PUB_A, accounts, hs, kube, nc, net_settings  # noqa: F401 (pytest fixtures)
from test_jetstream_core import Server


def test_revocation_remains_pending_without_broker_readback(nc):  # noqa: F811
    path = "/v1/agents/agent:aaa/nats-key"
    db = nc.app.state.gateway.db
    nc.app.state.stop.monitor_url = "http://127.0.0.1:1"
    assert nc.put(path, headers=OWNER, json={"nkey": PUB_A}).status_code == 200
    removed = nc.delete(path, headers=OWNER)
    assert removed.status_code == 200 and removed.json()["disconnect_confirmed"] is False
    assert PUB_A not in accounts(nc)
    assert disconnect_pending(db, "agent:aaa")
    assert nc.delete(path, headers=OWNER).json()["disconnect_confirmed"] is False
    assert nc.put(path, headers=OWNER, json={"nkey": PUB_A}).status_code == 409


@pytest.mark.skipif(shutil.which("nats-server") is None, reason="needs local nats-server")
def test_live_broker_admits_then_revokes_only_the_selected_agent(nc, tmp_path, monkeypatch):  # noqa: F811
    gw = nc.app.state.gateway
    fabric = gw.actions.handlers["node.join"]
    keys = tmp_path / "keys"
    make_service_key(keys, "gateway")
    fabric.d.fabric = replace(fabric.d.fabric, nats_service_keys=keys)
    key_path = "/v1/agents/agent:aaa/nats-key"
    seeds = {"gateway": keys / "gateway.nk"}
    for token in ("aaa", "bbb"):
        seed, public = new_user_key()
        seeds[token] = tmp_path / f"{token}.nk"
        seeds[token].write_text(seed)
        response = nc.put(f"/v1/agents/agent:{token}/nats-key", headers=OWNER, json={"nkey": public})
        assert response.status_code == 200 and response.json()["request_subject"].endswith(".mcp")

    server = Server(tmp_path, 0)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        monitor = listener.getsockname()[1]
    monitor_url = f"http://127.0.0.1:{monitor}"
    nc.app.state.stop.monitor_url = monitor_url
    include = fabric.d.fabric.nats_accounts_file.relative_to(tmp_path)
    server.conf.write_text(f'listen: "127.0.0.1:{server.port}"\nhttp: "127.0.0.1:{monitor}"\ninclude "{include}"\n')
    original = fabric.write_accounts

    def reload_on_write(**options):
        changed = original(**options)
        if changed:
            server.proc.send_signal(signal.SIGHUP)
        return changed

    monkeypatch.setattr(fabric, "write_accounts", reload_on_write)

    async def verify():
        errors = asyncio.Queue()
        closed = {name: asyncio.Event() for name in ("aaa", "bbb")}
        clients = {name: SeedClient() for name in ("gateway", "aaa", "bbb")}

        async def connect(name, client):
            async def handle_error(error):
                await errors.put(str(error))

            async def disconnected():
                if name in closed:
                    closed[name].set()

            await client.connect(server.url, nkeys_seed=str(seeds[name]), allow_reconnect=False,
                                 connect_timeout=1, inbox_prefix=f"_INBOX_{name}".encode(),
                                 error_cb=handle_error, closed_cb=disconnected)

        try:
            for name, client in clients.items():
                await connect(name, client)
            hub, first, second = (clients[name] for name in ("gateway", "aaa", "bbb"))
            heartbeat = await hub.subscribe("agents.hb.aaa.owner.default")

            async def echo(msg):
                await msg.respond(msg.data)

            await hub.subscribe("onemind.request.agent.aaa.*", cb=echo)
            await hub.flush()
            await first.publish("agents.hb.aaa.owner.default", b"present")
            assert (await heartbeat.next_msg(timeout=1)).data == b"present"
            assert (await first.request("onemind.request.agent.aaa.mcp", b"pending", timeout=1)).data == b"pending"
            for subject in ("agents.prompt.aaa.owner.default", "onemind.request.agent.aaa.app_install"):
                await first.publish(subject, b"forbidden")
                assert subject in await asyncio.wait_for(errors.get(), timeout=1)

            async with httpx.AsyncClient(base_url=monitor_url, trust_env=False) as monitor_client:
                started = (await monitor_client.get("/varz")).json()["config_load_time"]
                with gw.db.session.begin() as session:
                    key = session.get(AgentNatsKeyRow, "agent:aaa")
                    session.add(AgentJoinRow(principal_id="agent:aaa", registration=registration(key), scopes=["nodes:read"]))
                await asyncio.to_thread(fabric.write_accounts)
                async with asyncio.timeout(3):
                    while (await monitor_client.get("/varz")).json()["config_load_time"] == started:
                        await asyncio.sleep(0.05)
            assert (await first.request("onemind.request.agent.aaa.app_install", b"granted", timeout=1)).data == b"granted"

            nc.app.state.stop.monitor_url = "http://127.0.0.1:1"
            removed = await asyncio.to_thread(nc.delete, key_path, headers=OWNER)
            assert removed.status_code == 200 and removed.json()["disconnect_confirmed"] is False
            await asyncio.wait_for(closed["aaa"].wait(), timeout=2)
            nc.app.state.stop.monitor_url = monitor_url
            verified = await asyncio.to_thread(nc.delete, key_path, headers=OWNER)
            assert verified.status_code == 200 and verified.json()["disconnect_confirmed"] is True
            assert second.is_connected and not closed["bbb"].is_set()
            retry = SeedClient()
            try:
                with pytest.raises(NatsError, match="Authorization Violation"):
                    await connect("aaa", retry)
            finally:
                await retry.close()

            stop = await asyncio.to_thread(nc.put, "/v1/agents/kill-switch", headers=OWNER, json={"on": True})
            assert stop.status_code == 200 and stop.json()["broker_cutoff_confirmed"] is True
            await asyncio.wait_for(closed["bbb"].wait(), timeout=2)
        finally:
            for client in clients.values():
                await client.close()

    try:
        server.start()
        asyncio.run(verify())
    finally:
        server.stop()
