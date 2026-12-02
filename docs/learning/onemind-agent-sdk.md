<!-- SPDX-License-Identifier: Apache-2.0 -->
# Plug an agent into OneMind

Lane E2 covers [AI-2, AI-5 and AI-9](../REQUIREMENTS.md#3-ai-native-os). An agent uses a NATS user key to identify itself to the broker and a separate scoped credential to call the gateway. The seed is the private half of the NATS key and stays with the agent.

## Connect and join

1. Set `ONEMIND_AGENT_SEED_FILE` to the agent's NATS user seed file. From the repository root, use `uv run --project sdk/agents/python python sdk/agents/examples/echo.py --public-key` for the public key. Have the owner register that public key for the chosen `agent:<name>` in OneMind. Keep the seed on the agent host.
2. Set `ONEMIND_AGENT_NAME` to that name, `ONEMIND_AGENT_OWNER` to a routing label and, optionally, `ONEMIND_AGENT_SESSION` to a name for this instance. Set `ONEMIND_NATS_URL` and `ONEMIND_GATEWAY_URL` to the hub endpoints. Set `ONEMIND_AGENT_CREDENTIAL_FILE` to a private file where the approved gateway credential will be delivered.
3. Run `uv run --project sdk/agents/python python sdk/agents/examples/echo.py`. The first heartbeat places the pre-registered agent in the discovery queue. The agent waits while the owner reviews the requested scopes in Approvals. With B9, the owner separately provisions the scoped credential after approval and delivers it to the agent's credential file. The agent checks the grant through `tools/list` before handling prompts.

A read-only grant such as `nodes:read` can list node tools. Ask the owner for the exact action scopes needed. A call to `request_action` returns a request reference and state. OneMind applies its approval and physical safety rules before executing anything. Keep the gateway's HTTPS certificate verification on and use the box CA where needed.

## Use the SDK

- Python lives in [sdk/agents/python](../../sdk/agents/python). Use `Agent.connect`, `serve`, `wait_for_approval` and `Tools`. The echo template shows credential-file delivery.
- TypeScript lives in [sdk/agents/ts](../../sdk/agents/ts). Use the Node client and an asynchronous prompt handler.
- Go lives in [sdk/agents/go](../../sdk/agents/go). Use the NATS-backed client and a handler that emits chunks.

The SDKs send a heartbeat immediately and then every 30 seconds. Prompts can be plain UTF-8 or a JSON object with a `prompt` field. Replies begin with a status acknowledgement, send response chunks, then end with an empty NATS message. The gateway controls access. Names embedded in the subject are routing labels. [Synadia Agent Protocol](https://github.com/synadia-ai/synadia-agent-sdk-docs/blob/main/core-protocol.md)
