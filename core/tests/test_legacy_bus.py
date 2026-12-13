# SPDX-License-Identifier: Apache-2.0
"""Legacy's prompt boundary and streaming frames on an isolated NATS broker."""

import asyncio
import json
import shutil
import socket
import subprocess
import time
from contextlib import aclosing
from datetime import UTC, datetime

import pytest
from nats.errors import Error as NatsError

from onemind_core.agent_identity import SENDER_HEADER, SenderVerifier
from onemind_core.bus import NatsBus, SeedClient
from onemind_core.legacy.bus import (
    HEARTBEAT,
    PROMPT,
    SESSION,
    STATUS,
    TURN_HEADER,
    LegacyBus,
)
from onemind_core.natsconf import HUB_ACCOUNT, load_seed, load_service_keys, make_service_key, render_accounts
from onemind_core.nodes import NodeRegistry

NATS_SERVER = shutil.which("nats-server")


@pytest.fixture
def broker(tmp_path):
    keys = tmp_path / "keys"
    make_service_key(keys, "gateway")
    make_service_key(keys, "test-client")
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    config = tmp_path / "nats.conf"
    config.write_text(f"listen: 127.0.0.1:{port}\n" + render_accounts([], load_service_keys(keys)))
    with (tmp_path / "broker.log").open("w+") as log:
        with subprocess.Popen([NATS_SERVER, "-c", str(config)], stdout=log, stderr=log) as process:
            try:
                for _ in range(60):
                    try:
                        with socket.create_connection(("127.0.0.1", port), timeout=0.1):
                            break
                    except OSError:
                        if process.poll() is not None:
                            break
                        time.sleep(0.05)
                else:
                    pytest.fail("NATS server did not start")
                if process.poll() is not None:
                    log.seek(0)
                    pytest.fail(log.read())
                yield f"nats://127.0.0.1:{port}", keys
            finally:
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        process.kill()


@pytest.mark.skipif(NATS_SERVER is None, reason="nats-server is not installed")
def test_legacy_bus_rejects_unbound_prompts_and_streams_authorized_turns(broker):
    url, keys = broker

    async def scenario():
        gateway = NatsBus(url, NodeRegistry(lambda: datetime.now(UTC)), keys / "gateway.nk")
        legacy = LegacyBus(gateway)
        observer = SeedClient()
        await observer.connect(url, nkeys_seed=str(keys / "test-client.nk"), allow_reconnect=False)
        try:
            heartbeats = await observer.subscribe(HEARTBEAT)
            await observer.flush()
            await gateway.start()
            legacy.start()
            heartbeat = json.loads((await heartbeats.next_msg(timeout=5)).data)
            status = json.loads((await observer.request(STATUS, b"", timeout=2)).data)
            assert heartbeat["agent"] == status["agent"] == "legacy"
            assert heartbeat["capabilities"] == status["capabilities"] == ["chat"]
            assert heartbeat["interval_s"] == status["interval_s"] == 30
            assert heartbeat["instance_id"] == status["instance_id"]
            assert heartbeat["session"] == status["session"] == SESSION == "default"
            assert heartbeat["endpoints"] == status["endpoints"]
            assert heartbeat["endpoints"]["status"] == {"subject": STATUS}
            prompt_endpoint = heartbeat["endpoints"]["prompt"]
            assert prompt_endpoint["subject"] == PROMPT
            assert prompt_endpoint["metadata"] == {
                "max_payload": "1KB", "attachments_ok": "false", "min_sender_trust": "any"}

            # Callers find Legacy the way they find any agent: $SRV.INFO.agents.
            info = json.loads((await observer.request("$SRV.INFO.agents", b"", timeout=2)).data)
            assert info["name"] == "agents" and info["type"] == "io.nats.micro.v1.info_response"
            assert info["metadata"] == {
                "agent": "legacy", "owner": "system", "session": "default", "protocol_version": "0.3"}
            endpoints = {e["name"]: e for e in info["endpoints"]}
            assert endpoints["prompt"]["subject"] == PROMPT
            assert endpoints["prompt"]["queue_group"] == "agents"
            assert endpoints["prompt"]["metadata"] == prompt_endpoint["metadata"]
            assert endpoints["status"]["subject"] == STATUS
            ping = json.loads((await observer.request("$SRV.PING.agents", b"", timeout=2)).data)
            assert ping["id"] == info["id"]

            inbox = observer.new_inbox()
            denied = await observer.subscribe(inbox)
            await observer.publish(PROMPT, b'{"prompt":"read a private record"}', reply=inbox,
                                   headers={TURN_HEADER: "unbound"})
            error = await denied.next_msg(timeout=2)
            assert error.headers["Nats-Service-Error-Code"] == "403"
            end = await denied.next_msg(timeout=2)
            assert end.data == b"" and not end.headers

            inboxes = await observer.subscribe("_INBOX.>")
            prompts = await observer.subscribe(PROMPT)
            await observer.flush()
            release_second_chunk = asyncio.Event()

            async def fake_model_events():
                yield {"type": "text", "text": "first "}
                await release_second_chunk.wait()
                yield {"type": "text", "text": "second"}

            async with asyncio.timeout(5), aclosing(legacy.turn(fake_model_events())) as stream:
                assert await anext(stream) == {"type": "text", "text": "first "}
                # MH-4: the prompt the hub sent is signed by the gateway's own key (Agent-Sender, §13.5).
                sent = await prompts.next_msg(timeout=2)
                sender = SenderVerifier(lambda: datetime.now(UTC)).classify(
                    sent.headers[SENDER_HEADER], PROMPT, sent.data, user=load_seed(keys / "gateway.nk")[0])
                assert (sender.trust, sender.account) == ("verified", HUB_ACCOUNT)
                ack = await inboxes.next_msg(timeout=2)
                assert json.loads(ack.data) == {"type": "status", "data": "ack"}
                first = await inboxes.next_msg(timeout=2)
                assert json.loads(first.data) == {"type": "response", "data": {"text": "first "}}
                release_second_chunk.set()
                assert await anext(stream) == {"type": "text", "text": "second"}
                second = await inboxes.next_msg(timeout=2)
                assert json.loads(second.data) == {"type": "response", "data": {"text": "second"}}
                end = await inboxes.next_msg(timeout=2)
                assert end.data == b"" and not end.headers
                assert ack.subject == first.subject == second.subject == end.subject
                with pytest.raises(StopAsyncIteration):
                    await anext(stream)

            closed = asyncio.Event()

            async def stopped_events():
                try:
                    yield {"type": "text", "text": "partial"}
                    await asyncio.Future()
                finally:
                    closed.set()

            async with asyncio.timeout(5), aclosing(legacy.turn(stopped_events())) as stream:
                assert await anext(stream) == {"type": "text", "text": "partial"}
            assert closed.is_set()
            assert not legacy.pending
        finally:
            await legacy.stop()
            await gateway.stop()
            await observer.close()

    asyncio.run(scenario())


@pytest.mark.skipif(NATS_SERVER is None, reason="nats-server is not installed")
def test_legacy_service_leaves_discovery_when_stopped(broker):
    url, keys = broker

    async def scenario():
        gateway = NatsBus(url, NodeRegistry(lambda: datetime.now(UTC)), keys / "gateway.nk")
        legacy = LegacyBus(gateway)
        observer = SeedClient()
        await observer.connect(url, nkeys_seed=str(keys / "test-client.nk"), allow_reconnect=False)
        try:
            await gateway.start()
            legacy.start()
            for _ in range(50):
                if legacy.ready is not None:
                    break
                await asyncio.sleep(0.1)
            assert legacy.ready is not None
            await observer.request("$SRV.INFO.agents", b"", timeout=2)
            await legacy.stop()
            with pytest.raises(NatsError):
                await observer.request("$SRV.INFO.agents", b"", timeout=1)
        finally:
            await legacy.stop()
            await gateway.stop()
            await observer.close()

    asyncio.run(scenario())
