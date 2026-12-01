# SPDX-License-Identifier: Apache-2.0
"""Connect an agent with an NKey and answer the hub's Synadia protocol prompts."""

import asyncio
import json
import re
from collections.abc import AsyncIterator, Callable, Sequence
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import nats
import nkeys

from .tools import CredentialProvider, NatsTools, Tools, wait_for_approval, wait_for_nats_approval

INTERVAL_S = 30
PROMPT_BYTES = 16_384
REPLY_BYTES = 16_384
MAX_REPLY_FRAMES = 500
TOKEN = re.compile(r"[a-z0-9_-]{1,63}")
Handler = Callable[[str], AsyncIterator[str]]


@dataclass(frozen=True)
class Identity:
    agent: str
    owner: str
    session: str

    def __post_init__(self):
        if not all(TOKEN.fullmatch(value) for value in (self.agent, self.owner, self.session)):
            raise ValueError("Agent, owner and session must each be one NATS subject token")

    def subject(self, verb: str) -> str:
        return f"agents.{verb}.{self.agent}.{self.owner}.{self.session}"


def _json(value) -> bytes:
    return json.dumps(value, ensure_ascii=False).encode()


def _prompt(data: bytes) -> str:
    if len(data) > PROMPT_BYTES:
        raise ValueError
    text = data.decode().strip()
    if text.startswith("{"):
        envelope = json.loads(text)
        if not isinstance(envelope, dict) or envelope.get("attachments"):
            raise ValueError
        text = envelope.get("prompt", "")
    if not isinstance(text, str) or not text.strip():
        raise ValueError
    return text


class Agent:
    def __init__(self, nc, identity: Identity):
        self.nc = nc
        self.identity = identity
        self.instance_id = uuid4().hex
        self.capabilities = ()
        self._heartbeat = None
        self._serving = False
        self._announced = False
        self._tools: Tools | NatsTools | None = None
        self._prompt = None
        self._prompt_subscription = None
        self._activation_lock = asyncio.Lock()

    @classmethod
    async def connect(cls, url: str, *, seed: Path, identity: Identity, tls=None) -> "Agent":
        nc = await nats.connect(url, nkeys_seed=str(seed), inbox_prefix=f"_INBOX_{identity.agent}".encode(),
                                name=identity.agent, tls=tls, connect_timeout=3)
        return cls(nc, identity)

    async def wait_for_approval(
        self, gateway_url: str | None = None, provider: CredentialProvider | None = None, **options
    ) -> Tools | NatsTools:
        """Wait on the broker, or verify a legacy scoped HTTP credential if supplied."""
        if gateway_url is None and provider is None:
            if not self._announced:
                await self.ask_to_join()
            tools = await wait_for_nats_approval(
                self.nc, f"onemind.request.agent.{self.identity.agent}.mcp", **options,
            )
        elif gateway_url is not None and provider is not None:
            tools = await wait_for_approval(gateway_url, provider, **options)
        else:
            raise ValueError("Provide both the gateway URL and the credential provider for HTTP approval")
        async with self._activation_lock:
            previous = self._tools
            self._tools = tools
            try:
                await self._register_prompt()
            except BaseException:
                self._tools = previous
                if isinstance(tools, Tools):
                    await tools.close()
                raise
            if isinstance(previous, Tools):
                await previous.close()
        return tools

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        await self.close()

    def _beacon(self) -> bytes:
        endpoints = {"status": {"subject": self.identity.subject("status")}}
        if self._prompt_subscription:
            endpoints["prompt"] = {"subject": self.identity.subject("prompt"),
                                   "metadata": {"max_payload": str(PROMPT_BYTES), "attachments_ok": "false"}}
        return _json({
            "agent": self.identity.agent, "owner": self.identity.owner, "session": self.identity.session,
            "instance_id": self.instance_id, "interval_s": INTERVAL_S, "protocol_version": "0.3",
            "ts": datetime.now(UTC).isoformat(), "capabilities": self.capabilities,
            "endpoints": endpoints,
        })

    async def ask_to_join(self):
        """Publish the beacon that makes a pre-registered key appear in B9's join queue."""
        await self.nc.publish(self.identity.subject("hb"), self._beacon())
        await self.nc.flush(timeout=3)
        self._announced = True

    async def _announce_periodically(self):
        while True:
            await asyncio.sleep(INTERVAL_S)
            if self.nc.is_connected:
                await self.nc.publish(self.identity.subject("hb"), self._beacon())

    async def _register_prompt(self):
        if self._prompt is None or self._tools is None or self._prompt_subscription is not None:
            return
        sub = await self.nc.subscribe(self.identity.subject("prompt"), queue="agents", cb=self._prompt,
                                      pending_msgs_limit=32, pending_bytes_limit=524_288)
        self._prompt_subscription = sub
        try:
            await self.ask_to_join()
        except BaseException:
            self._prompt_subscription = None
            await sub.unsubscribe()
            raise

    async def serve(self, handler: Handler, *, capabilities: Sequence[str] = ()):
        """Advertise immediately and start handling prompts once approved."""
        if self._serving:
            raise RuntimeError("This agent is already serving")
        if len(capabilities) > 16 or any(not isinstance(c, str) or not c or len(c) > 64 for c in capabilities):
            raise ValueError("Use at most 16 capability names of 1–64 characters")
        self.capabilities = tuple(capabilities)
        self._serving = True

        async def status(msg):
            if msg.reply and not msg.data:
                await self.nc.publish(msg.reply, self._beacon())

        async def prompt(msg):
            if not msg.reply:
                return
            try:
                if self._tools is None:
                    await self._error(msg.reply, "403", "Agent is waiting for approval")
                    return
                try:
                    text = _prompt(msg.data)
                except ValueError:
                    await self._error(msg.reply, "400", "Invalid prompt")
                    return
                await self.nc.publish(msg.reply, _json({"type": "status", "data": "ack"}))
                async with asyncio.timeout(120):
                    frames = 0
                    async for chunk in handler(text):
                        if not isinstance(chunk, str) or len(chunk.encode()) > REPLY_BYTES or frames >= MAX_REPLY_FRAMES:
                            raise ValueError("Invalid response chunk")
                        frames += 1
                        await self.nc.publish(msg.reply, _json({"type": "response", "data": {"text": chunk}}))
            except Exception:
                if self.nc.is_connected:
                    await self._error(msg.reply, "500", "Agent could not finish this prompt")
            finally:
                if self.nc.is_connected:
                    await self.nc.publish(msg.reply, b"")

        try:
            await self.nc.subscribe(self.identity.subject("status"), cb=status)
            await self.ask_to_join()
            self._heartbeat = asyncio.create_task(self._announce_periodically())
            async with self._activation_lock:
                self._prompt = prompt
                await self._register_prompt()
        except BaseException:
            await self.close()
            raise

    async def _error(self, reply: str, code: str, message: str):
        await self.nc.publish(reply, b"", headers={"Nats-Service-Error-Code": code, "Nats-Service-Error": message})

    async def close(self):
        if self._heartbeat:
            self._heartbeat.cancel()
            with suppress(asyncio.CancelledError):
                await self._heartbeat
            self._heartbeat = None
        await self.nc.close()
        if isinstance(self._tools, Tools):
            await self._tools.close()
        self._tools = None


def public_key(seed: Path) -> str:
    """The public key the owner registers. The NKey seed stays with the agent."""
    return nkeys.from_seed(seed.read_bytes().strip()).public_key.decode()
