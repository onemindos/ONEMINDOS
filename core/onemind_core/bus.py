"""NATS connection for the gateway: heartbeat subscription in, audit publication out.

The gateway must work with NATS down (empty node list, audit still written to disk). So the
connection runs as a background task that keeps retrying, and nothing else waits on it.
"""

from __future__ import annotations

import asyncio
import base64
import contextlib
import logging
from collections.abc import Callable

from nats.aio.client import Client

from .natsconf import load_seed
from .nodes import NodeRegistry

log = logging.getLogger("onemind.bus")

HEARTBEAT_SUBJECT = "onemind.node.*.status"
AGENT_SIGNALS = ("agents.hb.>", "agents.status.>")
AGENT_MCP_REQUESTS = "onemind.request.agent.*.mcp"
RETRY_S = 5.0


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
        if not self.connected or self._loop is None:
            return
        nc = self.nc
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if running is self._loop:
            self._loop.create_task(nc.publish(subject, data))
        else:
            asyncio.run_coroutine_threadsafe(nc.publish(subject, data), self._loop)
