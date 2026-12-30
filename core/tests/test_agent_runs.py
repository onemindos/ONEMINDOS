# SPDX-License-Identifier: Apache-2.0
"""MH-13: the AGENT_RUNS ledger (agent_runs.py), on a real nats-server with the hub's account block.

The stream, the signing, the history and the restart sweep are proved against a real JetStream
(skipped when `nats-server` is not installed); the route is proved on the gateway without NATS.
"""

import asyncio
import json
import shutil
import socket
import subprocess
import time
from contextlib import aclosing
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from onemind_core import agent_runs, jetstream
from onemind_core.agent_identity import SENDER_HEADER, parse_header
from onemind_core.app import create_app
from onemind_core.bus import NatsBus
from onemind_core.legacy.bus import PROMPT, LegacyBus
from onemind_core.natsconf import load_service_keys, make_service_key, render_accounts
from onemind_core.nodes import NodeRegistry

NATS_SERVER = shutil.which("nats-server")
needs_server = pytest.mark.skipif(NATS_SERVER is None, reason="nats-server is not installed")
OWNER = {"Authorization": "Bearer dev-owner-token-change-me"}


# ---------------------------------------------------------------- the stream is in the plan
def test_the_ledger_is_a_core_stream_inside_the_budget():
    p = jetstream.plan(jetstream.CAP_MIN_BYTES)
    s = next(s for s in p.streams if s.name == agent_runs.STREAM)
    assert s.subjects == ("onemind.agentrun.>",) or all(x.startswith("onemind.agentrun.") for x in s.subjects)
    assert s.deny_delete and s.deny_purge and s.max_age_s and s.max_bytes > 0
    assert p.reserved_bytes <= p.budget_bytes
    assert s.to_json()["storage"] == "file"


# ---------------------------------------------------------------- a real hub
@pytest.fixture
def hub(tmp_path):
    keys = tmp_path / "keys"
    make_service_key(keys, "gateway")
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    conf = tmp_path / "nats.conf"
    conf.write_text(f'listen: 127.0.0.1:{port}\njetstream {{\n  store_dir: "{tmp_path / "js"}"\n  max_file_store: {jetstream.CAP_MIN_BYTES}\n'
                    f'  max_memory_store: 0\n}}\n' + render_accounts([], load_service_keys(keys), jetstream_max_bytes=jetstream.CAP_MIN_BYTES))
    with subprocess.Popen([NATS_SERVER, "-c", str(conf)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as proc:
        try:
            for _ in range(100):
                with socket.socket() as s:
                    if s.connect_ex(("127.0.0.1", port)) == 0:
                        break
                time.sleep(0.05)
            else:
                pytest.fail("nats-server did not start")
            yield f"nats://127.0.0.1:{port}", keys
        finally:
            proc.terminate()
            proc.wait(5)


async def connected_bus(url, keys):
    bus = NatsBus(url, NodeRegistry(lambda: datetime.now(UTC)), keys / "gateway.nk")
    await bus.start()
    for _ in range(100):
        if bus.connected:
            break
        await asyncio.sleep(0.05)
    assert bus.connected
    await jetstream.ensure(bus.nc.jetstream(), jetstream.plan(jetstream.CAP_MIN_BYTES))
    return bus


@needs_server
def test_records_are_signed_deduplicated_and_read_back_as_runs(hub):
    url, keys = hub

    async def scenario():
        bus = await connected_bus(url, keys)
        try:
            runs = agent_runs.AgentRuns(bus)
            sender = bus.sender_headers(PROMPT, b'{"prompt":"hi"}')[SENDER_HEADER]
            assert await runs.start("legacy", "run1", subject=PROMPT, payload=b'{"prompt":"hi"}', sender=sender)
            assert await runs.record("legacy", "run1", "chunk", {"chunks": 2, "characters": 11})
            assert await runs.finish("legacy", "run1", "completed")
            assert await runs.start("legacy", "run2", subject=PROMPT, payload=b"{}", sender=None)
            assert await runs.start("other", "run3", subject="agents.prompt.x", payload=b"{}", sender=None)
            assert "run1" not in runs.live and "run2" in runs.live

            hist = await runs.history("legacy")
            assert hist["state"] == "ready"
            assert [r["run_id"] for r in hist["runs"]] == ["run2", "run1"]          # newest first, one agent only
            done = hist["runs"][1]
            assert (done["state"], [r["kind"] for r in done["records"]]) == ("completed", ["prompt", "chunk", "outcome"])
            assert {r["signature"] for r in done["records"]} == {"verified"}
            prompt = done["records"][0]["detail"]
            assert prompt["payload"] == '{"prompt":"hi"}' and parse_header(prompt["sender"])["sub"] == PROMPT
            assert hist["runs"][0]["state"] == "running"

            # Nats-Msg-Id is the nonce of the record's own signature, so a retry is stored once.
            js = bus.nc.jetstream()
            msg = await js.get_msg(agent_runs.STREAM, seq=1)
            assert msg.headers["Nats-Msg-Id"] == parse_header(msg.headers[SENDER_HEADER])["nonce"]
            before = (await js.stream_info(agent_runs.STREAM)).state.messages
            ack = await js.publish(msg.subject, msg.data, headers=dict(msg.headers), stream=agent_runs.STREAM)
            assert ack.duplicate and (await js.stream_info(agent_runs.STREAM)).state.messages == before
        finally:
            await bus.stop()

    asyncio.run(scenario())


@needs_server
def test_a_tampered_record_reads_invalid_and_the_ledger_cannot_be_edited(hub):
    url, keys = hub

    async def scenario():
        bus = await connected_bus(url, keys)
        try:
            runs = agent_runs.AgentRuns(bus)
            await runs.start("legacy", "run1", subject=PROMPT, payload=b"{}", sender=None)
            js = bus.nc.jetstream()
            real = await js.get_msg(agent_runs.STREAM, seq=1)
            forged = json.loads(real.data) | {"run_id": "forged"}
            await js.publish(real.subject, json.dumps(forged).encode(), headers=dict(real.headers) | {"Nats-Msg-Id": "forged"})  # the old signature
            await js.publish("onemind.agentrun.legacy.prompt", json.dumps(forged | {"run_id": "bare"}).encode())
            by_id = {r["run_id"]: r for r in (await runs.history("legacy"))["runs"]}
            assert by_id["run1"]["records"][0]["signature"] == "verified"
            assert by_id["forged"]["records"][0]["signature"] == "invalid"
            assert by_id["bare"]["records"][0]["signature"] == "unsigned"
            with pytest.raises(Exception):
                await js.delete_msg(agent_runs.STREAM, 1)
            with pytest.raises(Exception):
                await js.purge_stream(agent_runs.STREAM)
        finally:
            await bus.stop()

    asyncio.run(scenario())


@needs_server
def test_after_a_restart_an_open_run_is_failed_and_never_retried(hub):
    url, keys = hub

    async def scenario():
        bus = await connected_bus(url, keys)
        try:
            before = agent_runs.AgentRuns(bus)             # the process that crashed mid-run
            await before.start("legacy", "open", subject=PROMPT, payload=b"{}", sender=None)
            await before.start("legacy", "closed", subject=PROMPT, payload=b"{}", sender=None)
            await before.finish("legacy", "closed", "completed")
            sent = (await bus.nc.jetstream().stream_info(agent_runs.STREAM)).state.messages

            after = agent_runs.AgentRuns(bus)              # the new process
            await after.start("legacy", "fresh", subject=PROMPT, payload=b"{}", sender=None)
            assert await after.fail_open() == 1
            by_id = {r["run_id"]: r for r in (await after.history("legacy"))["runs"]}
            assert (by_id["open"]["state"], by_id["open"]["reason"]) == ("failed", agent_runs.RESTART_REASON)
            assert by_id["closed"]["state"] == "completed" and by_id["fresh"]["state"] == "running"
            # Only an outcome was added: no prompt went out again, so no side effect could repeat.
            kinds = [r["kind"] for r in by_id["open"]["records"]]
            assert kinds == ["prompt", "outcome"]
            assert (await bus.nc.jetstream().stream_info(agent_runs.STREAM)).state.messages == sent + 2
            assert await after.fail_open() == 0            # idempotent
        finally:
            await bus.stop()

    asyncio.run(scenario())


@needs_server
def test_a_legacy_turn_writes_its_run_to_the_ledger(hub):
    url, keys = hub

    async def scenario():
        bus = await connected_bus(url, keys)
        legacy = LegacyBus(bus, agent_runs.AgentRuns(bus))
        legacy.start()
        try:
            for _ in range(100):
                if legacy.ready is not None:
                    break
                await asyncio.sleep(0.05)

            async def model():
                yield {"type": "text", "text": "hello "}
                yield {"type": "text", "text": "world"}

            async with aclosing(legacy.turn(model())) as stream:
                assert [e["text"] async for e in stream] == ["hello ", "world"]
            [run] = (await legacy.runs.history("legacy"))["runs"]
            assert run["state"] == "completed" and run["records"][1]["detail"] == {"chunks": 2, "characters": 11}
            assert "hello" not in json.dumps(run["records"][1:])       # counts only, never the chat text
            assert run["records"][0]["detail"]["sender"] and run["records"][0]["signature"] == "verified"

            subscriptions = set(bus.nc._subs)

            async def broken_on_stop():
                try:
                    yield {"type": "text", "text": "partial"}
                    await asyncio.Future()
                finally:
                    raise RuntimeError("model stream failed to close")

            with pytest.raises(RuntimeError, match="model stream failed to close"):
                async with asyncio.timeout(5), aclosing(legacy.turn(broken_on_stop())) as stream:
                    assert await anext(stream) == {"type": "text", "text": "partial"}
            history = (await legacy.runs.history("legacy"))["runs"]
            [stopped] = [entry for entry in history if entry["run_id"] != run["run_id"]]
            assert (stopped["state"], stopped["reason"]) == ("failed", "interrupted")
            assert not legacy.runs.live
            assert set(bus.nc._subs) == subscriptions
        finally:
            await legacy.stop()
            await bus.stop()

    asyncio.run(scenario())


# ---------------------------------------------------------------- without NATS: honest and owner only
def test_history_is_off_without_nats_and_never_invented(settings):
    app = create_app(settings)
    with TestClient(app) as c:
        r = c.get("/v1/agents/legacy/runs", headers=OWNER)
        assert r.status_code == 200, r.text
        assert r.json() == {"state": "off", "runs": []}
        assert r.headers["cache-control"] == "no-store"
        assert c.get("/v1/agents/agent:legacy/runs", headers=OWNER).json() == {"state": "off", "runs": []}
        assert c.get("/v1/agents/Bad Name/runs", headers=OWNER).status_code == 422
        assert c.get("/v1/agents/legacy/runs").status_code == 401


def test_the_ledger_refuses_a_record_kind_it_does_not_know():
    runs = agent_runs.AgentRuns(type("B", (), {"connected": False, "nc": None})())
    with pytest.raises(ValueError):
        asyncio.run(runs.record("legacy", "r", "shell", {}))
    with pytest.raises(ValueError):
        asyncio.run(runs.finish("legacy", "r", "cancelled"))
