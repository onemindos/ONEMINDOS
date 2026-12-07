# Native app audit: Backups, updates, storage and recovery

Audited 2026-12-07 on the `research-debian-deep` checkout. Read-only audit; no code changed. Not legal advice (licences below are read from Debian's copyright files and are a starting point for counsel, nothing more).

## The answer first

**Daily-use ready: almost. Score 6.5 / 10.**

The engine is real and unusually careful: encrypted hourly copies with restic, owner-approved restores that undo themselves, a printed emergency kit, A/B updates with automatic rollback, disk health, a rescue system. What stops it being a daily app is not the engine. It is five things a person expects on day one and does not get:

1. You cannot restore the **whole box** from the screen (the page says so itself, `dashboard/src/pages/Backups.tsx:130`).
2. You cannot choose **how long copies are kept or how often they run** (hourly only, fixed keep rules).
3. Backups can only go to USB, another OneMind box, a restic server or S3. No **NAS, SFTP, Google Drive-style cloud** (the things people actually own).
4. **Offline updates from a USB stick** exist only on the command line (`cmd/onemind/cli/update.go:46`), not on the Updates screen.
5. The **phone** can only look and ask; it cannot show a restore point or a disk warning.

Plain words for a new founder: *system software* is the layer under the apps (kernel, disks, boot, updates). Everything in this audit is system software OneMind already owns. `apt` (Debian's package tool) is how a normal Debian box updates itself; OneMind deliberately does **not** use apt for the OS: it swaps whole signed images (A/B via RAUC), which is safer, and uses Debian packages only as the ingredients when the image is built.

## What it does today (traced: screen -> call -> route -> effect)

Status: **W** works with real data, **P** partly, **S** stub or hidden, **M** missing.

| Feature | St | Trace (file:line) |
|---|---|---|
| Backup health card, last success, last verified restore, next run | W | `Backups.tsx:46-48` polls `/v1/backups/status`, `/destinations`, `/runs`; gateway `core/onemind_core/backups/service.py` (status), `routers/backups.py` |
| Hourly automatic backup, minute fixed per box | W | `backups/settings.py:27` (`schedule=True`), `service.py:240-277` schedule loop, audited as policy-approved; agent runs restic (`internal/backup/agent.go`) |
| "Request backup" (whole box) | W | `Backups.tsx:56-77` POST `/v1/backups/runs`, files an approval; nothing runs unapproved |
| Destinations: USB, other OneMind box, restic REST, S3 | W | `backups/Destinations.tsx:13-18`; USB must be a mounted disk, else run refused `internal/backup/agent.go:326-333` |
| Keep rules (24 hourly, 7 daily, 4 weekly, 12 monthly) | P | defaults in `internal/backup/config.go:236`, applied by `forget` `agent.go:405-430`; **no screen or API to change them** |
| Verified restore (daily check, weekly scratch restore) and "verified" badge | W | `Backups.tsx:139` `VerificationsSection`; `core/.../backups/README.md` API table; failure opens a Critical alert |
| Restore one app, one folder or one file, with automatic undo | W | `backups/Restore.tsx`; `POST /v1/restores`; saves today's data first, rolls back if the app does not come up (README "In plain words") |
| Restore into a new folder in Files (non-destructive) | W | `target: new_folder`, README API table; CLI `backup restore --new-folder` `cli/backup.go:113` |
| Browse a snapshot, download one file | W | `GET /v1/backups/snapshots/{id}/tree`, `/file` (owner only, audited) |
| Restore an app from another box's backup | W | `backups/OtherBox.tsx:137`; CLI `box-restore` `cli/box_restore.go` |
| Whole-box restore on a running box | M | refused by design (README "v0 choices": "refused on a running box"); `Backups.tsx:130`; `cli/backup.go:118` |
| Whole-box recovery on a fresh box (find newest copy, check against kit) | P | `backups/Copies.tsx:59,87`; `internal/backup/boxrecovery.go:171` `RecoverExactUSB`; not yet a guided "new hardware" flow |
| Content tier (big re-downloadable files in or out of backups) | W | `backups/Content.tsx:139`; `POST /v1/backups/content` |
| Emergency kit (printed key, two groups typed back, add new destinations to it) | W | `Backups.tsx:133-134`, `RecoveryKit.tsx`, `kit.py`; setup cannot finish without it (README "cannot be skipped") |
| Box export / import (sealed settings bundle) | P | `backups/BoxBundle.tsx:1-40`; only sections `box` and `updates` are importable (`IMPORTABLE` line 36); people, apps, fabric, keys are listed but not importable |
| GitHub issues backup | W | `Backups.tsx:136` |
| OS update status per machine, slots A/B, version offered | W | `Updates.tsx:45-50` GET `/v1/os/updates`; `core/onemind_core/osupdate.py` from daemon heartbeats |
| Install update (owner approves) | P | `Updates.tsx:70-105`; real install needs the host socket; without it ends `failed: engine_unreachable` and says "run `onemind update apply`" (`osupdate.py` docstring) |
| Go back (rollback), optionally with data from before the update | W | `Updates.tsx:111-123`; pre-update btrfs snapshot `internal/datasnap/datasnap.go:1-30`; passkey approval |
| Auto-rollback after a bad boot (health gate) | W | `internal/update/engine.go`; `os/rauc/handlers/rauc-pre-install`; QEMU battery |
| Update policy (notify / auto / off) and window | W | `updates/OsSettings.tsx`, `UpdatePolicy.tsx` (app updates, dry run "what would update tonight") |
| Staged rollout wave text | W | `Updates.tsx:30-37`, `internal/update/rollout.go` |
| Update from USB / LAN share (no internet) | P | CLI only `--mirror` `cli/update.go:46-47`; no screen |
| Disk health (SMART verdict, temperature, wear), TRIM, safe-eject USB | W | `Storage.tsx:56-80`, `StorageCare.tsx:35-60`, `internal/storage/smart.go` |
| Mirror create/add/replace/remove/repair (plan first, passkey) | W | `storage/Changes.tsx`, `core/.../storage.py:1-30` |
| Monthly btrfs scrub, snapper timeline of owner files | W | `os/rootfs/Containerfile:422-425` (snapper timers, `btrfs-scrub.timer`); file versions `core/.../files/versions.py` |
| Disk encryption status | W | `storage.py:143-183` |
| Storage breakdown (what uses the space) | M | only "Used data" bytes (`Storage.tsx:57`) |
| Data disk dies at boot -> recovery mode, status page on :8080 | W | `os/recovery/README.md` §2 (QEMU TD1-TD3) |
| Rescue system on its own partition (signed UKI boards only) | W/P | `os/recovery/rescue/README.md`; GRUB-route boards keep an empty partition |
| Move from another Kubernetes cluster | W (dashboard) / P (phone read-only) | `Migrate.tsx:1-5`, `mobile/src/screens/MigrateScreen.tsx` |
| Phone: health, request backup / verify, badges | P | `mobile/src/screens/BackupsScreen.tsx:1-4` (restore deliberately dashboard-only); no storage, update or kit screens in the audited set |

## Compared with what people expect

Reference products: **Synology Hyper Backup + Active Backup** (NAS), **Time Machine** (Mac), **Home Assistant backups and OS update screen**. UmbrelOS and Proxmox Backup Server are close cousins.

| People expect | Here |
|---|---|
| "Set it and forget it" with a visible schedule and retention they can change | Fixed hourly; retention hidden |
| Backup to my NAS, an SFTP box, Dropbox/Drive/B2 | Not offered (only USB, box, restic server, S3) |
| A single "restore everything" button after a disk swap | Not on this image |
| An email or phone push when a backup fails | Critical alert exists in the box; unclear a person gets a push or mail (UNVERIFIED end to end) |
| Time Machine style "go back in time" for a file | Browse and download works; no search across restore points |
| Download a full backup to my laptop | Only the settings bundle (1 MB cap, `BoxBundle.tsx` 413 text); no full export |
| Update screen that says what changed ("release notes") before I approve | Version number only |
| Know my UPS and disks will not kill the data | SMART yes; UPS (`nut-client` is in the image) is not shown here |
| See where my space went | No |

## Gaps

Sizes: S under a day, M a few days, L a week or more. "Debian engine" is checked against the shared index (trixie).

| # | Gap | Why it matters daily | Size | Debian package or engine | Front-end work | Back-end work |
|---|---|---|---|---|---|---|
| G1 | Whole-box restore on new or wiped hardware, guided | The reason people buy backups; today restore is app by app | L | `restic` 0.18.0-1 (main; BSD-2-clause); we pin upstream 0.19.1 (`os/versions.lock.yaml:141-146`, "not_debian" noted); `rauc` 1.13-3+deb13u1 for the image side | A "New box? Restore everything" wizard from the setup screen; progress per layer | Chain app restores + `box` import + keys in order; extend `boxrecovery.go`; refuse on a running box stays |
| G2 | Schedule and retention controls | People differ: hourly is too much for a laptop, too little for a shop | M | `restic forget --keep-*` (already used); policy in our config only | Two cards: "How often", "How long to keep", with the disk-space effect shown | New `backup.settings` action (approval), pass to agent config `config.go:95-100`; replace the `adapters.ts:440` note |
| G3 | NAS / SFTP / cloud-drive destinations | Most homes have a NAS or a Drive, not an S3 bucket | M | `rclone` 1.60.1+dfsg-4 (main; Expat/MIT with BSD and Apache parts; restic has an rclone backend), `restic-rest-server` 0.13.0-2 (for box-to-box), `samba` and `nfs-kernel-server` are the other side of a NAS | Add "NAS (SMB/NFS)", "SFTP", "Cloud drive" to `Destinations.tsx:13-18` | New kinds in `internal/backup/config.go:343-366`; credentials never leave sealed store; sovereign flag must refuse third-party clouds unless owner opts in (D-sovereign) |
| G4 | Push or mail when a backup fails or goes stale | A silent failure is worse than none | S-M | `apprise` 1.9.3-1 (main; BSD-2-clause) for many channels, `msmtp` 1.8.28-3 (in image) for mail | Per-person "tell me when" toggle | Hook the existing Critical alert to the notification service; test with a dead destination |
| G5 | USB / LAN update from the screen (offline moat) | Doomsday-ready means no internet; today only CLI | S-M | `udisks2` 2.10.1-12.1+deb13u2 (in image) to detect a stick; our signed channel stays | "Update from a drive" button, shows signature verdict | Endpoint that runs `update check --mirror <mount>` as an approved action |
| G6 | Release notes + "what will change" before approving | Trust: owners approve blind today | S | `apt-listchanges` 4.8 is the Debian pattern (not needed for RAUC); we need our own changelog field in `channel.json` | Show notes in `Updates.tsx` offer row | Add `notes` to signed channel entry (`os/update/CHANNEL.md`), pass through `osupdate.py` |
| G7 | Storage breakdown (by app, files, backups, snapshots) | "Where did my space go" is the top storage question | M | `btrfs-progs` 6.14-1 (in image, GPL-2), `btrfs-compsize` 1.5-1.1, `gdu` 5.25.0-1+b8 or `ncdu` 1.22-1 as references | Stacked bar + list on `Storage.tsx` | Daemon call to `btrfs filesystem du`/usage per subvolume and per app volume |
| G8 | Full-box export to a file I can hold | Exit right ("my data, my disk") and offline copy | M | `restic` (repository copy), `gocryptfs` 2.5.1-2+b1 optional for an encrypted folder | "Download a full copy" with size estimate | Stream a restic `copy` to a chosen USB; settings bundle cap (about 1 MB) stays for settings |
| G9 | Box bundle import for people, apps, fabric, keys | Settings-only import means a new box is not "the same box" | L | none (our own envelope, `boxbundle/envelope.py`) | Extend `BoxBundle.tsx` `IMPORTABLE` | Per-layer apply in `config_apply.py` with owner-only steps; depends on #1287 stack |
| G10 | Phone: restore points list, disk warnings, update status, kit reminder | The phone is the thing you carry when the box is down | M | none | New read-only screens in `mobile/src/screens/` | Reuse existing routes; no new API |
| G11 | UPS and power state next to storage | A power cut is the commonest data-loss cause | S-M | `nut-client` 2.8.1-5+deb13u1 (in image) | "Power" card | Read NUT status through daemon; show battery and graceful-shutdown plan |
| G12 | Key rotation and shared recovery (Shamir "3 of 5 friends") | One printed key is a single point of failure | M-L | `ssss` 0.5-5 (main; GPL-2+; not in image), `qrencode` 4.1.1-2 (in image) | Kit page option "split the key" | `backup.key.rotate` (README lists it as follow-up); D-031 ceremony is separate |
| G13 | Rescue on GRUB-route boards | Only signed-UKI x86 has the rescue partition | L | `rauc`, `systemd-boot` family (UNVERIFIED which package in index) | none | Per-board assemble work (`os/recovery/rescue/README.md`) |
| G14 | Scrub / repair schedule visible and runnable | Owners cannot see the last scrub | S | `btrfsmaintenance` 0.5.2-1 (in image, GPL-2) | Last scrub card in `StorageCare.tsx` | Read scrub status in `internal/storage/btrfs.go` |

Engines to skip: `borgbackup` 1.4.0-5 and `borgmatic` 1.9.14-0.1 (we already chose restic, B-R1); `kopia` is Not in Debian 13; `deja-dup` and `backintime-qt` are desktop tools, not a box service. `zfs` is not wanted (btrfs is chosen).

## Licences (Debian copyright files, trixie versions; check the rest before shipping)

| Package | Licence | Flag |
|---|---|---|
| restic 0.18.0-1 | BSD-2-clause, plus GPL-3+ and OFL-1.1 (bundled parts) | none; we ship upstream 0.19.1 BSD-2 |
| rclone 1.60.1+dfsg-4 | Expat (MIT), BSD-3-clause, Apache-2.0 | none |
| snapper 0.10.6-1.2 | GPL-2 | tool only, we call it, we do not link |
| rauc 1.13-3+deb13u1 | LGPL-2.1+, GPL-3+ | none |
| apprise 1.9.3-1 | BSD-2-Clause | none |
| btrfsmaintenance 0.5.2-1 | GPL-2 | tool only |
| smartmontools 7.4-3 | GPL-2+ (some LGPL, BSD) | tool only |
| ssss 0.5-5 | GPL-2+ (one public-domain file) | tool only |

All section `main`. No AGPL, no non-free in this app's engines. Cloud-drive destinations through rclone talk to third parties; that is a **sovereignty** issue, not a licence one (see questions).

## The 5 most valuable fixes (PR-sized Codex tasks)

### 1. Schedule and retention card (G2)
- **Goal:** owner can set backup frequency (hourly, every 6 h, daily) and keep rules; see the disk effect.
- **Files:** `core/onemind_core/backups/settings.py`, `service.py:240-277`, `routers/backups.py`, `internal/backup/config.go:95-100,236`, new `dashboard/src/pages/backups/Schedule.tsx`, `Backups.tsx`, `dashboard/src/data/adapters.ts:436-441`, SDK spec via `make -C sdk gen`.
- **Done when:** a changed setting files an approval, applies after approve, next run time updates, hourly stays default; the "takes effect when..." note is gone.
- **Test:** pytest for validation (reject zero keep, over-large); Go test that `Retention.Args` follows new config; Vitest for the card; QEMU not needed.

### 2. Backup-failed notification (G4)
- **Goal:** failed, stale (over 26 h) or unverified-restore events reach the owner by push and, if set, mail.
- **Files:** `core/onemind_core/backups/service.py` (alert hook), the notification service in `core/` (find via the Critical alert path), `dashboard` settings toggle, `mobile` push registration.
- **Done when:** with a dead destination, the owner receives one message, and a pass clears it; no message spam (one per state change).
- **Test:** pytest with fake destination failing; contract test that alert opens and clears; manual lab check in the R530 VM.

### 3. Update from a drive, on the screen (G5 + G6)
- **Goal:** plug a USB stick with a signed channel, press "Update from drive", see notes and signature verdict, then request install.
- **Files:** `core/onemind_core/osupdate.py`, `routers/osupdates.py`, `cmd/onemind/cli/update.go:40-50` (reuse `--mirror`), `internal/update/catalog.go`, `dashboard/src/pages/Updates.tsx`, `os/update/CHANNEL.md` (add `notes`).
- **Done when:** with no network, a stick with a valid channel shows the offer; a tampered stick is refused with a plain reason; install still needs approval.
- **Test:** Go test (existing `mirror_test.go` style), pytest for the route, QEMU first-boot leg with a staged mirror.

### 4. Guided whole-box restore on a fresh box (G1)
- **Goal:** on first boot of new hardware, "Restore my old box": pick destination, type kit key, the box restores settings, then each app, in order, with one progress page.
- **Files:** `internal/backup/boxrecovery.go`, `core/onemind_core/backups/service.py` + `boxbundle/config_apply.py`, `dashboard/src/pages/backups/Copies.tsx`, onboarding screens, `Backups.tsx:128-131` text.
- **Done when:** a lab VM wiped and reinstalled returns to the same apps and data from a USB destination; refused on a box already set up; the page text at line 130 is rewritten honestly.
- **Test:** QEMU lab scenario (backup, wipe, install, restore, compare hashes); never claim done without that run. Depends on #1287/#1324 chain.

### 5. Storage breakdown plus last scrub (G7 + G14)
- **Goal:** "Where did my space go": apps, your files, backups, snapshots, free; last scrub result.
- **Files:** `internal/storage/btrfs.go`, `core/onemind_core/storage.py:391-420`, `dashboard/src/pages/Storage.tsx`, `StorageCare.tsx`.
- **Done when:** bars add up to the disk size within 2%, unknown shows "not measured", never an estimate (rule at `storage.py:170-174`).
- **Test:** Go unit tests with captured `btrfs filesystem usage` output; Vitest for empty and failed states.

Later (not in the five): NAS/SFTP/cloud destinations (G3, after the sovereignty answer), phone parity (G10), full export (G8), key split (G12).

## Open questions for the founder

1. **Cloud drives:** is a destination on someone else's cloud (Drive, Dropbox via rclone) allowed if it stays encrypted by our key, or does the sovereign rule forbid it? Allowed means G3 is easy; forbidden means NAS, SFTP and another OneMind box only.
2. **Default schedule:** keep hourly for everyone, or daily for small boxes to save disks and wear?
3. **Who gets failure alerts:** owner only, or every adult?
4. **Whole-box restore:** is "fresh box only" fine for v1, or must a running box be able to restore itself (needs a reboot into the rescue system)?
5. **Restic version:** stay on upstream 0.19.1 (current pin) or move to Debian's 0.18.0 to follow the Debian-first rule? Trade-off recorded at `os/versions.lock.yaml:146`.
6. **Phone restore:** keep it dashboard-only (current safety call) or allow with passkey?
7. **Offline updates:** may we ship the first signed channel on a stick with each box?

## What I could not check
- Whether a push or mail reaches a person when the Critical backup alert opens (UNVERIFIED end to end).
- Live behaviour; this was a code read, not a run on a box.
- Debian package for systemd-boot family named in G13 (UNVERIFIED).
