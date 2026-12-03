---
pr: pending
branch: ma/fr5-stream-recheck-and-audit-utf8
---
Every long-lived gateway stream now checks its caller again while it is open, like GET /v1/events (V-04). The system service logs and system journal follow streams, the app logs follow stream and the data-record stream re-check at least every 15 s: a signed-out session, a disabled person, a revoked token or the agent kill switch ends the stream, even a quiet one (the host or kubectl read is cut), with an `end` event whose reason is credential_revoked. Audit text is now always valid UTF-8 (V-07): audit.py replaces a lone UTF-16 surrogate (which invalid UTF-8 becomes) with U+FFFD and decodes bytes with replacement in the event, principal, action id and data of every record before it is hashed, so such text can no longer break the audit chain. This change builds on the events-stream re-check of PR #1615 (branch codex/fx-core-authz).
