---
pr: pending
branch: alpha/boot-powercut
---
A power cut can no longer leave the data disk unmountable. /data on btrfs is now remounted with notreelog next to flushoncommit (data-durable): an fsync commits the transaction instead of writing btrfs's tree log, so there is never a log to replay after a cut. CI run 47688869796 (train #1785) showed why: after the F35 power cut during a Files upload, Linux 6.12's log replay stopped with "Object already exists (Failed to recover log tree)", /data would not mount on any later boot and the box stayed in recovery mode. An fsync still returns only once its data is on the disk. The powercut harness also prints the gateway's journal when F35's control upload fails (CI #1739: curl exit 7 right after the Files list answered).
