---
pr: pending
branch: codex/j4-integration-conformance
---
Integration conformance suite (lane J4): `onemind-integration-conformance` plays the box for one device adapter and runs seven checks (join, scopes, telemetry shapes, approval on actuate with forged, expired and replayed dispatch tokens refused, link-loss safe state when the box is unreachable, Stop answered even offline, and letting go after a revoke), then writes an `onemind.integration.conformance/v1` record for the Market. Adds the website guide Build an integration and runs in ci-sdk.
