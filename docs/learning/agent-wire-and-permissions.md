<!-- SPDX-License-Identifier: Apache-2.0 -->
# The agent wire, in plain words

**For:** Zeus (learning track) · **Date:** 2026-12-02
**Status:** founder-requested learning note. It explains decision [D-042](../DECISIONS.md) and adds no code.

## What was decided
- **One shared language for agents.** AI agents (Claude Code, Codex, Hermes and others) talk to a OneMind box using the Synadia Agent Protocol, carried over the box's message bus (NATS). We use an existing standard instead of inventing our own.
- **The gateway still decides.** The protocol only carries messages. The gateway is the one place that says yes or no (D-029). The bus can say "no" and carry what the gateway signed; it never says "yes" on its own.

## Two rules that follow
1. **Permission questions always go to a person.** If an agent asks "may I delete this?" or "may I run this?", a human answers on the Approvals screen. Another AI is never allowed to answer for them. If the box cannot tell whether a question is a permission or a simple clarification, it treats it as a permission. When unsure, ask a person.
2. **An agent keeps only its own machine's powers.** An agent running on your laptop can still do what your laptop lets it do, whatever OneMind says. OneMind controls what it hands out (bus access, tools, data, devices) and fully contains only the agents it installs itself, in a sandbox. For other agents the screen says so honestly, and recommends turning on the agent's own ask-first mode.

## Still open
The protocol is an early draft, so it may change; we pin one version and test against it. We also do not copy its spec text into our repo.

Design details: `META-HARNESS.md` §2.4 (not in this repo yet).
