---
pr: pending
branch: ma/mh-7-agent-join
---
Meta harness MH-7: `onemind agent join` is the agent's side of the lobby. It makes an NKEY seed (or reuses the one it made before), downloads the box CA (checked against `--pin` when given), writes a NATS CLI context that points at both, and prints the pairing code the owner types plus the stock-plugin settings `NATS_CONTEXT` and `SYNADIA_OWNER`. The seed stays in your own config dir (mode 0600) and is never printed. `--nats-url` defaults to tls://<hub host>:4222.
