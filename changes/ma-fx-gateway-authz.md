---
pr: pending
branch: ma/fx-gateway-authz
---
Gateway authz fixes from the rv4 review. GET /v1/events now checks its caller again while it is open, at least every 15 s and at once after a sign-out, a revoked session or token, a disabled or changed account or the agent kill switch, and ends the stream with stream.reset {reason: credential_revoked} when the check fails (G-01). A stream slot is now given back even when the client leaves before the first read (G-07). An owner approval of an action that has a plan fingerprint must name that plan_sha256 by default, for lifecycle, feature and handled types (409 plan_unchecked or plan_changed); only a client that names itself in the OneMind-Legacy-Client header may approve unbound, and the audit line records it (G-03). The Python and TypeScript SDKs take the plan on approve, and onemind apps enable/disable --yes sends it.
