# SPDX-License-Identifier: Apache-2.0
"""MH-18: a Legacy turn resumes after a crash from JetStream KV (legacy/durable.py), on a real nats-server.

The model and the gateway's request filing are counting stand-ins; the bus, the KV bucket and the driver are real.
Skipped when `nats-server` is not installed.
"""

import asyncio
from types import SimpleNamespace

from test_agent_runs import connected_bus, hub, needs_server  # noqa: F401  (hub is a fixture)

from onemind_core.legacy.durable import UNKNOWN, TurnJournal, turn_id
from onemind_core.legacy.runtime import Runtime

CALL = {"function": {"name": "request_action", "arguments": {"type": "app.start", "app_id": "demo"}}}


class Crash(Exception):
    pass


class CountingModel:
    """Step 0 asks for one request; step 1 answers. `crash_on` raises on that call number, as a dying process would."""

    def __init__(self, crash_on=None):
        self.calls, self.crash_on = 0, crash_on

    async def stream(self, messages, tools):
        self.calls += 1
        if self.calls == self.crash_on:
            raise Crash
        if not any(m["role"] == "tool" for m in messages):
            yield {"content": "Filing. ", "tool_calls": [CALL]}
        else:
            yield {"content": "Proposed: " + [m for m in messages if m["role"] == "tool"][-1]["content"]}


def runtime(model, filed):
    tool = {"name": "request_action", "description": "d", "inputSchema": {"type": "object", "properties": {}}}
    mcp = SimpleNamespace(dispatch=lambda *_: {"tools": [tool]})
    rt = Runtime(SimpleNamespace(state=SimpleNamespace(mcp_endpoint=mcp)), None, model)

    def request_action(request, person, args):
        filed.append(args)
        return {"action_id": "act-1", "state": "pending"}

    rt.request_action = request_action
    return rt


async def run(rt, journal, turn):
    return [e async for e in rt.stream(None, None, [{"role": "user", "content": "start demo"}], {}, True, journal, turn)]


@needs_server
def test_a_crashed_turn_resumes_without_repeating_the_model_or_the_request(hub):
    url, keys = hub

    async def scenario():
        turn, filed = turn_id("conversation-1", "key-1"), []
        bus = await connected_bus(url, keys)
        try:
            first = CountingModel(crash_on=2)
            try:
                await run(runtime(first, filed), TurnJournal(bus), turn)
                raise AssertionError("the first run should have crashed")
            except Crash:
                pass
            assert (first.calls, len(filed)) == (2, 1)
        finally:
            await bus.stop()
        bus = await connected_bus(url, keys)  # a new process: new connection, new journal, new runtime
        try:
            second = CountingModel()
            events = await run(runtime(second, filed), TurnJournal(bus), turn)
            assert second.calls == 1            # only the unfinished step; step 0's model call is replayed
            assert len(filed) == 1              # the request was not filed again
            assert [e["type"] for e in events] == ["text", "approval", "text"]
            assert events[0]["text"] == "Filing. " and "act-1" in events[2]["text"]
            third = CountingModel()
            again = await run(runtime(third, filed), TurnJournal(bus), turn)  # a finished turn replays whole
            assert third.calls == 0 and len(filed) == 1 and again == events
        finally:
            await bus.stop()

    asyncio.run(scenario())


@needs_server
def test_a_request_left_begun_is_never_repeated(hub):
    url, keys = hub

    async def scenario():
        turn, filed = turn_id("conversation-2", "key-2"), []
        bus = await connected_bus(url, keys)
        try:
            journal = TurnJournal(bus)
            assert await journal.put(turn, "m0", {"chunks": ["Filing. "], "calls": [CALL]})
            assert await journal.put(turn, "r0.0", {"begun": True}, first=True)       # died before the reply was stored
            assert not await journal.put(turn, "r0.0", {"begun": True}, first=True)   # a begin is never overwritten
            model = CountingModel()
            events = await run(runtime(model, filed), journal, turn)
            assert filed == [] and model.calls == 1
            assert str(UNKNOWN["error"]) in events[-1]["text"]
            assert (await journal.get(turn, "r0.0"))["output"] == UNKNOWN
        finally:
            await bus.stop()

    asyncio.run(scenario())


def test_without_a_bus_the_turn_runs_as_before_and_the_id_is_stable():
    async def scenario():
        filed = []
        events = await run(runtime(CountingModel(), filed), TurnJournal(SimpleNamespace(nc=None, connected=False)), "t")
        assert len(filed) == 1 and events[-1]["type"] == "text"

    asyncio.run(scenario())
    assert turn_id("a", "b") == turn_id("a", "b") != turn_id("a", "c") and len(turn_id("a", "b")) == 32
