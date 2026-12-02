---
pr: pending
branch: codex/g3-local-sync
---
The phone keeps one local copy of each built-in app's records in its private expo-sqlite database. It pulls on open and again when the box reports a record change, shows the saved copy when the box is out of reach, and queues new, edited and deleted records made offline, then replays them in order with idempotency keys when the box answers. A change the box cannot take because the record moved on is kept and shown next to the box version, with Keep mine or Use the box version; refused changes stay visible until retried or discarded. A banner on every screen and a new Me, Sync screen show Offline, last synced time, waiting changes and conflicts.
