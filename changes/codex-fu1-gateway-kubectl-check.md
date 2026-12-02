---
pr: pending
branch: codex/fu1-gateway-kubectl-check
---
The gateway now starts even when k3s is down or its cluster credential is missing, so Stop, sign-in and the dashboard always come up. The `kubectl auth can-i` check moved out of the gateway unit's ExecStartPre (and the container overlay's entrypoint) into the Kubernetes executor, which runs it before each approved action until it passes and fails only that action, with nothing applied and a plain message (gate review of #1458).
