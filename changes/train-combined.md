---
pr: pending
branch: train/combined
---
The combined train: the next core train (#1643), Market 3.0 (#1644) and the features train (#1645) in one branch, plus the smoke F28 harness read fix, so they share one full CI run. Each merged train and branch keeps its own fragment. #1642's merge-queue routing is kept (the PostgreSQL shards take the onemind-mq pool in the merge queue), but its 8 PostgreSQL shards give way to the core train's 20 (60-minute timeout; SQLite stays 6 shards with a 30-minute timeout). A lobby approval (MH-6) now asks for the same L2 step-up as registering an agent's NATS key (#1322 review): both register a key on the agent bus, and the lobby was the one path without it. The step-up on PUT /v1/agents/{name}/nats-key binds to the fields the request sent, so MH-3's optional binding field does not change the body a client approves.
