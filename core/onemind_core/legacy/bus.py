# SPDX-License-Identifier: Apache-2.0
"""Synadia Agent Protocol on the trusted hub account."""

import asyncio
import json
from contextlib import aclosing, suppress
from datetime import UTC, datetime
from uuid import uuid4

from nats.errors import Error as NatsError

from .model import ModelError

PREFIX = "legacy.system.default"
PROMPT = f"agents.prompt.{PREFIX}"
STATUS = f"agents.status.{PREFIX}"
HEARTBEAT = f"agents.hb.{PREFIX}"
TURN_HEADER = "OneMind-Legacy-Turn"
HEARTBEAT_INTERVAL_S = 30


def wire(kind, data):
    return json.dumps({"type": kind, "data": data}, ensure_ascii=False).encode()


class LegacyBus:
    def __init__(self, bus):
        self.bus = bus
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
            return json.dumps({"agent": "legacy", "owner": "system", "instance_id": self.instance_id,
                               "ts": datetime.now(UTC).isoformat(), "interval_s": HEARTBEAT_INTERVAL_S,
                               "protocol_version": "0.3", "capabilities": ["chat"]}).encode()

        async def get_status(msg):
            if msg.reply and not msg.data:
                await nc.publish(msg.reply, payload())

        subscriptions = [
            await nc.subscribe(PROMPT, cb=self.reply),
            await nc.subscribe(STATUS, cb=get_status),
        ]
        try:
            await nc.flush()
            self.ready = nc
            while True:
                if nc.is_connected:
                    await nc.publish(HEARTBEAT, payload())
                await asyncio.sleep(HEARTBEAT_INTERVAL_S)
        finally:
            self.ready = None
            for sub in subscriptions:
                with suppress(Exception):
                    await sub.unsubscribe()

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

    async def turn(self, events):
        nc = self.ready
        # On unsigned development brokers there is no account boundary for private replies.
        if nc is None or not nc.is_connected or self.bus.nkey_seed is None:
            async with aclosing(events):
                async for event in events:
                    yield event
            return
        ticket, inbox = uuid4().hex, nc.new_inbox()
        sub = await nc.subscribe(inbox)
        key, task = (ticket, inbox), []
        self.pending[key] = (events, task)
        try:
            body = b'{"prompt":"Run authorized Legacy turn"}'
            # MH-4: every prompt the hub sends carries the gateway's signed Agent-Sender (§13.5).
            await nc.publish(PROMPT, body, reply=inbox,
                             headers={TURN_HEADER: ticket, **self.bus.sender_headers(PROMPT, body)})
            async with asyncio.timeout(115):
                while True:
                    msg = await sub.next_msg(timeout=110)
                    if msg.headers and msg.headers.get("Nats-Service-Error-Code"):
                        raise ModelError
                    if not msg.data:
                        return
                    frame = json.loads(msg.data)
                    if frame["type"] == "response":
                        yield {"type": "text", "text": frame["data"]["text"]}
                    elif isinstance(frame["data"], dict):
                        yield frame["data"]
        except (NatsError, TimeoutError, ValueError, KeyError) as error:
            raise ModelError from error
        finally:
            self.pending.pop(key, None)
            if task and not task[0].done():
                task[0].cancel()
            await sub.unsubscribe()
