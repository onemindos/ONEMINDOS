---
pr: pending
branch: feat/tips-agent-tool
---
Agents can search the tips that ship with OneMind: GET /v1/tips/search and the read-only MCP tool tips_search return tip text, ids and buttons, never anyone's seen or dismissed state. The tool needs docs:read granted by name, is hidden and refused while Tips is switched off, and runs in the App SDK refusal harness.
