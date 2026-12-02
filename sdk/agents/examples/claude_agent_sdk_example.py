# SPDX-License-Identifier: Apache-2.0
"""Claude Agent SDK: the `can_use_tool` permission callback becomes a OneMind query. pip install claude-agent-sdk."""

from _common import approve, main, pieces


def make_can_use_tool(ask):
    from claude_agent_sdk import PermissionResultAllow, PermissionResultDeny

    async def can_use_tool(tool_name, tool_input, _context):
        if await approve(ask, tool_name, tool_input):
            return PermissionResultAllow()
        return PermissionResultDeny(message="The owner did not approve this tool call.")

    return can_use_tool


def make_handler():
    from claude_agent_sdk import (
        AssistantMessage,
        ClaudeAgentOptions,
        ClaudeSDKClient,
        TextBlock,
    )

    async def handler(text, ask):
        options = ClaudeAgentOptions(can_use_tool=make_can_use_tool(ask), allowed_tools=[])
        async with ClaudeSDKClient(options) as client:  # can_use_tool needs the streaming client
            await client.query(text)
            async for message in client.receive_response():
                if isinstance(message, AssistantMessage):
                    for block in message.content:
                        if isinstance(block, TextBlock):
                            async for chunk in pieces(block.text):
                                yield chunk

    return handler


if __name__ == "__main__":
    main(make_handler(), ["claude-agent-sdk"])
