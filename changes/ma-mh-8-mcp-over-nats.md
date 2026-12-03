---
pr: pending
branch: ma/mh-8-mcp-over-nats
---
META-HARNESS MH-8: `onemind mcp` can now carry MCP over NATS. With `--nats`, `--nkey-seed` and `--agent` the stdio bridge connects with the agent's NKEY and sends each message as a request on onemind.request.agent.TOKEN.mcp, so no bearer token sits in a client config and the broker limits the key to its own subject. HTTP stays the default. A docs page gives the config for Claude Code, Codex, OpenCode and Hermes. Tested against a real nats-server that accepts only NKEYs.
