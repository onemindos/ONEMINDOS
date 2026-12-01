---
pr: pending
branch: codex/b7-durable-node-bus
---
Give installer hubs the same disk-capped JetStream streams as appliance hubs. Joined nodes store events in their local outbox and verify owner-approved fleet update jobs before applying the exact signed release through TUF and RAUC.
