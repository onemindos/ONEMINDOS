---
pr: pending
branch: review/idempotency-exemptions
---
Idempotency review of three exempt routes. POST /v1/dictation/transcribe with save=true and POST /v1/ssh/sessions could create a duplicate (a second saved note, a second audit line) when a client retried after a lost reply, so both now take an optional Idempotency-Key and their exemptions are gone: the same key returns the note already filed (dictation, without running the speech engine again) or writes no second audit line (SSH session report). POST /v1/notifications/test stays exempt: a retry is only another labelled test to the same person, and it is capped per minute, so its reason is now precise.
