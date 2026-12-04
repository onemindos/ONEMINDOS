---
pr: pending
branch: codex/x6-continuity
---
The box can now remember what you have open on one of your devices so another of your devices can pick it up (GET, PUT and DELETE /v1/me/continuity). Only a pointer is kept (a kind, an onemind:// link and a title), one per device, for 12 hours, and only you can read yours: no other person, the owner included. Turning sharing off on a device deletes its pointer at once.
