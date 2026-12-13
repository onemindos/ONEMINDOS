# SPDX-License-Identifier: Apache-2.0
"""MH-5: the AGENTS auth callout grants exactly what the static users grant; with the flag off nothing changes.

The live tests run the same probes on a real nats-server twice, with today's static file and with the callout
on (CalloutService answering), and compare what each identity could do."""

import asyncio
import base64
import contextlib
import json
import shutil
import signal
import socket
import subprocess
import time
from dataclasses import replace
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from conftest import OWNER, ScriptedExecutor
from onemind_core.agent_callout import (_HEADER, ISSUER_SEED, USER_SEED, CalloutService, Issuer, _b64d, _b64e,
                                        _verify, callout_keys, decide)
from onemind_core.app import create_app
from onemind_core.bus import SeedClient
from onemind_core.natsconf import (ACCOUNT_PREFIX, SERVER_PREFIX, AgentUser, NodeAccount, load_seed,
                                   load_service_keys, make_service_key, new_user_key, public_nkey_bytes,
                                   render_accounts)
from test_net import fabric_of, hs, kube, net_settings  # noqa: F401 (pytest fixtures)

NATS_SERVER = shutil.which("nats-server")
needs_server = pytest.mark.skipif(NATS_SERVER is None, reason="nats-server is not installed")


def users_for(d: Path, admitted=("aaa",), pending=("bbb",)):
    seeds, users = {}, []
    for token in (*admitted, *pending):
        seeds[token] = d / f"{token}.nk"
        seed, public = new_user_key()
        seeds[token].write_text(seed)
        users.append(AgentUser(token, public, admitted=token in admitted))
    return seeds, users


def claims(token: str, issuer: str) -> dict:
    head, body, sig = token.split(".")
    assert _verify(public_nkey_bytes(issuer, ACCOUNT_PREFIX), _b64d(sig), f"{head}.{body}".encode())
    return json.loads(_b64d(body))


def server_request(d: Path, seed: Path | None, *, kind="Client", claim=None, nonce="n0nce") -> str:
    """An authorization request as nats-server v2.15.3 builds it (auth_callout.go), signed by a server key."""
    if not (d / "server.nk").exists():
        (d / "server.nk").write_text(new_user_key(SERVER_PREFIX)[0])
    server, sign = load_seed(d / "server.nk", SERVER_PREFIX)
    nkey, sig = (None, None) if seed is None else (load_seed(seed)[0], base64.b64encode(load_seed(seed)[1](nonce.encode())).decode())
    body = {"iss": server, "aud": "nats-authorization-request", "nats": {
        "server_id": {"id": server}, "user_nkey": new_user_key()[1], "client_info": {"kind": kind, "nonce": nonce},
        "connect_opts": {"nkey": claim or nkey, "sig": sig}, "type": "authorization_request", "version": 2}}
    signed = f"{_HEADER}.{_b64e(json.dumps(body).encode())}"
    return f"{signed}.{_b64e(sign(signed.encode()))}"


def test_flag_off_writes_the_same_file_and_flag_on_only_adds_to_it(tmp_path):
    _, users = users_for(tmp_path)
    nodes = [NodeAccount("n1", new_user_key()[1])]
    off = render_accounts(nodes, [], 0, users)
    assert off == render_accounts(nodes, [], 0, users, None) and "auth_callout" not in off and "AUTH" not in off
    callout = callout_keys(tmp_path / "nats")
    on = render_accounts(nodes, [], 0, users, callout)
    rest = iter(on.splitlines())
    assert all(line in rest for line in off.splitlines())  # every flag-off line is still there, in order
    auth = [line for line in on.splitlines() if line.startswith("authorization ")]
    assert len(auth) == 1 and callout.issuer in auth[0] and 'allowed_accounts: ["AGENTS"]' in auth[0]
    assert f'auth_users: ["{callout.user}", "{nodes[0].nkey}"]' in auth[0]  # leaves stay static
    assert all((tmp_path / "nats" / n).stat().st_mode & 0o777 == 0o600 for n in (USER_SEED, ISSUER_SEED))
    assert callout_keys(tmp_path / "nats") == callout and render_accounts(nodes, [], 0, users, callout) == on
    # A permission-only change (admission) changes the keyless epoch user, so nats-server asks the callout again.
    epoch = lambda text: next(line for line in text.splitlines() if "callout epoch" in line)  # noqa: E731
    assert epoch(render_accounts(nodes, [], 0, [replace(users[1], admitted=True)], callout)) != epoch(
        render_accounts(nodes, [], 0, [users[1]], callout))
    assert "  AGENTS: {" in render_accounts(nodes, [], 0, [], callout)  # every agent stopped: AGENTS stays


@pytest.mark.parametrize("admitted", [True, False])
def test_the_user_jwt_carries_the_static_users_exact_permissions(tmp_path, admitted):
    seeds, users = users_for(tmp_path, admitted=("aaa",) if admitted else (), pending=() if admitted else ("aaa",))
    callout_keys(tmp_path)
    issuer = Issuer(tmp_path / ISSUER_SEED)
    token, user = decide(server_request(tmp_path, seeds["aaa"]), users, issuer)
    answer = claims(token, issuer.public)
    assert user == users[0] and "error" not in answer["nats"]
    granted = claims(answer["nats"]["jwt"], issuer.public)
    pub, sub, _ = users[0].grants()
    assert granted["sub"] == answer["sub"] and granted["aud"] == "AGENTS"
    assert granted["nats"]["pub"] == {"allow": pub} and granted["nats"]["sub"] == {"allow": sub}
    assert granted["nats"]["allowed_connection_types"] == ["STANDARD"]
    assert granted["nats"].get("resp") == ({"max": 1000, "ttl": 600 * 10**9} if admitted else None)  # "10m"


def test_unknown_spoofed_and_leaf_sign_ins_are_refused(tmp_path):
    seeds, users = users_for(tmp_path)
    callout_keys(tmp_path)
    issuer, stranger = Issuer(tmp_path / ISSUER_SEED), tmp_path / "stranger.nk"
    stranger.write_text(new_user_key()[0])
    for request in (server_request(tmp_path, stranger), server_request(tmp_path, stranger, claim=users[0].nkey),
                    server_request(tmp_path, seeds["aaa"], kind="Leafnode"), server_request(tmp_path, None)):
        token, user = decide(request, users, issuer)
        assert user is None and claims(token, issuer.public)["nats"]["error"] == "not authorized"
    head, body, _ = server_request(tmp_path, seeds["aaa"]).split(".")
    with pytest.raises(ValueError):  # a request its server did not sign gets no answer
        decide(f"{head}.{body}.{_b64e(bytes(64))}", users, issuer)


# ---------------------------------------------------------------- the same probes on a real nats-server
def _port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Broker:
    """A hub nats-server (client, monitor and leaf ports) including `include`, plus optionally one leaf node."""

    def __init__(self, d: Path, include: str = "nats-accounts.conf"):
        self.dir, self.port, self.http, self.leaf, self.procs = d, _port(), _port(), _port(), []
        self.url = f"nats://127.0.0.1:{self.port}"
        (d / "nats.conf").write_text(f'listen: "127.0.0.1:{self.port}"\nhttp: "127.0.0.1:{self.http}"\n'
                                     f'leafnodes {{ listen: "127.0.0.1:{self.leaf}" }}\ninclude "{include}"\n')

    def run(self, conf: Path, port: int):
        self.procs.append(subprocess.Popen([NATS_SERVER, "-c", str(conf)], stdout=subprocess.DEVNULL,
                                           stderr=subprocess.DEVNULL))
        for _ in range(200):
            with socket.socket() as s:
                if s.connect_ex(("127.0.0.1", port)) == 0:
                    return self.procs[-1]
            time.sleep(0.05)
        raise RuntimeError("nats-server did not start")

    def start(self, node_seed: str | None = None):
        self.hub = self.run(self.dir / "nats.conf", self.port)
        if node_seed:
            (self.dir / "leaf.conf").write_text(f'listen: "127.0.0.1:{(p := _port())}"\nserver_name: leaf1\nleafnodes '
                                                f'{{ remotes [{{url: "nats-leaf://127.0.0.1:{self.leaf}", nkey: "{node_seed}"}}] }}\n')
            self.run(self.dir / "leaf.conf", p)

    async def leaf_linked(self) -> bool:
        async with httpx.AsyncClient(trust_env=False) as client:
            for _ in range(100):
                if (await client.get(f"http://127.0.0.1:{self.http}/leafz")).json()["leafnodes"] == 1:
                    return True
                await asyncio.sleep(0.05)
        return False

    def stop(self):
        for proc in self.procs:
            proc.terminate()
            proc.wait(10)


async def connect(url, seed, errors=None, **kw):
    async def on_error(error):
        if errors is not None:
            await errors.put(str(error))
    client = SeedClient()
    await client.connect(url, nkeys_seed=str(seed), connect_timeout=3, error_cb=on_error, **kw)
    return client


async def refused(url, seed) -> bool:
    try:
        await (await connect(url, seed, allow_reconnect=False)).close()
    except Exception as exc:
        return "Authorization Violation" in str(exc)
    return False


def setter(event: asyncio.Event):
    async def cb():  # nats-py takes coroutine callbacks only
        event.set()
    return cb


async def can(coro) -> bool:
    with contextlib.suppress(Exception):
        await coro
        return True
    return False


async def probe(broker, seeds, change, *, reconnect_on_admission: bool) -> dict:
    """What each identity can do; then bbb is admitted (permissions only) and aaa removed."""
    out, errors, agents = {"leaf_linked": await broker.leaf_linked()}, asyncio.Queue(), {}
    hub = await connect(broker.url, seeds["gateway"], allow_reconnect=False)

    async def echo(msg):
        await msg.respond(msg.data)
    try:
        await hub.subscribe("onemind.request.agent.*.*", cb=echo)
        for token in ("aaa", "bbb"):
            back = asyncio.Event()
            agents[token] = await connect(broker.url, seeds[token], errors, inbox_prefix=f"_INBOX_{token}".encode(),
                                          reconnected_cb=setter(back), reconnect_time_wait=0.2)
            agents[token].back = back
            await agents[token].subscribe(f"agents.prompt.{token}.o.d", cb=echo)
            await agents[token].flush()
        for token, agent in agents.items():
            out[f"{token}_mcp"] = await can(agent.request(f"onemind.request.agent.{token}.mcp", b"x", timeout=1))
            out[f"{token}_install"] = await can(agent.request(f"onemind.request.agent.{token}.app_install", b"x", timeout=1))
            out[f"{token}_answers"] = await can(hub.request(f"agents.prompt.{token}.o.d", b"p", timeout=1))
            await agent.publish(f"onemind.event.{token}", b"no")
            out[f"{token}_event_refused"] = False
            with contextlib.suppress(TimeoutError):
                async with asyncio.timeout(2):  # the server names the refused subject; skip older errors
                    while not out[f"{token}_event_refused"]:
                        out[f"{token}_event_refused"] = f"onemind.event.{token}" in await errors.get()
        out["unknown_refused"] = await refused(broker.url, seeds["stranger"])
        agents["bbb"].back.clear()
        change("admit bbb")  # the gateway's state first, then the file and a reload
        out["bbb_admitted_answers"] = False
        # A request can fail immediately when there are no responders. Give
        # the reload time to take effect, and wait for subscriptions to be
        # replayed and flushed when admission forces the client to reconnect.
        with contextlib.suppress(TimeoutError):
            async with asyncio.timeout(9):  # the original 30 attempts at 0.3 s each
                if reconnect_on_admission:
                    await agents["bbb"].back.wait()
                while not out["bbb_admitted_answers"]:
                    out["bbb_admitted_answers"] = await can(hub.request("agents.prompt.bbb.o.d", b"p", timeout=0.3))
                    if not out["bbb_admitted_answers"]:
                        await asyncio.sleep(0.05)
        out["bbb_reconnected"] = agents["bbb"].back.is_set()
        change("remove aaa")
        await asyncio.sleep(1)
        out["aaa_removed_closed"] = not agents["aaa"].is_connected
        out["aaa_removed_refused"] = await refused(broker.url, seeds["aaa"])
        out["leaf_linked_after"] = await broker.leaf_linked()
    finally:
        for client in (hub, *agents.values()):
            await client.close()
    return out


@needs_server
def test_live_flag_on_and_off_grant_the_same_rights(tmp_path):
    results = {}
    for mode in ("static", "callout"):
        (d := tmp_path / mode).mkdir()
        seeds, users = users_for(d)
        make_service_key(d / "keys", "gateway")
        seeds["gateway"], seeds["stranger"] = d / "keys" / "gateway.nk", d / "stranger.nk"
        seeds["stranger"].write_text(new_user_key()[0])
        node_seed, node_key = new_user_key()
        callout = callout_keys(d / "nats") if mode == "callout" else None
        current = list(users)
        steps = {"admit bbb": [users[0], replace(users[1], admitted=True)], "remove aaa": [replace(users[1], admitted=True)]}

        def write(agents):
            (d / "nats-accounts.conf").write_text(render_accounts(
                [NodeAccount("n1", node_key)], load_service_keys(d / "keys"), 0, agents, callout))

        def change(step):
            current[:] = steps[step]
            write(current)
            broker.hub.send_signal(signal.SIGHUP)

        async def run():
            service = CalloutService(broker.url, d / "nats", lambda: current) if callout else None
            if service:
                await service.start()
                await asyncio.sleep(0.5)
            result = await probe(broker, seeds, change, reconnect_on_admission=callout is not None)
            if service:  # with the callout down agents cannot sign in; the hub and the nodes still can
                await service.stop()
                result["down"] = (await refused(broker.url, seeds["bbb"]), not await refused(broker.url, seeds["gateway"]),
                                  await broker.leaf_linked())
            return result
        write(users)
        broker = Broker(d)
        try:
            broker.start(node_seed)
            results[mode] = asyncio.run(run())
        finally:
            broker.stop()
    static, called = results["static"], results["callout"]
    assert static == {"leaf_linked": True, "aaa_mcp": True, "aaa_install": True, "aaa_answers": True,
                      "aaa_event_refused": True, "bbb_mcp": True, "bbb_install": False, "bbb_answers": False,
                      "bbb_event_refused": True, "unknown_refused": True, "bbb_admitted_answers": True,
                      "bbb_reconnected": False, "aaa_removed_closed": True, "aaa_removed_refused": True,
                      "leaf_linked_after": True}
    assert called.pop("down") == (True, True, True)
    # The one difference: nats-server 2.15.3 cannot ask the callout again for one client, so an AGENTS change makes
    # every connected agent sign in again (with the same rights) instead of updating it in place (MH-15 kicks one).
    assert called.pop("bbb_reconnected") is True and static.pop("bbb_reconnected") is False
    assert called == static


@pytest.fixture
def callout_app(net_settings, clock):  # noqa: F811
    fab = replace(net_settings.sections["fabric"], nats_auth_callout=True)
    settings = replace(net_settings, sections={**net_settings.sections, "fabric": fab})
    return TestClient(create_app(settings, clock=clock, executor=ScriptedExecutor()))


@needs_server
def test_live_flag_on_through_the_gateway_and_stop_everything_is_confirmed(callout_app, tmp_path, monkeypatch):
    gw, fabric = callout_app.app.state.gateway, fabric_of(callout_app)
    assert any(isinstance(getattr(hook, "__self__", None), CalloutService) for hook in gw._startup)  # wired
    make_service_key(tmp_path / "keys", "gateway")
    fabric.d.fabric = replace(fabric.d.fabric, nats_service_keys=tmp_path / "keys")
    seeds, users = users_for(tmp_path, admitted=(), pending=("aaa", "bbb"))
    for user in users:
        assert callout_app.put(f"/v1/agents/{user.principal_id}/nats-key", headers=OWNER, json={"nkey": user.nkey}).status_code == 200
    path = fabric.d.fabric.nats_accounts_file
    assert path.read_text().count("authorization {auth_callout") == 1
    broker = Broker(tmp_path, include=str(path.relative_to(tmp_path)))
    callout_app.app.state.stop.monitor_url = f"http://127.0.0.1:{broker.http}"
    original = fabric.write_accounts

    def reload_on_write(**options):
        changed = original(**options)
        if changed:
            broker.hub.send_signal(signal.SIGHUP)
        return changed
    monkeypatch.setattr(fabric, "write_accounts", reload_on_write)

    async def verify():
        service = CalloutService(broker.url, path.parent, fabric.broker_agents)
        await service.start()
        await asyncio.sleep(0.5)
        closed = {token: asyncio.Event() for token in seeds}
        clients = [await connect(broker.url, seeds[t], allow_reconnect=False, closed_cb=setter(closed[t]))
                   for t in seeds]
        try:
            stop = await asyncio.to_thread(callout_app.put, "/v1/agents/kill-switch", headers=OWNER, json={"on": True})
            assert stop.status_code == 200 and stop.json()["broker_cutoff_confirmed"] is True
            for token in seeds:
                await asyncio.wait_for(closed[token].wait(), timeout=2)
                assert await refused(broker.url, seeds[token])  # the callout refuses a stopped agent
            assert "  AGENTS: {" in path.read_text()  # the account stays with the callout on
        finally:
            for client in clients:
                await client.close()
            await service.stop()
    try:
        broker.start()
        asyncio.run(verify())
    finally:
        broker.stop()
