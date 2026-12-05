---
pr: pending
branch: alpha/plan-changed
---
F-42: an app install or update approval no longer fails with 409 plan_changed just because a machine's heartbeat moved (free memory, a busy or stale report) between the request and the approval. The approval and the dispatch keep the machine the requested plan named while it can still run the app, and the executor pins the pods to that machine. A different machine, pin, image, version or permission is still a different plan and is refused.
