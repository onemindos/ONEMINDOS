---
pr: pending
branch: codex/fu2-shared-read-cache
---
The dashboard's shared-read cache (the few-second reuse of the signed-in person and notifications) is now cleared inside the fetch wrapper on every write, before it is sent and again once it settles, so every path (plain requests, SDK calls and the SDK's own retries) is covered and a read that raced a write is never reused afterwards (gate review of #1458).
