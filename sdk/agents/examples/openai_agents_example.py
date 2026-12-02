# SPDX-License-Identifier: Apache-2.0
"""OpenAI Agents SDK: `needs_approval` interruptions become OneMind queries. pip install openai-agents."""

import os

from _common import approve, list_directory, main, pieces


def make_handler(model=None):
    from agents import Agent, Runner, function_tool

    tool = function_tool(list_directory, needs_approval=True)
    agent = Agent(name="onemind", instructions="Answer briefly. Use tools when asked about files.",
                  model=model or os.environ.get("ONEMIND_MODEL", "gpt-4.1"), tools=[tool])

    async def handler(text, ask):
        result = await Runner.run(agent, text)
        while result.interruptions:  # the run stopped on a tool that needs approval
            state = result.to_state()
            for item in result.interruptions:
                if await approve(ask, item.tool_name or "tool", item.arguments or {}):
                    state.approve(item)
                else:
                    state.reject(item)
            result = await Runner.run(agent, state)
        async for chunk in pieces(str(result.final_output)):
            yield chunk

    return handler


if __name__ == "__main__":
    main(make_handler(), ["openai-agents"])
