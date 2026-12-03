# SPDX-License-Identifier: Apache-2.0
"""Pydantic AI: deferred tool approval becomes a OneMind query. pip install pydantic-ai-slim[openai]."""

import os

from _common import approve, list_directory, main, pieces


def make_handler(model=None):
    from pydantic_ai import Agent, DeferredToolRequests, DeferredToolResults, ToolDenied

    agent = Agent(model or os.environ.get("ONEMIND_MODEL", "openai:gpt-4.1"),
                  output_type=[str, DeferredToolRequests], instructions="Answer briefly.")
    agent.tool_plain(requires_approval=True)(list_directory)

    async def handler(text, ask):
        result = await agent.run(text)
        while isinstance(result.output, DeferredToolRequests):  # the run stopped on tools awaiting approval
            verdicts = DeferredToolResults()
            for call in result.output.approvals:
                allowed = await approve(ask, call.tool_name, call.args_as_dict())
                verdicts.approvals[call.tool_call_id] = True if allowed else ToolDenied("The owner did not approve")
            result = await agent.run(message_history=result.all_messages(), deferred_tool_results=verdicts)
        async for chunk in pieces(result.output):
            yield chunk

    return handler


if __name__ == "__main__":
    main(make_handler(), ["pydantic-ai"])
