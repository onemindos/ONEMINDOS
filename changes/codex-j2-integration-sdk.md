---
pr: pending
branch: codex/j2-integration-sdk
---
Adds the Python integration SDK (lane J2, sdk/integrations/python): a Door that registers devices and posts their telemetry through the bridge intake, an Adapter that serves approved actuate commands and the stop and checks every gateway dispatch token (signature, audience, verb, body hash, expiry, single use, approved action) before a handler runs, and a simulated rover that is clearly marked as a simulator, moves only on an approved drive and halts on stop. Registered devices now appear in GET /v1/fabric as Fabric nodes of kind device (owners and adults) and on OneMap with the name and type from their identity. An end-to-end test drives the rover through the real gateway: intake, Approvals with passkey and hold, the dispatch token and Stop.
