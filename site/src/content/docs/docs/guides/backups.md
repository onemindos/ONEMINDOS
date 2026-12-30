---
title: Backups
description: How to back up a PRODUCT_NAME hub today, what is on by default, and what still needs setup or is not built.
status: mixed
---

<!-- SPDX-License-Identifier: Apache-2.0 -->

:::caution[A backup needs a destination you add]
The backup feature is installed and switched on by the developer install, but it has **no destination** until you add one and approve it. Until then nothing is copied off the box. Do not keep the only copy of anything important on a PRODUCT_NAME hub.
:::

## What is on by default

- On a hub installed with `deploy/install.sh`, the script installs restic (pinned by checksum), the `onemind-local` storage class, the backup agent inside `onemindd`, and sets `ONEMIND_BACKUPS_ENABLED=1` for the gateway ([`deploy/backup.sh`](https://github.com/onemindos/ONEMINDOS/blob/main/deploy/backup.sh)).
- The gateway then runs hourly backups, with each app's own backup hooks, once a destination exists.
- The OS image's first-boot code sets up the same agent on a hub (`IMG-BACKUP-01`). UNVERIFIED: whether an image you flash has a working backup path out of the box; it has not been tested end to end on a released image.

## What you must set up

1. Open **Backups** in the dashboard (or use `onemind backup status`).
2. Add a destination: a USB disk, another PRODUCT_NAME hub, or S3-compatible storage. Adding one is an action an owner approves.
3. Save the **emergency kit** (your recovery key). Setup stays blocked until you confirm it.

## What you can do

| Task | Dashboard | Command |
|---|---|---|
| See whether the box is backed up | Backups | `onemind backup status` |
| Back up now (the whole box, or one app) | Request backup | `onemind backup run [--app APP]` |
| Check a backup restores | Verify | `onemind backup verify` (restores into a scratch area) |
| List snapshots | Backups | `onemind backup snapshots` |
| Restore an app or one path | Restore | `onemind backup restore SNAPSHOT_ID --app APP [--path P]` |

Backups use [restic](https://restic.net), so the repository is in a standard format. A restore first takes a backup of the current data, so it can be undone, and an app restore that fails its health checks puts the old data back.

**Who may do what:** an AI agent may request a backup and read status. Restores, key changes, destination changes and deletions need a person to approve.

## Removing apps and uninstalling

- **Removing an app keeps its data.** Deleting the data is a separate action.
- **Uninstalling deletes every app's data.** `sudo deploy/install.sh --uninstall` removes k3s and everything stored in it. It keeps the gateway's own records (database and audit log in `/var/lib/onemind`) unless you add `--purge`.
- **A broken disk loses everything on it** unless you added a destination off the box.

## Not built yet

- Restoring a whole box onto new hardware from the dashboard.
- Escrow keys.
- Alerts when backups stop (UNVERIFIED how far they go today).

The design is in [Backups](../../concepts/backups/).
