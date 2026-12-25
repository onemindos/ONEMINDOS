---
pr: pending
branch: wo/05-builtin-app-storage-ext4
---
Notes, Calendar and the other built-in apps can open and save on boxes whose data disk is ext4 (ARM64, Raspberry Pi 5 and most cloud images). First boot runs with a private umask, so the folder /data/storage it made there was closed to everyone but root, and the gateway, which runs as its own user, answered 503 storage_unavailable for every built-in app. First boot now lets the gateway's group pass through that folder (root:onemind 0710) and sets this again on every boot, so a box that is already set up is repaired the next time it starts. Boxes with a btrfs data disk are unchanged.
