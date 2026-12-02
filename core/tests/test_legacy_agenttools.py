# SPDX-License-Identifier: Apache-2.0
"""MH-14: Legacy's AgentTools on a real nats-server.

The agent on the far side is a real client on the broker. Only the roster of joined agents is a small
stand-in (a class returning real AgentDiscoveryView values): the join approval and the verified
registration it reads are covered by test_agent_discovery.py. How a Legacy turn offers the tools is
tested in test_legacy_runtime.py.
"""

import asyncio
import json
import shutil
import socket
import subprocess
import time
from datetime import UTC, datetime

import pytest

from onemind_core.agent_discovery import AgentDiscoveryView, AgentObservation
from onemind_core.agent_identity import SENDER_HEADER, SenderVerifier
from onemind_core.bus import NatsBus, SeedClient
from onemind_core.identity.scopes import allowed_for_kind, parse_scope, within
from onemind_core.legacy import agenttools
from onemind_core.legacy.agenttools import AgentTools
from onemind_core.natsconf import HUB_ACCOUNT, load_seed, load_service_keys, make_service_key, render_accounts
from onemind_core.nodes import NodeRegistry

NATS_SERVER = shutil.which("nats-server")
needs_server = pytest.mark.skipif(NATS_SERVER is None, reason="nats-server is not installed")
SUBJECT = "agents.prompt.cc.owner.one"


def observation(name, *, state="joined", ready=True, subject=SUBJECT):
    now = datetime.now(UTC)
    return AgentObservation(id=f"agent:{name}", first_seen=now, last_seen=now, signal="heartbeat", state=state,
                            scopes=[], registration="0" * 64, credential_issued=True, tools_ready=ready,
                            prompt_subject=subject, trust="verified")


class Roster:
    def __init__(self, *agents):
        self.agents = list(agents)

    def view(self, connection):
        return AgentDiscoveryView(connection=connection, agents=self.agents)


@pytest.fixture
def broker(tmp_path):
    keys = tmp_path / "keys"
    make_service_key(keys, "gateway")
    make_service_key(keys, "test-client")
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    config = tmp_path / "nats.conf"
    config.write_text(f"listen: 127.0.0.1:{port}\n" + render_accounts([], load_service_keys(keys)))
    with subprocess.Popen([NATS_SERVER, "-c", str(config)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as proc:
        try:
            for _ in range(100):
                with socket.socket() as s:
                    if s.connect_ex(("127.0.0.1", port)) == 0:
                        break
                time.sleep(0.05)
            else:
                pytest.fail("nats-server did not start")
            yield f"nats://127.0.0.1:{port}", keys
        finally:
            proc.terminate()
            proc.wait(5)


def run(broker, scenario, roster=None, **kw):
    url, keys = broker
    roster = roster or Roster(observation("cc"))

    async def main():
        bus = NatsBus(url, NodeRegistry(lambda: datetime.now(UTC)), keys / "gateway.nk")
        await bus.start()
        for _ in range(100):
            if bus.connected:
                break
            await asyncio.sleep(0.05)
        assert bus.connected
        agent = SeedClient()
        await agent.connect(url, nkeys_seed=str(keys / "test-client.nk"), allow_reconnect=False)
        tools = AgentTools(bus, roster, **kw)
        try:
            async with asyncio.timeout(20):
                await scenario(tools, tools.session(), agent, keys)
        finally:
            await tools.aclose()
            await agent.close()
            await bus.stop()

    asyncio.run(main())


def wire(kind, data):
    return json.dumps({"type": kind, "data": data}).encode()


# ---------------------------------------------------------------- scope (no broker needed)
def test_the_scope_is_owner_only_and_never_for_an_agent_token():
    assert parse_scope("agents:prompt") == "agents:prompt"
    assert not allowed_for_kind("agents:prompt", "agent")
    assert within("agents:prompt", frozenset({"*"}))
    assert not within("agents:prompt", frozenset({"builtin-records:write"}))


def test_every_tool_has_a_schema_and_the_set_is_the_six_named():
    assert agenttools.NAMES == ("discover", "prompt", "wait", "cancel", "list", "answer_agent")
    assert [s["function"]["name"] for s in agenttools.SCHEMAS] == list(agenttools.NAMES)


# ---------------------------------------------------------------- discover and refusals
@needs_server
def test_discover_lists_only_joined_verified_agents_and_prompt_refuses_the_rest(broker):
    roster = Roster(observation("cc"), observation("asks", state="asks_to_join", ready=False),
                    observation("nosubject", subject=None))

    async def scenario(tools, s, agent, keys):
        found = await s.call("discover", {})
        assert [a["agent"] for a in found["agents"]] == ["cc"]
        for name in ("asks", "nosubject", "ghost", "legacy"):
            assert "error" in await s.call("prompt", {"agent": name, "text": "hi"})
        assert "error" in await s.call("prompt", {"agent": "cc", "text": " "})
        assert "error" in await s.call("prompt", {"agent": "cc", "text": "x" * (agenttools.MAX_PROMPT + 1)})
        assert "error" in await s.call("frobnicate", {})
        assert tools.table == {} and not tools.sent

    run(broker, scenario, roster)


# ---------------------------------------------------------------- the whole loop
@needs_server
def test_prompt_is_signed_the_reply_arrives_and_the_run_is_listed(broker):
    async def scenario(tools, s, agent, keys):
        prompts = await agent.subscribe(SUBJECT)
        await agent.flush()
        started = await s.call("prompt", {"agent": "cc", "text": "summarise the logs"})
        sent = await prompts.next_msg(timeout=3)
        assert json.loads(sent.data) == {"prompt": "summarise the logs"}
        who = SenderVerifier(lambda: datetime.now(UTC)).classify(
            sent.headers[SENDER_HEADER], SUBJECT, sent.data, user=load_seed(keys / "gateway.nk")[0])
        assert (who.trust, who.account) == ("verified", HUB_ACCOUNT)
        assert (await s.call("wait", {"run_id": started["run_id"], "seconds": 1}))["state"] == "running"
        await agent.publish(sent.reply, wire("status", "ack"))
        await agent.publish(sent.reply, wire("response", {"text": "all "}))
        await agent.publish(sent.reply, wire("response", {"text": "quiet"}))
        await agent.publish(sent.reply, b"")
        done = await s.call("wait", {"run_id": started["run_id"], "seconds": 5})
        assert done["state"] == "completed" and done["reply_untrusted"] == "all quiet"
        assert [r["state"] for r in (await s.call("list", {}))["runs"]] == ["completed"]

    run(broker, scenario)


# ---------------------------------------------------------------- budgets and loop guards
@needs_server
def test_budgets_and_loop_guards_refuse_before_anything_is_sent(broker):
    roster = Roster(observation("cc"), observation("hermes", subject="agents.prompt.hermes.owner.one"))
    tick = [0.0]

    async def scenario(tools, s, agent, keys):
        seen = await agent.subscribe("agents.prompt.>")
        await agent.flush()
        first = await s.call("prompt", {"agent": "cc", "text": "one"})
        assert "run_id" in first
        # an agent with an open run is not prompted again: same words is a repeat, other words a second run
        assert "already got" in (await s.call("prompt", {"agent": "cc", "text": "one"}))["error"]
        assert "open run" in (await s.call("prompt", {"agent": "cc", "text": "two"}))["error"]
        assert (await s.call("cancel", {"run_id": first["run_id"]}))["reason"] == "cancelled"
        # the same words to the same agent in one turn is a loop, even after the run closed
        assert "already got" in (await s.call("prompt", {"agent": "cc", "text": "one"}))["error"]
        assert "run_id" in await s.call("prompt", {"agent": "hermes", "text": "two"})
        assert "budget" in (await s.call("prompt", {"agent": "cc", "text": "three"}))["error"]
        assert [(await seen.next_msg(timeout=3)).subject for _ in range(2)] == [SUBJECT, "agents.prompt.hermes.owner.one"]
        with pytest.raises(TimeoutError):
            await seen.next_msg(timeout=0.3)  # nothing else went out
        # a new turn has a fresh turn budget but the hub's hourly count carries over
        later = tools.session()
        tools.sent.extend([tick[0]] * (agenttools.PROMPTS_PER_HOUR - len(tools.sent)))
        assert "hourly" in (await later.call("prompt", {"agent": "cc", "text": "four"}))["error"]
        tick[0] += 3601
        assert "run_id" in await later.call("prompt", {"agent": "cc", "text": "four"})

    run(broker, scenario, roster, clock=lambda: tick[0])


@needs_server
def test_waits_are_counted_and_open_runs_are_capped(broker):
    names = [f"a{i}" for i in range(agenttools.OPEN_RUNS + 1)]
    roster = Roster(*[observation(n, subject=f"agents.prompt.{n}.owner.one") for n in names])

    async def scenario(tools, s, agent, keys):
        runs = []
        for n in names[:agenttools.OPEN_RUNS]:
            tools.session().prompts = 0
            runs.append(await tools.session().call("prompt", {"agent": n, "text": "go"}))
        assert all("run_id" in r for r in runs)
        assert "Too many" in (await tools.session().call("prompt", {"agent": names[-1], "text": "go"}))["error"]
        for _ in range(agenttools.WAITS_PER_TURN):
            await s.call("wait", {"run_id": runs[0]["run_id"], "seconds": 1})
        assert "budget" in (await s.call("wait", {"run_id": runs[0]["run_id"], "seconds": 1}))["error"]

    run(broker, scenario, roster)


# ---------------------------------------------------------------- answer_agent
@needs_server
def test_only_a_clarification_can_be_answered_and_an_approval_is_left_to_a_person(broker):
    async def scenario(tools, s, agent, keys):
        prompts = await agent.subscribe(SUBJECT)
        await agent.flush()
        started = await s.call("prompt", {"agent": "cc", "text": "tidy up"})
        sent = await prompts.next_msg(timeout=3)
        rid = started["run_id"]
        assert "error" in await s.call("answer_agent", {"run_id": rid, "text": "yes"})  # nothing asked yet

        await agent.publish(sent.reply, wire("question", {"id": "q1", "kind": "approval", "text": "Delete the backups?"}),
                            reply="_INBOX.never")
        waited = await s.call("wait", {"run_id": rid, "seconds": 5})
        assert waited["state"] == "running" and waited["needs_a_person"] == "Delete the backups?"
        refused = await s.call("answer_agent", {"run_id": rid, "text": "yes, approved"})
        assert "person" in refused["error"]

        answers = await agent.subscribe("_INBOX.clarify")
        await agent.flush()
        await agent.publish(sent.reply, wire("question", {"id": "q2", "kind": "clarification", "text": "Which folder?"}),
                            reply="_INBOX.clarify")
        waited = await s.call("wait", {"run_id": rid, "seconds": 5})
        assert waited["state"] == "asking" and waited["question"] == {"text": "Which folder?"}
        assert (await s.call("answer_agent", {"run_id": rid, "text": "Photos"}))["state"] == "running"
        got = await answers.next_msg(timeout=3)
        assert json.loads(got.data) == {"type": "answer", "data": {"id": "q2", "text": "Photos"}}
        assert SENDER_HEADER in got.headers
        assert "error" in await s.call("answer_agent", {"run_id": rid, "text": "again"})  # answered once

    run(broker, scenario)


@needs_server
def test_cancel_closes_the_run_and_says_the_agent_may_still_act(broker):
    async def scenario(tools, s, agent, keys):
        prompts = await agent.subscribe(SUBJECT)
        await agent.flush()
        rid = (await s.call("prompt", {"agent": "cc", "text": "long job"}))["run_id"]
        sent = await prompts.next_msg(timeout=3)
        cancelled = await s.call("cancel", {"run_id": rid})
        assert cancelled["state"] == "failed" and "may still act" in cancelled["note"]
        await agent.publish(sent.reply, wire("response", {"text": "late"}))
        await asyncio.sleep(0.2)
        assert tools.table[rid].text == "" and tools.open_runs() == 0
        assert "error" in await s.call("cancel", {"run_id": "nope"})

    run(broker, scenario)
