---
pr: pending
branch: codex/g3b-sync-spaces-inbox-map
---
Extends the phone's offline store (G3) to Spaces, Needs you, the Inbox and the map. After each good read the phone keeps a read-only copy per box (schema version 2 of the sync database, wiped on sign-out like the rest). When the box has not answered since the app opened, Inbox, Needs you, Spaces and the Map open from that copy with a plain label saying how old it is. Approve, Refuse, Acknowledge and Mark read stay off on a copy, so nothing is ever decided from stale data and nothing is queued for later. Sync lists each copy with its age.
