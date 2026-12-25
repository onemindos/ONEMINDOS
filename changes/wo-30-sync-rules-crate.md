---
pr: pending
branch: wo/30-sync-rules-crate
---
The rules of the file sync engine (#700), as a small Rust crate in sync-core/ that nothing uses yet: which side wins for each path, keep both on a clash, a brake on mass deletions, and strict paths. A property test proves that no decision loses a version somebody saved, and that a broken rule is caught. It touches no disk and no network. New CI check ci-sync-core on Linux and macOS.
