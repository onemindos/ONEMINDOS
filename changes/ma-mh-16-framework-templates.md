---
pr: pending
branch: ma/mh-16-framework-templates
---
sdk/agents/examples now has agent templates for the OpenAI Agents SDK, LangGraph, CrewAI, Pydantic AI and the Claude Agent SDK, each 100 lines or fewer. Each maps its framework's approval hook (needs_approval, interrupt, before-tool-call hook, deferred tool approval, can_use_tool) to a query chunk in the reply stream, so the owner decides on an Approvals card; only an explicit yes allows, and a timeout or error denies. The Python agent SDK gains serve(..., queries=True), which hands the handler ask(); it answers on the agent's own _INBOX_<name>. prefix because the library's stream.ask uses a prefix the hub refuses. Tests cover the mapping per framework with scripted models, and a query round trip against a local nats-server. Not done: runs against a live model (no model keys), and the hub side that answers a query chunk on a live stream (MH-10 notes the same gap).
