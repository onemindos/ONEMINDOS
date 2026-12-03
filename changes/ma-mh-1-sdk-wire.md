---
pr: pending
branch: ma/mh-1-sdk-wire
---
The Python and TypeScript agent SDKs now serve prompts through the Synadia agent service libraries (synadia-ai-agent-service and @synadia-ai/agent-service) instead of hand-written wire code. After the owner approves an agent it registers the agents micro service, so stock callers find it with the service discovery request, and it advertises max_payload in the protocol format (16KB). Heartbeats and status replies carry session, protocol_version and the endpoints, and attachments are an option the agent turns on (off by default, refused with a 400 before the acknowledgement). Before approval the agent still only sends its heartbeat and answers status, so a candidate needs no extra broker rights. Reply chunks now use the protocol's plain string form. Tests run against a real nats-server and include the stock Synadia caller discovering and prompting the Python agent. The Go SDK is not changed here.
