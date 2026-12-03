# SPDX-License-Identifier: Apache-2.0
"""CrewAI: a before-tool-call hook becomes a OneMind query. pip install crewai.

CrewAI tool hooks are global and synchronous, so serve one prompt at a time with this template.
"""

import asyncio
import os

from _common import QUERY_TIMEOUT_S, approve, list_directory, main, pieces


def make_gate(ask, loop):
    """The CrewAI hook: returning False blocks the tool call, None lets it run."""

    def gate(context):
        future = asyncio.run_coroutine_threadsafe(approve(ask, context.tool_name, context.tool_input), loop)
        return None if future.result(QUERY_TIMEOUT_S + 5) else False

    return gate


def make_handler(llm=None):
    from crewai import Agent, Crew, Task
    from crewai.hooks import (
        register_before_tool_call_hook,
        unregister_before_tool_call_hook,
    )
    from crewai.tools import tool

    def build(text):
        files = tool("list_directory")(list_directory)
        worker = Agent(role="Assistant", goal="Answer the owner briefly", backstory="A careful household helper.",
                       tools=[files], llm=llm or os.environ.get("ONEMIND_MODEL", "gpt-4.1"))
        task = Task(description=text, expected_output="A short answer", agent=worker)
        return Crew(agents=[worker], tasks=[task])

    async def handler(text, ask):
        gate = make_gate(ask, asyncio.get_running_loop())
        register_before_tool_call_hook(gate)
        try:
            result = await asyncio.to_thread(build(text).kickoff)  # the hook blocks that thread, not the loop
        finally:
            unregister_before_tool_call_hook(gate)
        async for chunk in pieces(str(result.raw)):
            yield chunk

    return handler


if __name__ == "__main__":
    main(make_handler(), ["crewai"])
