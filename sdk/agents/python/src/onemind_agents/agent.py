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
from synadia_ai.agent_service import AgentService, PromptStream
from synadia_ai.agents import Attachment, Envelope, ProtocolError

from .tools import CredentialProvider, NatsTools, Tools, wait_for_approval, wait_for_nats_approval

INTERVAL_S = 30
PROMPT_BYTES = 16_384
PROMPT_MAX_PAYLOAD = "16KB"  # core-protocol §2.1 grammar: \d+(B|KB|MB|GB); equals PROMPT_BYTES
REPLY_BYTES = 16_384
MAX_REPLY_FRAMES = 500
TOKEN = re.compile(r"[a-z0-9_-]{1,63}")
Handler = Callable[..., AsyncIterator[str]]  # (text) or, with attachments=True, (text, attachments)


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
        self._attachments = False
        self._service: AgentService | None = None
        self._status = None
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
        if self._service:
            endpoints["prompt"] = {"subject": self.identity.subject("prompt"),
                                   "metadata": {"max_payload": PROMPT_MAX_PAYLOAD,
                                                "attachments_ok": "true" if self._attachments else "false"}}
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
        """Register the `agents` micro service (prompt + status endpoints and its heartbeat).

        Only after approval: before it the broker lets a candidate publish a heartbeat and answer status,
        nothing else, so those stay hand-rolled. The service replaces them once it is up.
        """
        if self._prompt is None or self._tools is None or self._service is not None:
            return
        service = AgentService(
            agent=self.identity.agent, owner=self.identity.owner, session_name=self.identity.session, nc=self.nc,
            description=f"OneMind agent {self.identity.agent}", heartbeat_interval_s=INTERVAL_S,
            max_payload=PROMPT_MAX_PAYLOAD, attachments_ok=self._attachments,
            heartbeat_extras=lambda: {"capabilities": list(self.capabilities)},
        )
        service.on_prompt(self._prompt)
        if self._status is not None:  # the service answers status itself: never two replies
            await self._status.unsubscribe()
            self._status = None
        try:
            await service.start()
        except BaseException:
            with suppress(Exception):
                await service.stop()
            await self._listen_status()
            raise
        self._service = service
        self.instance_id = service.instance_id

    async def _listen_status(self):
        async def status(msg):
            if msg.reply and not msg.data:
                await self.nc.publish(msg.reply, self._beacon())

        self._status = await self.nc.subscribe(self.identity.subject("status"), cb=status)

    async def serve(self, handler: Handler, *, capabilities: Sequence[str] = (), attachments: bool = False):
        """Advertise immediately and start handling prompts once approved.

        `handler(text)` yields reply text chunks. With `attachments=True` the endpoint advertises
        `attachments_ok: true` and the handler is called as `handler(text, attachments)`.
        """
        if self._serving:
            raise RuntimeError("This agent is already serving")
        if len(capabilities) > 16 or any(not isinstance(c, str) or not c or len(c) > 64 for c in capabilities):
            raise ValueError("Use at most 16 capability names of 1–64 characters")
        self.capabilities = tuple(capabilities)
        self._attachments = attachments
        self._serving = True

        async def prompt(envelope: Envelope, stream: PromptStream):
            if not envelope.prompt.strip():
                raise ProtocolError("Invalid prompt")
            files: list[Attachment] = list(envelope.attachments or [])
            async with asyncio.timeout(120):
                frames = 0
                chunks = handler(envelope.prompt, files) if attachments else handler(envelope.prompt)
                async for chunk in chunks:
                    if not isinstance(chunk, str) or len(chunk.encode()) > REPLY_BYTES or frames >= MAX_REPLY_FRAMES:
                        raise ValueError("Invalid response chunk")
                    frames += 1
                    await stream.send(chunk)

        try:
            await self._listen_status()
            await self.ask_to_join()
            self._heartbeat = asyncio.create_task(self._announce_periodically())
            async with self._activation_lock:
                self._prompt = prompt
                await self._register_prompt()
        except BaseException:
            await self.close()
            raise

    async def close(self):
        if self._service:
            with suppress(Exception):
                await self._service.stop()
            self._service = None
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
