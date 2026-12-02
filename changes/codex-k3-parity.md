---
pr: pending
branch: codex/k3-parity
---
Lane K3: one more feature reachable by AI agents through the box's own door. The new read-only MCP tool `get_box_status` returns the same needs-attention view as `GET /v1/status` (alerts, approvals, apps, storage, backups, updates, mesh and host, each with a state and when it was read), with the same rule as the route (owner, adult and agent read; guest and child do not). It uses the existing `monitoring:read` scope, now accepted on agent tokens and held by the reader and default bundles. The route leaves the AWAITING_TOOL list, which can only shrink.
