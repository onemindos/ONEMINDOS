---
pr: pending
branch: wo/33-sync-loss-test-accidents
---
The loss test for the file sync engine, part 2 (#701, #700): 22 named accidents that take any engine (a crash, a lost connection, a sign-out or an edit at every single call, 10,000 files renamed, a missing disk, an older backup and more), one list of checks per interface that the pretend parts pass now and the real ones must pass later, and a nightly run with 20,000 random stories. Test code only; nothing uses it yet.
