---
pr: pending
branch: fix/1117-rollback-data-format
---
Refs #1117. The boot check now compares the mounted data format with the stored format marker before its first write. An older slot that encounters mounted btrfs or encrypted data it cannot use enters read-only recovery even when the marker is missing or obsolete.
