# SPDX-License-Identifier: Apache-2.0
"""Synadia Agent Protocol on the trusted hub account."""

import asyncio
import json
from contextlib import aclosing, suppress
from datetime import UTC, datetime
from uuid import uuid4

from anyio import CancelScope
from nats.errors import Error as NatsError
from nats.micro import ServiceConfig, add_service
from nats.micro.service import EndpointConfig

from .model import ModelError

PREFIX = "legacy.system.default"
PROMPT = f"agents.prompt.{PREFIX}"
STATUS = f"agents.status.{PREFIX}"
HEARTBEAT = f"agents.hb.{PREFIX}"
TURN_HEADER = "OneMind-Legacy-Turn"
HEARTBEAT_INTERVAL_S = 30
SERVICE = "agents"  # core-protocol section 3: the micro service name callers look up with $SRV.INFO.agents
SESSION = PREFIX.rsplit(".", 1)[-1]
PROTOCOL_VERSION = "0.3"
# Legacy takes no caller text: the hub's one fixed trigger is bound to a ticket, and unticketed prompts get 403.
# So the endpoint declares what it enforces. "signed" waits for the hub to sign its prompts (MH-4).
MIN_SENDER_TRUST = "any"
PROMPT_METADATA = {"max_payload": "1KB", "attachments_ok": "false", "min_sender_trust": MIN_SENDER_TRUST}


def wire(kind, data):
    return json.dumps({"type": kind, "data": data}, ensure_ascii=False).encode()


class LegacyBus:
    def __init__(self, bus, runs=None):
        self.bus = bus
        self.runs = runs  # MH-13: the AGENT_RUNS ledger, or None
        self.task = None
        self.ready = None
        self.pending = {}
        self.instance_id = uuid4().hex

    def start(self):
        if self.bus.url:
            self.task = asyncio.create_task(self.run(), name="legacy-agent-protocol")

    async def stop(self):
        if self.task:
            self.task.cancel()
            with suppress(asyncio.CancelledError):
                await self.task

    async def run(self):
        while not self.bus.connected:
            await asyncio.sleep(0.5)
        nc = self.bus.nc
        def payload():
            return json.dumps({"agent": "legacy", "owner": "system", "session": SESSION,
                               "instance_id": self.instance_id,
                               "ts": datetime.now(UTC).isoformat(), "interval_s": HEARTBEAT_INTERVAL_S,
                               "protocol_version": PROTOCOL_VERSION, "capabilities": ["chat"],
                               "endpoints": {"status": {"subject": STATUS},
                                             "prompt": {"subject": PROMPT, "metadata": PROMPT_METADATA}}}).encode()

        async def get_status(request):
            if request._msg.reply and not request.data:
                await request.respond(payload())

        async def get_prompt(request):
            await self.reply(request._msg)

        service = await add_service(nc, ServiceConfig(
            name=SERVICE, version="1.0.0", description="OneMind Legacy",
            metadata={"agent": "legacy", "owner": "system", "session": SESSION,
                      "protocol_version": PROTOCOL_VERSION}))
        await service.add_endpoint(EndpointConfig(
            name="prompt", subject=PROMPT, handler=get_prompt, queue_group="agents", metadata=PROMPT_METADATA))
        await service.add_endpoint(EndpointConfig(
            name="status", subject=STATUS, handler=get_status, queue_group="agents"))
        try:
            await nc.flush()
            self.ready = nc
            while True:
                if nc.is_connected:
                    await nc.publish(HEARTBEAT, payload())
                await asyncio.sleep(HEARTBEAT_INTERVAL_S)
        finally:
            self.ready = None
            with suppress(Exception):
                await service.stop()

    async def reply(self, msg):
        if not msg.reply:
            return
        nc = self.bus.nc
        key = ((msg.headers or {}).get(TURN_HEADER), msg.reply)
        claimed = self.pending.pop(key, None)
        if claimed is None:
            await nc.publish(msg.reply, b"", headers={
                "Nats-Service-Error-Code": "403", "Nats-Service-Error": "Use authenticated Legacy chat"})
            await nc.publish(msg.reply, b"")
            return
        events, task = claimed
        child = asyncio.create_task(self.forward(nc, msg.reply, events))
        task.append(child)
        try:
            await child
        except asyncio.CancelledError:
            if asyncio.current_task().cancelling():
                raise

    async def forward(self, nc, inbox, events):
        await nc.publish(inbox, wire("status", "ack"))
        try:
            async with aclosing(events):
                async for event in events:
                    if event["type"] == "text":
                        await nc.publish(inbox, wire("response", {"text": event["text"]}))
                    else:
                        await nc.publish(inbox, wire("status", event))
        finally:
            if nc.is_connected:
                await nc.publish(inbox, b"")

    async def _close_run(self, ticket, chunks, size, outcome, reason):
        await self.runs.record("legacy", ticket, "chunk", {"chunks": chunks, "characters": size})
        await self.runs.finish("legacy", ticket, outcome, reason)

    async def turn(self, events):
        nc = self.ready
        # On unsigned development brokers there is no account boundary for private replies.
        if nc is None or not nc.is_connected or self.bus.nkey_seed is None:
            async with aclosing(events):
                async for event in events:
                    yield event
            return
        ticket, inbox = uuid4().hex, nc.new_inbox()
        chunks = size = 0
        outcome, reason = "failed", ""
        sub = await nc.subscribe(inbox)
        key, task = (ticket, inbox), []
        self.pending[key] = (events, task)
        try:
            body = b'{"prompt":"Run authorized Legacy turn"}'
            # MH-4: every prompt the hub sends carries the gateway's signed Agent-Sender (§13.5).
            sender = self.bus.sender_headers(PROMPT, body)
            if self.runs is not None:  # ledger first: a crash after the send must leave an open run to fail
                await self.runs.start("legacy", ticket, subject=PROMPT, payload=body, sender=sender.get("Agent-Sender"))
            await nc.publish(PROMPT, body, reply=inbox, headers={TURN_HEADER: ticket, **sender})
            async with asyncio.timeout(115):
                while True:
                    msg = await sub.next_msg(timeout=110)
                    if msg.headers and msg.headers.get("Nats-Service-Error-Code"):
                        raise ModelError
                    if not msg.data:
                        outcome = "completed"
                        return
                    frame = json.loads(msg.data)
                    if frame["type"] == "response":
                        chunks, size = chunks + 1, size + len(frame["data"]["text"])
                        yield {"type": "text", "text": frame["data"]["text"]}
                    elif isinstance(frame["data"], dict):
                        yield frame["data"]
        except (NatsError, TimeoutError, ValueError, KeyError) as error:
            reason = error.__class__.__name__
            raise ModelError from error
        except ModelError:
            reason = "agent_error"
            raise
        except BaseException:  # the caller stopped reading, or the task was cancelled
            reason = "interrupted"
            raise
        finally:
            self.pending.pop(key, None)
            with CancelScope(shield=True):
                try:
                    if task and not task[0].done():
                        task[0].cancel()
                        with suppress(asyncio.CancelledError):
                            await task[0]
                finally:
                    try:
                        if self.runs is not None and ticket in self.runs.live:
                            # The ledger keeps counts without chat text.
                            await self._close_run(ticket, chunks, size, outcome, reason)
                    finally:
                        await sub.unsubscribe()
