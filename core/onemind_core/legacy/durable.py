# SPDX-License-Identifier: Apache-2.0
"""MH-18: a Legacy turn that survives a gateway restart, kept in JetStream KV.

In plain words: a turn is a loop of steps: ask the model, then file any request it makes, and ask again.
Each finished step is written to the KV bucket LEGACY_TURNS under the turn's id. When the same turn
runs again after a crash (the client retries with the same Idempotency-Key) the driver replays the
recorded steps instead of doing them again:

- a model step is stored once its answer is complete, so a replay never calls the model again;
- a request step is stored as `begun` before the request is filed and `done` with its reply after it.
  A step found `begun` with no reply is never repeated (the gateway cannot know if it was filed, and
  a repeat could file a second approval): the model is told the outcome is unknown.

Never in the way: with no message bus, or when KV cannot be read or written, the turn runs as it did
before and is simply not resumable. Records hold the model's text and the request's arguments, and
expire after a day, like any KV bucket with a TTL.
"""

from __future__ import annotations

import hashlib
import json
import logging
from typing import Any

log = logging.getLogger("onemind.legacy.durable")

BUCKET = "LEGACY_TURNS"
TTL_S = 24 * 3600
MAX_BYTES = 16 * 1024 * 1024
UNKNOWN = {"error": "This request may or may not have been filed before a restart, and was not repeated."}


def turn_id(conversation: str, key: str) -> str:
    """A KV-safe id for one turn: the same conversation and Idempotency-Key always give the same id."""
    return hashlib.sha256(f"{conversation}\0{key}".encode()).hexdigest()[:32]


class TurnJournal:
    """One turn's recorded steps. Every method is safe to call with KV down: it reports nothing recorded."""

    def __init__(self, bus):
        self.bus = bus
        self._kv = None

    async def _bucket(self):
        if self._kv is None:
            nc = self.bus.nc if self.bus.connected else None
            if nc is None:
                return None
            from nats.js.api import KeyValueConfig, StorageType
            from nats.js.errors import BucketNotFoundError

            js = nc.jetstream()
            try:
                self._kv = await js.key_value(BUCKET)
            except BucketNotFoundError:
                self._kv = await js.create_key_value(KeyValueConfig(
                    bucket=BUCKET, history=1, ttl=TTL_S, max_bytes=MAX_BYTES, storage=StorageType.FILE))
        return self._kv

    async def get(self, turn: str, step: str) -> dict[str, Any] | None:
        try:
            kv = await self._bucket()
            if kv is None:
                return None
            from nats.js.errors import KeyNotFoundError

            try:
                entry = await kv.get(f"{turn}.{step}")
            except KeyNotFoundError:
                return None
            value = json.loads(entry.value)
            return value if isinstance(value, dict) else None
        except Exception as exc:
            log.info("legacy turn step not read (%s)", exc.__class__.__name__)
            self._kv = None
            return None

    async def put(self, turn: str, step: str, value: dict[str, Any], *, first: bool = False) -> bool:
        """Store a step. `first` only creates it: False when it already exists, so a begin is never overwritten."""
        try:
            kv = await self._bucket()
            if kv is None:
                return False
            data = json.dumps(value, separators=(",", ":"), ensure_ascii=False).encode()
            if first:
                await kv.create(f"{turn}.{step}", data)
            else:
                await kv.put(f"{turn}.{step}", data)
            return True
        except Exception as exc:
            log.info("legacy turn step not stored (%s)", exc.__class__.__name__)
            return False
