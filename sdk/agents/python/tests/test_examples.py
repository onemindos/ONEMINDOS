# SPDX-License-Identifier: Apache-2.0
"""The framework templates: size, the approval-hook-to-query mapping, and a live query round trip.

Each framework test runs only where that framework is installed (pytest.importorskip). No test calls a model:
the model is a scripted stand-in, because the point under test is the approval hook, not the model.
"""

import asyncio
import importlib
import json
import sys
from pathlib import Path

import nats
import pytest
from synadia_ai.agents import QueryTimeout
from test_agent import NATS_SERVER, broker  # noqa: F401  (the broker fixture)

from onemind_agents import Agent, Identity

EXAMPLES = Path(__file__).parents[2] / "examples"
NAMES = ["openai_agents_example", "langgraph_example", "crewai_example", "pydantic_ai_example",
         "claude_agent_sdk_example"]
sys.path.insert(0, str(EXAMPLES))
common = importlib.import_module("_common")


class Owner:
    """Stands in for the hub: answers each question and records it."""

    def __init__(self, answer="yes"):
        self.answer, self.asked = answer, []

    async def __call__(self, question, timeout=300):
        self.asked.append(question)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


async def collect(stream):
    return "".join([chunk async for chunk in stream])


@pytest.mark.parametrize("name", NAMES + ["_common"])
def test_example_is_at_most_100_lines(name):
    assert len((EXAMPLES / f"{name}.py").read_text().splitlines()) <= 100


@pytest.mark.parametrize("answer, allowed", [("yes", True), (" Allow ", True), ("no", False), ("", False),
                                              ("yes please, but not really", False),
                                              (QueryTimeout("no reply"), False), (RuntimeError("gone"), False)])
def test_approve_maps_hook_to_query_and_fails_closed(answer, allowed):
    owner = Owner(answer)
    assert asyncio.run(common.approve(owner, "list_directory", {"path": "/tmp"})) is allowed
    assert "list_directory" in owner.asked[0] and "/tmp" in owner.asked[0]


@pytest.mark.skipif(NATS_SERVER is None, reason="nats-server is not installed")
@pytest.mark.parametrize("answer, expected", [("yes", "allowed"), ("no", "denied")])
def test_query_chunk_round_trip_on_nats(broker, answer, expected):  # noqa: F811
    url, seed, hub_seed = broker
    identity = Identity("test", "household", "default")

    async def scenario():
        hub = await nats.connect(url, nkeys_seed=str(hub_seed))
        try:
            async def mcp(msg):
                request = json.loads(msg.data)
                await msg.respond(json.dumps({"jsonrpc": "2.0", "id": request["id"],
                                              "result": {"tools": []}}).encode())

            await hub.subscribe("onemind.request.agent.test.mcp", cb=mcp)
            await hub.flush()
            async with await Agent.connect(url, seed=seed, identity=identity) as agent:
                async def handler(text, ask):
                    ok = await common.approve(ask, "list_directory", {"path": text})
                    yield "allowed" if ok else "denied"

                await agent.serve(handler, queries=True)
                await agent.wait_for_approval(poll_interval=0.01)
                inbox = hub.new_inbox()
                replies = await hub.subscribe(inbox)
                await hub.publish(identity.subject("prompt"), b'{"prompt":"/tmp"}', reply=inbox)
                events = []
                for _ in range(6):
                    event = json.loads((await replies.next_msg(timeout=3)).data)
                    events.append(event)
                    if event["type"] == "query":
                        assert "list_directory" in event["data"]["prompt"]
                        await hub.publish(event["data"]["reply_subject"],
                                          json.dumps({"prompt": answer}).encode())
                    if event["type"] == "response":
                        break
                assert [e["type"] for e in events] == ["status", "query", "response"]
                assert events[-1]["data"] == expected
        finally:
            await hub.close()

    asyncio.run(scenario())


@pytest.mark.parametrize("answer, ran", [("yes", True), ("no", False)])
def test_pydantic_ai_deferred_approval(tmp_path, monkeypatch, answer, ran):
    pytest.importorskip("pydantic_ai")
    from pydantic_ai.models.test import TestModel

    (tmp_path / "marker-file").write_text("x")
    monkeypatch.chdir(tmp_path)  # TestModel calls the tool with its default path, "."
    handler = importlib.import_module("pydantic_ai_example").make_handler(
        TestModel(call_tools=["list_directory"]))
    owner = Owner(answer)
    text = asyncio.run(collect(handler("list it", ask=owner)))
    assert len(owner.asked) == 1 and "list_directory" in owner.asked[0]
    assert ("marker-file" in text) is ran  # TestModel puts the tool's return into its answer
    assert ("did not approve" in text) is (not ran)


@pytest.mark.parametrize("answer, listed", [("yes", True), ("no", False)])
def test_langgraph_interrupt_becomes_query(tmp_path, answer, listed):
    pytest.importorskip("langgraph")
    pytest.importorskip("langchain_core")
    from langchain_core.messages import AIMessage

    (tmp_path / "marker-file").write_text("x")

    class ScriptedModel:
        def bind_tools(self, _tools):
            return self

        async def ainvoke(self, messages):
            if messages[-1].type == "tool":
                return AIMessage(content="result: " + messages[-1].content)
            return AIMessage(content="", tool_calls=[
                {"name": "list_directory", "args": {"path": str(tmp_path)}, "id": "call-1"}])

    handler = importlib.import_module("langgraph_example").make_handler(ScriptedModel())
    owner = Owner(answer)
    text = asyncio.run(collect(handler("list it", ask=owner)))
    assert len(owner.asked) == 1 and str(tmp_path) in owner.asked[0]
    assert ("marker-file" in text) is listed
    assert ("not approve" in text) is (not listed)


@pytest.mark.parametrize("answer, blocked", [("yes", None), ("no", False)])
def test_crewai_before_tool_call_hook_becomes_query(answer, blocked):
    pytest.importorskip("crewai")
    from crewai.hooks import ToolCallHookContext

    gate = importlib.import_module("crewai_example").make_gate

    async def scenario():
        owner = Owner(answer)
        context = ToolCallHookContext(tool_name="list_directory", tool_input={"path": "/tmp"}, tool=None)
        verdict = await asyncio.to_thread(gate(owner, asyncio.get_running_loop()), context)  # CrewAI runs it off-loop
        assert len(owner.asked) == 1
        return verdict

    assert asyncio.run(scenario()) is blocked


@pytest.mark.parametrize("answer, behavior", [("yes", "allow"), ("no", "deny")])
def test_claude_agent_sdk_can_use_tool_becomes_query(answer, behavior):
    pytest.importorskip("claude_agent_sdk")
    can_use_tool = importlib.import_module("claude_agent_sdk_example").make_can_use_tool(Owner(answer))
    result = asyncio.run(can_use_tool("Bash", {"command": "ls"}, None))
    assert result.behavior == behavior


@pytest.mark.parametrize("answer, approved", [("yes", True), ("no", False)])
def test_openai_agents_needs_approval_becomes_query(tmp_path, answer, approved):
    pytest.importorskip("agents")
    from agents import Model, ModelResponse, Usage
    from openai.types.responses import (
        ResponseFunctionToolCall,
        ResponseOutputMessage,
        ResponseOutputText,
    )

    (tmp_path / "marker-file").write_text("x")

    class ScriptedModel(Model):
        async def get_response(self, system_instructions, input, *args, **kwargs):
            items = input if isinstance(input, list) else []
            output = next((i for i in items if i.get("type") == "function_call_output"), None)
            if output is None:
                item = ResponseFunctionToolCall(type="function_call", call_id="call-1", name="list_directory",
                                                arguments=json.dumps({"path": str(tmp_path)}))
            else:
                item = ResponseOutputMessage(id="m1", type="message", role="assistant", status="completed",
                                             content=[ResponseOutputText(type="output_text", annotations=[],
                                                                         text="result: " + str(output["output"]))])
            return ModelResponse(output=[item], usage=Usage(), response_id=None)

        def stream_response(self, *args, **kwargs):
            raise NotImplementedError

    handler = importlib.import_module("openai_agents_example").make_handler(ScriptedModel())
    owner = Owner(answer)
    text = asyncio.run(collect(handler("list it", ask=owner)))
    assert len(owner.asked) == 1 and "list_directory" in owner.asked[0]
    assert ("marker-file" in text) is approved
