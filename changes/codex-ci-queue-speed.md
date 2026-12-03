---
pr: 1642
branch: codex/ci-queue-speed
---
CI: a faster merge queue, with every test still run once per queue entry. The PostgreSQL leg of ci-core (the longest job of a queue entry, measured at 23 to 60 minutes per shard) now runs as 8 shards instead of 4, so each shard holds half as many tests (about 1,350, none over 25 seconds); in the combined train the core train's 20 shards replace this count. In the queue the three required jobs that need Docker (the PostgreSQL shards, mqtt-bridge and the x86 rauc-build) now try the merge-queue runner pool first (MQ_RUNNER, merge_group only, never a pull request), like the other queue jobs already did, instead of waiting behind pull-request image and battery jobs on onemind-kvm. scripts/ci-runner/README.md says why a few runners should carry only the onemind-mq label, and the runner policy tests pin the new routing.
