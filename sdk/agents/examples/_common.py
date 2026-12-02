# SPDX-License-Identifier: Apache-2.0
"""Shared by the framework templates: run one as a OneMind agent, and map its approval hook to a query.

An approval hook in any framework ("may I run this tool?") becomes a `query` chunk in the prompt's reply
stream. The hub files it as an Approvals card and the owner decides. Only an explicit yes allows: a
timeout, an error or any other answer denies, so the agent never actuates without a human.
"""

import asyncio
import json
import os
import sys
from pathlib import Path

from onemind_agents import Agent, Identity, public_key

QUERY_TIMEOUT_S = 300
YES = {"yes", "y", "allow", "approve", "approved"}


async def approve(ask, tool: str, arguments) -> bool:
    """Ask the owner through the hub. True only for an explicit yes; anything else is no."""
    shown = arguments if isinstance(arguments, str) else json.dumps(arguments, default=str)
    try:
        answer = await ask(f"Allow {tool}({shown[:300]})? Reply yes to allow.", timeout=QUERY_TIMEOUT_S)
    except Exception:  # noqa: BLE001  QueryTimeout, a dropped stream, a bad reply: all mean no
        return False
    return isinstance(answer, str) and answer.strip().lower() in YES


def list_directory(path: str = ".") -> str:
    """The tool every template gates: list the entries of a directory (read-only, truncated)."""
    return "\n".join(sorted(os.listdir(path))[:200])


async def pieces(text: str, size: int = 8000):
    """Split a final answer into reply chunks under the protocol's 16 KB frame limit."""
    for start in range(0, max(len(text), 1), size):
        yield text[start:start + size]


async def run(handler, capabilities=()):
    """Serve `handler(text, ask=ask)` as an approval-gated OneMind agent (same env as echo.py)."""
    seed = Path(os.environ["ONEMIND_AGENT_SEED_FILE"])
    if sys.argv[1:] == ["--public-key"]:
        print(public_key(seed))
        return
    identity = Identity(os.environ["ONEMIND_AGENT_NAME"], os.environ["ONEMIND_AGENT_OWNER"],
                        os.environ.get("ONEMIND_AGENT_SESSION", "default"))
    async with await Agent.connect(os.environ["ONEMIND_NATS_URL"], seed=seed, identity=identity) as agent:
        await agent.serve(handler, capabilities=list(capabilities), queries=True)
        await agent.wait_for_approval()
        await asyncio.Event().wait()


def main(handler, capabilities=()):
    try:
        asyncio.run(run(handler, capabilities))
    except KeyboardInterrupt:
        pass
