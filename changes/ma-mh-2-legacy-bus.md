---
pr: pending
branch: ma/mh-2-legacy-bus
---
Legacy now registers the agents micro service on the hub, so stock Synadia callers find it with the service discovery request. Its heartbeat and status reply carry session and the endpoints, and the prompt endpoint declares max_payload, attachments_ok and min_sender_trust. Legacy declares min_sender_trust as any for now, because it enforces its own per-turn ticket and the hub does not sign prompts yet; signed comes with the verification step. Tests run against a real nats-server.
