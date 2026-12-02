# SPDX-License-Identifier: Apache-2.0
"""Print the public registration key or run an approval-gated echo agent."""

import asyncio
import os
import sys
from pathlib import Path

from onemind_agents import Agent, Identity, credential_from_file, public_key


async def echo(prompt):
    yield "You asked: "
    yield prompt


async def main():
    seed = Path(os.environ["ONEMIND_AGENT_SEED_FILE"])
    if sys.argv[1:] == ["--public-key"]:
        print(public_key(seed))
        return
    identity = Identity(os.environ["ONEMIND_AGENT_NAME"], os.environ["ONEMIND_AGENT_OWNER"],
                        os.environ.get("ONEMIND_AGENT_SESSION", "default"))
    async with await Agent.connect(os.environ["ONEMIND_NATS_URL"], seed=seed, identity=identity) as agent:
        await agent.serve(echo, capabilities=["echo"])
        if credential := os.environ.get("ONEMIND_AGENT_CREDENTIAL_FILE"):
            tools = await agent.wait_for_approval(
                os.environ["ONEMIND_GATEWAY_URL"], credential_from_file(Path(credential)))
        else:
            tools = await agent.wait_for_approval()
        print("Scoped tools: " + ", ".join(tool["name"] for tool in await tools.list()))
        await asyncio.Event().wait()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
