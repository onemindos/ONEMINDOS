---
pr: pending
branch: fix/core-nats-flush-order
---
Fixes the "nats: timeout" flakes in the core suite's real-broker tests (Refs the merge-queue drops of 2026-12-10). nats-py 2.16 and 2.17 write a PING straight to the socket while SUB, UNSUB and PUB wait in a buffer for its flusher, so `subscribe()` then `flush()` could return before the broker had the subscription, and a message another connection sent in that gap was lost. The gateway's NATS clients (`SeedClient`, and the new `onemind_core.bus.connect` for unsigned clients) now write the buffered commands before the PING, so `flush()` means what it says: the gateway's Legacy endpoints, callout and agent subscriptions are live on the broker when it reports ready, and the tests no longer race.
