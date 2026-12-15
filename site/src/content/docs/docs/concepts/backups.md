---
title: Backups
description: "How PRODUCT_NAME backups work: restic, hourly snapshots, a copy off the box, verified restores, and a format you can leave with."
status: mixed
---

<!-- SPDX-License-Identifier: Apache-2.0 -->

:::note[Built, needs a destination]
Backups are built and wired in: the gateway has `/v1/backups/*` and `/v1/restores` routes, the dashboard has a Backups screen, the `onemind backup` command exists, and `deploy/install.sh` sets up the backup agent on a hub. **Nothing is copied until the owner adds a destination** (a USB disk, another PRODUCT_NAME hub or S3-compatible storage), approves it, and saves the emergency kit. Parts of the design below, such as escrow keys and restore onto different hardware, are still the plan; the [Backups guide](../../guides/backups/) says what works today. Design source: [research 06](https://github.com/onemindos/ONEMINDOS/blob/main/research-output/06-backups-recovery.md).
:::

## What it does and what is planned

- **Engine: restic.** A standard, documented, BSD-licensed format. If OneMind disappears, you can restore with plain restic.
- **3-2-1 by default.** Hourly snapshots kept on a grandfather-father-son schedule, plus a copy off the box: to another PRODUCT_NAME hub (append-only), or to any S3-compatible storage.
- **The whole box, not just files.** The k3s datastore (with its token and encryption config), every app's data, and the app list as plain YAML.
- **App-consistent.** Each app's manifest will declare how to back it up: hot or cold, commands to run before and after, SQLite databases to copy safely, paths to skip.
- **Three keys.** A key on the device, your own recovery key, and optional escrow. You finish setup only after saving the emergency kit. Keys are never derived from a short password.
- **Verified restores.** A daily partial read check, a weekly scratch restore with app health probes, and a dashboard line that says "last verified restore". You get an alert when backups go stale or fail.
- **Two restore modes.** Portable (to different hardware or another architecture) and exact (same hardware). You can restore during onboarding of a new box.

## Who may do what

Agents may **start** a backup and **read** backup status. **Restores, key changes, destination changes and deletions always need a human**, because restoring an attacker's snapshot hands them the box.

## Storage

Installed apps keep their data when you remove them: a plain app removal deletes the app's workloads but keeps its volumes, and the data goes only through a separate "delete data" action ([`core/onemind_core/executors.py`](https://github.com/onemindos/ONEMINDOS/blob/main/core/onemind_core/executors.py), contract §12.5). The developer install sets up an `onemind-local` storage class whose volumes survive deleting their claim.
