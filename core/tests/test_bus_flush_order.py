# SPDX-License-Identifier: Apache-2.0
"""flush() must reach the wire after every command sent before it (the NATS timeout flakes).

nats-py writes PING straight to the socket while SUB waits in its pending buffer for the
flusher task, so a PONG could come back before the server had the subscription and a message
published from another connection in between was lost. These tests record the bytes the client
writes, so they need no broker and fail the same way every time on the unordered client.
"""

import asyncio

import pytest
from nats.aio.client import Client

from onemind_core.bus import OrderedClient, SeedClient


class Wire:
    """A transport that records what the client writes and answers each PING with a PONG."""

    def __init__(self, nc):
        self.nc, self.sent = nc, []

    def _record(self, data: bytes) -> None:
        self.sent.append(bytes(data))
        if data.startswith(b"PING"):
            asyncio.get_running_loop().call_soon(lambda: self.nc._pongs.pop(0).set_result(True))

    def write(self, data: bytes) -> None:
        self._record(data)

    def writelines(self, lines) -> None:
        for line in lines:
            self._record(line)

    async def drain(self) -> None:
        return None

    def ops(self) -> list[str]:
        return [chunk.split(b" ", 1)[0].strip().decode() for chunk in self.sent]


async def wired(cls):
    """A client in the connected state, with nats-py's own flusher running over a Wire."""
    nc = cls()
    nc._status = Client.CONNECTED
    nc._transport = Wire(nc)
    nc._flush_queue = asyncio.Queue(maxsize=1024)
    nc._flusher_task = asyncio.create_task(nc._flusher())
    nc._reading_task = asyncio.create_task(asyncio.Event().wait())  # flush() needs a live read loop
    return nc


async def stop(nc):
    nc._status = Client.CLOSED
    for task in (nc._flusher_task, nc._reading_task):
        task.cancel()
    await asyncio.gather(nc._flusher_task, nc._reading_task, return_exceptions=True)


def subscribe_then_flush(cls):
    async def scenario():
        nc = await wired(cls)
        try:
            await nc.subscribe("agents.hb.aaa.owner.default")
            await nc.publish("agents.hb.aaa.owner.default", b"present")
            await nc.flush(timeout=2)
            await nc.rtt(timeout=2)
            return nc._transport.ops()
        finally:
            await stop(nc)

    return asyncio.run(scenario())


@pytest.mark.parametrize("cls", [OrderedClient, SeedClient])
def test_flush_and_rtt_go_out_after_the_commands_sent_before_them(cls):
    assert subscribe_then_flush(cls) == ["SUB", "PUB", "PING", "PING"]


def test_the_unordered_nats_py_client_is_why_the_ordered_one_exists():
    # If nats-py fixes this upstream, this fails: OrderedClient can then go (keep the test above).
    assert subscribe_then_flush(Client)[0] == "PING"
