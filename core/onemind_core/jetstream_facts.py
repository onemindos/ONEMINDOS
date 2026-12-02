# SPDX-License-Identifier: Apache-2.0
"""One live SSE reader per broker stream, with audit sequence order across both."""
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from collections.abc import Callable

from nats.js.api import ConsumerConfig, DeliverPolicy

from .audit import AUDIT_SUBJECT
from .bus import NatsBus
from .events import EVENT_SCHEMA, SUBJECT_PREFIX
from .fanout import AuditPump

log = logging.getLogger("onemind.jetstream_facts")

STREAMS = (("ONEMIND_AUDIT", AUDIT_SUBJECT), ("ONEMIND_EVENTS", SUBJECT_PREFIX + ">"))
PENDING_MAX = 1024
PENDING_BYTES = 16 * 1024 * 1024
MAX_FACT_BYTES = 1024 * 1024
JOIN_WAIT = 0.15        # EventHub appends the audit copy before publishing the event
GAP_WAIT = 1.5          # Give differently scheduled publishers time to deliver out of order
RETRY = 2.0


class JetStreamFacts:
    def __init__(self, pump: AuditPump, bus: NatsBus, audit_head: Callable[[], int]):
        self.pump, self.bus, self.audit_head = pump, bus, audit_head
        self.ready = False
        self._audit: dict[int, tuple[float, dict, int]] = {}
        self._events: dict[str, str] = {}
        self._bytes = 0

    def _decode(self, msg) -> dict | None:
        if len(msg.data) > MAX_FACT_BYTES or not self.bus.authentic_event(msg):
            return None
        try:
            body = json.loads(msg.data)
        except (ValueError, RecursionError):
            return None
        return body if isinstance(body, dict) else None

    async def on_audit(self, msg) -> None:
        rec = self._decode(msg)
        if not rec or type(seq := rec.get("seq")) is not int or seq <= self.pump.sequence or seq in self._audit:
            return
        if len(self._audit) >= PENDING_MAX or self._bytes + len(msg.data) > PENDING_BYTES:
            return  # the audit gap recovery will fill from the durable log
        now = asyncio.get_running_loop().time()
        self._audit[seq] = (now + JOIN_WAIT, rec, len(msg.data))
        self._bytes += len(msg.data)
        self._drain(now)

    async def on_event(self, msg) -> None:
        env = self._decode(msg)
        if not env or env.get("schema") != EVENT_SCHEMA:
            return
        event_id, event_type = env.get("id"), env.get("type")
        if not isinstance(event_id, str) or not isinstance(event_type, str) or msg.subject != SUBJECT_PREFIX + event_type:
            return
        self._events[event_id] = event_type
        if len(self._events) > PENDING_MAX:
            del self._events[next(iter(self._events))]
        self._drain(asyncio.get_running_loop().time())

    def _drain(self, now: float) -> None:
        if not self.ready:
            return
        cursor = self.pump.sequence
        while entry := self._audit.get(cursor + 1):
            deadline, rec, size = entry
            event_id = (rec.get("data") or {}).get("event_id")
            if event_id:
                if self._events.get(event_id) == rec.get("event"):
                    self._events.pop(event_id, None)
                elif now < deadline:
                    break
            cursor += 1
            self.pump.broker_fact(rec)
            del self._audit[cursor]
            self._bytes -= size

    def _discard_past(self) -> None:
        cursor = self.pump.sequence
        for seq in [seq for seq in self._audit if seq <= cursor]:
            self._bytes -= self._audit.pop(seq)[2]

    async def run(self, streams_ready: Callable[[], bool]) -> None:
        """Recreate both bounded consumers after reconnect; the file covers any gap meanwhile."""
        loop = asyncio.get_running_loop()
        subscriptions = []
        seen = gap = None
        next_try = 0.0

        async def close() -> None:
            self.ready = False
            self.pump.stop_broker()
            self._audit.clear()
            self._events.clear()
            self._bytes = 0
            while subscriptions:
                sub = subscriptions.pop()
                with contextlib.suppress(Exception):
                    await sub.unsubscribe()

        try:
            while True:
                now = loop.time()
                nc = self.bus.nc if self.bus.connected and streams_ready() else None
                key = (id(nc), nc.stats.get("reconnects", 0)) if nc is not None else None
                if key != seen:
                    if seen is not None:
                        await close()
                    seen = gap = None
                    if nc is not None and now >= next_try:
                        try:
                            js = nc.jetstream(timeout=2)
                            for (stream, subject), callback in zip(STREAMS, (self.on_audit, self.on_event), strict=True):
                                sub = await js.subscribe(
                                    subject, stream=stream, cb=callback, ordered_consumer=True,
                                    config=ConsumerConfig(deliver_policy=DeliverPolicy.NEW, inactive_threshold=30),
                                    pending_msgs_limit=PENDING_MAX, pending_bytes_limit=PENDING_BYTES,
                                )
                                subscriptions.append(sub)
                        except Exception as exc:
                            await close()
                            next_try = loop.time() + RETRY
                            log.warning("JetStream feed unavailable (%s); reading the audit log", type(exc).__name__)
                        else:
                            self.pump.start_broker(self.audit_head())
                            self._discard_past()
                            self.ready, seen = True, key
                if self.ready:
                    self._drain(now)
                    head, cursor = self.audit_head(), self.pump.sequence
                    if head <= cursor:
                        gap = None
                    elif gap is None:
                        gap = now
                    elif now - gap >= GAP_WAIT:
                        await asyncio.to_thread(self.pump.recover, head)
                        self._discard_past()
                        gap = None
                await asyncio.sleep(JOIN_WAIT)
        finally:
            await close()
