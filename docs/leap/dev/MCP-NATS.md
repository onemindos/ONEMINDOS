<!-- SPDX-License-Identifier: Apache-2.0 -->
# `onemind mcp` over NATS (META-HARNESS MH-8)

Same stdio bridge as [MCP.md](MCP.md) §7, different wire. Instead of an HTTP bearer token, the
bridge connects to the box's NATS with the agent's **NKEY** (a key pair; the box stores only the
public half) and sends each JSON-RPC message as a NATS request on
`onemind.request.agent.<agent>.mcp`. The gateway still decides everything: an agent can read and
request, never approve. The broker only lets that key publish on its own subject.

Prerequisite: the owner registered the agent's public NKEY on the Agents screen (MH-3). The seed
file (`nsc`/`nk -gen user` output) stays on your machine, mode 0600; it is never put in a client config.

Check by hand:

```
onemind mcp --nats nats://hub.local:4222 --nkey-seed ~/.config/onemind/agent.nk --agent cc-mac
```

A new agent first answers JSON-RPC error -32003 "awaiting approval" until the owner approves it.
No hub, wrong key or an unknown agent token shows as "OneMind hub unreachable".

## Claude Code

```
claude mcp add onemind -- onemind mcp --nats nats://hub.local:4222 --nkey-seed ~/.config/onemind/agent.nk --agent cc-mac
```

## Codex (`~/.codex/config.toml`)

```toml
[mcp_servers.onemind]
command = "onemind"
args = ["mcp", "--nats", "nats://hub.local:4222", "--nkey-seed", "/home/you/.config/onemind/agent.nk", "--agent", "codex-box"]
```

## OpenCode (`opencode.json`)

```json
{
  "mcp": {
    "onemind": {
      "type": "local",
      "command": ["onemind", "mcp", "--nats", "nats://hub.local:4222", "--nkey-seed", "/home/you/.config/onemind/agent.nk", "--agent", "oc-box"],
      "enabled": true
    }
  }
}
```

## Hermes (`config.yaml`)

```yaml
mcp_servers:
  onemind:
    command: onemind
    args: [mcp, --nats, "nats://hub.local:4222", --nkey-seed, /home/you/.config/onemind/agent.nk, --agent, hermes-box]
```

Replace `hub.local`, the seed path and the agent token with your own. The snippets hold a seed
file path, never the seed. The Codex, OpenCode and Hermes key names follow each tool's public
docs as remembered; UNVERIFIED against the installed versions.
