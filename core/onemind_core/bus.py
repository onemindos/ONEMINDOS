"""NATS connection for the gateway: heartbeat subscription in, audit publication out.

The gateway must work with NATS down (empty node list, audit still written to disk). So the
connection runs as a background task that keeps retrying, and nothing else waits on it.
"""

from __future__ import annotations

import asyncio
import base64
import contextlib
import hmac
import logging
import secrets
from collections.abc import Callable

from nats.aio.client import Client

from .natsconf import load_seed
from .nodes import NodeRegistry

log = logging.getLogger("onemind.bus")

HEARTBEAT_SUBJECT = "onemind.node.*.status"
AGENT_SIGNALS = ("agents.hb.>", "agents.status.>")
AGENT_MCP_REQUESTS = "onemind.request.agent.*.mcp"
RETRY_S = 5.0
EVENT_SIGNATURE = "X-OneMind-Gateway-Signature"


class SeedClient(Client):
    """nats-py's client, signing in with a user nkey seed file (`nkeys_seed=`) through `cryptography`.

    nats-py would import the `nkeys` package for that, which ships no wheel, so the image's
    --require-hashes --only-binary install cannot have it (#269). nats-py calls this hook when
    `nkeys_seed` is given and then sends `nkey` and `sig` in CONNECT, the same as with `nkeys`.
    """

    def _setup_nkeys_seed_connect(self) -> None:
        pub, sign = load_seed(self._nkeys_seed)
        self._public_nkey = pub
        self._signature_cb = lambda nonce: base64.b64encode(sign(nonce.encode()))


class NatsBus:
    def __init__(self, url: str | None, registry: NodeRegistry, nkey_seed=None):
        self.url = url
        self.nkey_seed = nkey_seed  # path of the gateway's NATS seed file, or None
        self.registry = registry
        self.agent_observer: Callable[[str, bytes, str], None] | None = None
        self.agent_rpc: Callable[[str, bytes], bytes] | None = None
        self.nc = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._task: asyncio.Task | None = None
        self._stop = asyncio.Event()
        self._event_key = secrets.token_bytes(32)

    @property
    def connected(self) -> bool:
        return self.nc is not None and self.nc.is_connected

    async def start(self) -> None:
        self._loop = asyncio.get_running_loop()
        self._stop = asyncio.Event()
        if self.url:
            self._task = asyncio.create_task(self._run(), name="nats-bus")
        else:
            log.info("ONEMIND_NATS_URL empty; running without NATS")

    async def _on_msg(self, msg) -> None:
        self.registry.ingest(msg.subject, msg.data)

    async def _on_agent(self, msg) -> None:
        if self.agent_observer is not None:
            self.agent_observer(msg.subject, msg.data, msg.reply)

    async def _on_agent_rpc(self, msg) -> None:
        if msg.reply and self.agent_rpc is not None:
            response = await asyncio.to_thread(self.agent_rpc, msg.subject, msg.data)
            await msg.respond(response)

    async def _run(self) -> None:
        while not self._stop.is_set():
            try:
                nc = SeedClient()
                await nc.connect(
                    self.url,
                    # CORE-SEC-4 (#161): the gateway's own service nkey on a strict hub.
                    **({"nkeys_seed": str(self.nkey_seed)} if self.nkey_seed else {}),
                    connect_timeout=2,
                    allow_reconnect=True,
                    max_reconnect_attempts=-1,
                    reconnect_time_wait=2,
                    name="onemind-gateway",
                )
                await nc.subscribe(HEARTBEAT_SUBJECT, cb=self._on_msg)
                if self.agent_observer is not None:
                    for subject in AGENT_SIGNALS:
                        await nc.subscribe(subject, cb=self._on_agent, pending_msgs_limit=128, pending_bytes_limit=1024 * 1024)
                if self.agent_rpc is not None and self.nkey_seed is not None:
                    await nc.subscribe(AGENT_MCP_REQUESTS, cb=self._on_agent_rpc,
                                       pending_msgs_limit=64, pending_bytes_limit=1024 * 1024)
                self.nc = nc
                log.info("connected to NATS")
                await self._stop.wait()
                return
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # NATS down: keep serving, retry later
                log.warning("NATS not reachable (%s); retrying in %.0fs", exc.__class__.__name__, RETRY_S)
                with contextlib.suppress(asyncio.TimeoutError):
                    await asyncio.wait_for(self._stop.wait(), timeout=RETRY_S)

    async def stop(self) -> None:
        self._stop.set()
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self._task
        if self.nc is not None:
            with contextlib.suppress(Exception):
                await self.nc.drain()
            self.nc = None

    def publish_threadsafe(self, subject: str, data: bytes) -> None:
        """Fire-and-forget publish, callable from request worker threads."""
        self._publish_threadsafe(subject, data, sign_event=False)

    def publish_event_copy(self, subject: str, data: bytes) -> None:
        """Publication callback for the gateway's own audit log and EventHub."""
        self._publish_threadsafe(subject, data, sign_event=True)

    def _publish_threadsafe(self, subject: str, data: bytes, *, sign_event: bool) -> None:
        if not self.connected or self._loop is None:
            return
        nc = self.nc
        # Local services share the hub's NATS account. A subject name alone cannot prove that
        # an audit or event copy came from this gateway. Sign live copies without changing their
        # public envelopes. The audit file remains the source for replay across gateway boots.
        kwargs = {}
        if sign_event:
            kwargs["headers"] = {EVENT_SIGNATURE: self._event_signature(subject, data)}
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if running is self._loop:
            self._loop.create_task(nc.publish(subject, data, **kwargs))
        else:
            asyncio.run_coroutine_threadsafe(nc.publish(subject, data, **kwargs), self._loop)

    def _event_signature(self, subject: str, data: bytes) -> str:
        proof = hmac.new(self._event_key, subject.encode() + b"\0", "sha256")
        proof.update(data)
        return proof.hexdigest()

    def authentic_event(self, msg) -> bool:
        proof = (msg.headers or {}).get(EVENT_SIGNATURE, "")
        return (len(proof) == 64 and proof.isascii()
                and hmac.compare_digest(proof, self._event_signature(msg.subject, msg.data)))
