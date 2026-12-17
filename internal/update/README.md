<!-- SPDX-License-Identifier: Apache-2.0 -->
# internal/update: the box side of OS updates

**Serves:** contract [`sdk/contracts/poc-v0.md`](../../sdk/contracts/poc-v0.md) §10.1 ("On the box"), brief 30 **B4.2** (`onemindd` update service), **BD-09** (update policy), B5 (health-gate verdicts), D-B7.5 (pre-update snapshot). The channel format is the shared interface in [`os/update/CHANNEL.md`](../../os/update/CHANNEL.md), written by the release pipeline stream; this package is its client.

## What it does, in plain words
A OneMind box never upgrades packages in place: its root filesystem is read-only. Instead the release pipeline builds a whole new system image, signs it as a **RAUC bundle** and lists it in a **TUF repository** (one per channel: `security`, `stable`). This package is the program on the box that:

1. **Checks** the channel. TUF ("The Update Framework") is a signed index of files: four signed JSON files (`root`, `timestamp`, `snapshot`, `targets`) say which bundles exist and their sha256. The box trusts only the `root.json` shipped inside its image (`/usr/lib/onemind/tuf/<channel>/root.json`). TUF's checks stop an attacker or a broken mirror from serving a fake bundle, an old bundle again (**rollback**), or a stale index forever (**freeze**: the timestamp expires after 1 day). We use the maintained Go client `github.com/theupdateframework/go-tuf/v2` (v2.4.2) rather than our own verifier.
2. **Selects** the newest bundle for this box: same `board` and RAUC `compatible` string, newer than the running `ONEMIND_VERSION` (versions compare as dot-separated integers, CHANNEL.md §5, e.g. `0.1.20261112025704`; a developer image's `-dev` suffix ranks below the plain version), `min_from_version` ≤ the running version, not on the gate's `bad-releases` list (an `image-bad` verdict is final; `environment-bad` is re-offered at most 3 times, REC-DEC-45). On the security channel it must also be flagged `security: true`.
3. **Decides** with the owner's policy (BD-09, Z-02 answered 2026-11-28): by default every channel only notifies (ask first); with the owner's opt-in `auto` (`owner.conf`) the channel installs inside the maintenance window; `policy = off` opts out; a `postpone-until` file delays; nothing installs while a previous update awaits the health gate's verdict.
   **Staged rollout** (founder 2026-12-06, CHANNEL.md §5.1, `rollout.go`): a bundle target may carry a signed `rollout` `{percent, start, paused}`. The box hashes its machine id (`machine_id_file`, default `/etc/machine-id`) with the version into a bucket 0 to 99 and installs on its own only when bucket < percent, not paused and started. Otherwise the decision is `rollout-wait`, the version stays on offer (`available_version`), and the heartbeat's `update.staged_rollout` says the box is in a later wave. While the newest is held, an older release open to the box is still taken. An explicit `onemind update apply` or an approved install of that version overrides the rollout. Missing fields mean 100%; an unreadable value holds only that release. Nothing is sent anywhere, and the bucket stays in `status.json` (`rollout_bucket`).
4. **Downloads** the bundle to `/data/rauc`, streaming to disk and checking length and sha256 against the signed TUF metadata before RAUC ever sees it.
5. **Snapshots** `/data` with restic first (if configured; see "No snapshot" below), then always takes a **local btrfs snapshot** of the data subvolume, backup destination or not (see "Local snapshot and data rollback" below).
6. **Installs** with `rauc install` (RAUC re-checks the bundle's own signature and compatible string; its pre-install handler writes the gate's trial marker), then **reboots at a safe point**: inside the window and never while `/run/onemind/reboot-inhibit` exists (a robot mid-mission creates it). It never reboots while RAUC reports an install in progress (D-Bus `de.pengutronix.rauc.Installer` `Operation` is not `idle`): the pre-install handler writes the trial marker before the copy, so a marker alone does not mean the install finished. On its schedule the daemon reboots only for an install it made itself (`engine_installed` in `status.json`); a slot written by something else (CI, `rauc install` by hand, a USB or hub install) waits for whoever installed it or for `onemind update apply`.
7. **Reports the verdict after boot.** The health gate (`os/gate/onemind-health-gate`) commits the new slot or rolls back. This package never trusts `rauc install`'s exit status as "updated" (ZimaOS's field failure, [C-TD-casaos-zimaos-044]); it reads what booted plus the gate's files.

## Local snapshot and data rollback (founder learning note 20, section 4, gaps 1 and 2)
**Why.** An update swaps the read-only system, but the new version can change `/data` (a database step, a k3s datastore upgrade, an app's files). If the health gate then rolls the system back, the old version would start on data it may not read. Two rules close that:

1. **A local snapshot before every install, even with no backup destination.** Right before `rauc install` (after restic, which stays the off-box copy), the engine asks `onemind-data-snapshot.service` for a read-only btrfs snapshot of the data subvolume `@` (what `/data` mounts) and takes it again right before the reboot, so data the old version wrote in between is in it too. The snapshot is instant and costs no space until data changes (copy-on-write). It lands in `onemind-update-snapshots/` at the top level of the btrfs (next to `@` and `@storage`, never inside them), named `<UTC time>_pre-update_<from>_to_<to>`; the newest `local_snapshot_keep` (default 2) are kept. `status.json` records it as `local_snapshot` (`onemind update status` shows it). The engine itself has no `CAP_SYS_ADMIN`, so the snapshot runs in that small unit (request and result files in the state directory). A box that cannot have one installs anyway and says why in `local_snapshot_skipped` and a warning: `/data` is ext4 (boxes from before #152), the encrypted data disk is locked, or there is no data partition (compose, developer install). On a btrfs box a failed snapshot stops the install (`require_local_snapshot = false` lets it go on with a warning). The owner's files in `@storage` are not part of it: snapper already snapshots them, and no OS version changes their format.
2. **The data comes back with an automatic rollback.** `onemind-data-rollback.service` runs early on every boot, after the data disk is unlocked and before `/data` is mounted (`internal/datasnap`). On the new version's first boot it records "trial". On the boot of the old version, if the gate turned the new one away (a new verdict against it in `bad-releases`, or the trial marker of a trial that crashed before a verdict), it swaps `@` for a writable copy of the pre-update snapshot, carries over the gate's files, this package's state directory and RAUC's slot status (so the verdict and the history survive), and keeps what the new version wrote as a read-only `<time>_post-update_<from>_to_<to>` snapshot: nothing is deleted, the owner can copy anything back from it. Every step can be repeated, so a power cut in the middle is finished on the next boot. The next engine cycle reports `rolled back ... ; data from before the update put back from local snapshot ...`.
   - **The rule and why:** always restore on an automatic rollback. The trial is short (the gate's deadline is 300 s), so little real data is at stake, and keeping it read-only loses none of it; a partial restore would need to know what every component migrated. Never restore on its own when the owner goes back after a commit (P-16, verdict `owner-rollback`) or after the new version was committed: that can be weeks of data. The owner may ask for it (worklist 59: `onemind update rollback --restore-data`, the Updates screen's choice): the host then writes `data-restore-requested` (naming both versions and the snapshot) next to the verdict, the next boot puts the pre-update data back and keeps what the newer version wrote read-only, and the engine reports the restore in the history. Then the gateway's own copy of its database from before the upgrade (`core/onemind_core/store.py`, C-02) and the next rule cover it.
   - **Database steps are additive only.** A gateway schema step may add tables, columns and indexes; it never drops or renames in the release whose code stops using them (one release later at the earliest, with `# additive-exception: <reason>`). `scripts/check-additive-migrations.py` checks every `<SCHEMA>.step(...)` in `core/` (test: `test/unit/test_additive_migrations.py`).
   - **Proof:** Go unit tests with a fake btrfs (`internal/datasnap`, and `localsnap_test.go` here); on the real image, QEMU battery case **T4d** (`test/qemu/CRITERIA.md` section 6): data written on T4's broken version is gone after its rollback, the old data is back and the new data sits in the read-only post-update snapshot.

## States (the heartbeat's `update.state`)
```
idle ──check finds release, policy says install──► downloading ──► installing ──► pending_reboot
                                                       │               │               │ reboot
                                                       ▼               ▼               ▼
                                                     error           error           trial  (gate marker names the booted version)
                                                                                       │ gate decides
                                                                    committed ◄────────┴────────► rolled_back
```
How the state is read back after a reboot (the gate's files, the same ones the gate script uses):

| `<gate_dir>/pending` (trial marker) | booted `ONEMIND_VERSION` | state |
|---|---|---|
| present, version = booted | — | `trial` (the gate is still deciding) |
| present, version ≠ booted | — | `pending_reboot` (installed, not yet booted) |
| absent, we were in trial/pending_reboot | = target | `committed` |
| absent, we were in trial/pending_reboot | ≠ target | `rolled_back`, with the verdict from `bad-releases` |
| absent, we were downloading/installing | — | `error` ("interrupted") |

## Files
| Path | Owner | What |
|---|---|---|
| `/etc/onemind/update.conf` | image / owner | settings ([example](../../deploy/systemd/update.conf.example)) |
| `/usr/lib/onemind/tuf/<channel>/root.json` | image | the trust anchor; a rotated root is kept as `<state_dir>/tuf/<channel>/roots/N.root.json` and re-verified link by link from this file on every check |
| `/data/onemind/update/status.json` | this package | state + history; onemindd's heartbeat reads it |
| `/data/onemind/update/tuf/<channel>/` | go-tuf | last trusted metadata (gives rollback protection between checks) |
| `/data/onemind/update/postpone-until` | owner | one RFC 3339 time; no auto-install before it |
| `/data/onemind/update/owner.conf` | owner, via the host service | REL-02 (#154): `policy` and `window` (both required), over the image's `update.conf`; written only after the owner approved `os.update.settings` (`PUT /v1/os/settings`, `onemind update settings set`); read on every cycle and heartbeat; an invalid file is ignored, so the image default (notify: ask first) applies |
| `/data/onemind/update/lock` | this package | flock: the daemon and `onemind update apply` never run together |
| `/data/onemind/pending`, `/data/onemind/bad-releases` | RAUC handler, gate | read only here |
| `/data/rauc/` | this package | verified bundles (deleted after a successful install) |
| `/data/onemind/update/local-snapshot-request.json`, `local-snapshot-result.json` | this package, `onemind-data-snapshot.service` | the local snapshot request and its answer |
| `/data/onemind/update/data-rollback.json` | `onemind-data-rollback.service` | what a restore did; reported once in the rolled-back verdict, then removed |
| `<btrfs top level>/onemind-update-snapshots/` | `internal/datasnap` | the pre- and post-update snapshots of `@` and `state.json` (not visible under `/data`) |

## Config (`/etc/onemind/update.conf`)
`key = value` lines (`key=value` works too); unknown keys are ignored and logged as a warning (CHANNEL.md §4). Required: `channel` (`security`|`stable`), `url` (https, or http to loopback only). Optional: `targets_url` (default `<url>`: target files are fetched by file name from the flat layout of CHANNEL.md §3, following redirects as GitHub Release assets need; may be a template with `{path} {board} {version} {name} {sha256}` for other mirrors), `window` (`HH:MM-HH:MM` local time, may wrap midnight, or `any`; default `02:00-05:00`), `policy` (`auto`|`notify`|`off`; default notify on both channels; the owner opts in to auto), `require_snapshot` (default security=false, stable=true), `local_snapshot` (`auto`|`off`, default auto), `local_snapshot_keep` (1-10, default 2), `require_local_snapshot` (default true), `restic_binary` + `restic_repository` (+ `restic_password_file`), `machine_id_file` (the staged-rollout identity, default `/etc/machine-id`), `reboot_inhibit_file`, `check_interval` (default 1h, plus up to 10% jitter), and path overrides used by tests.

The updater reads the approved primary destination from the backup agent's configuration at install time. The optional `restic_*` settings select an explicit repository. A configured repository must return a complete `/data` snapshot before RAUC can install the bundle. With no destination, the security channel continues by default and reports the skipped snapshot in update status. The stable channel requires a destination by default. `require_snapshot` controls the case where there is no destination.

## Commands
- `onemindd update` — the service loop (unit [`deploy/systemd/onemind-update.service`](../../deploy/systemd/onemind-update.service)).
- `onemind update status [--json]` — what the box runs, what is available, state, last result, history.
- `onemind update check` — fetch and decide, print the decision; never installs.
- `onemind update apply --local [--no-reboot]` — break-glass: the owner installs now on this machine as root, with no approval (with a box selected, plain `apply` files an `os.update.install` approval through the gateway instead) (overrides window, notify, off and postpone; never overrides a pending gate verdict or a required snapshot).

## Try it (dry run, no VM needed)
```sh
go run ./internal/update/tuftest/devrepo -out /tmp/repo -bundle some.raucb -version 0.1.1   # throwaway keys, in memory only
(cd /tmp/repo && python3 -m http.server 8000 --bind 127.0.0.1) &
# update.conf: channel = security, url = http://127.0.0.1:8000, tuf_root_dir/state_dir/... pointing at temp dirs,
# rauc_binary = a script that writes "<slot> <version>" to <gate_dir>/pending, reboot_command = /bin/true
onemind update check --config update.conf
```
The unit tests do the same in-process (`engine_test.go`): verify OK, expired timestamp, replayed older metadata (rollback), wrong root, wrong board, tampered bundle, consistent-snapshot paths, window/policy/postpone, pending-trial refusal, commit and rollback verdicts, reboot inhibit, the lock, the "no snapshot" rules, and that a local restic repository under `/data` is excluded from its own snapshot.

## v0 shortcuts and open items
- **Gateway approval (REC-DEC-13) is only half wired.** The CLI files `os.update.install` through the gateway, and the A/B image ships the host service that runs the approved install (`onemind-host.socket`, `internal/host/update.go`). Only the dev box, the compose stack and the Mac VM have no `/run/onemind/host.sock`; there the CLI files nothing and `--local` is the working path. B4.2 says OS updates are approval-gated through the gateway; the box asks first by default (Z-02, founder 2026-11-28: policy notify on every channel; auto is the owner's opt-in) and treats `onemind update apply` at the console as the owner's approval. The `/v1/os/*` gateway API and the local Unix socket API come later.
- **Offline grace and mirror installs (B4.3, #155) first slice.** `onemind update check|apply --mirror <dir>` reads the channel from a directory (a USB stick or a mounted LAN share; same flat layout as CHANNEL.md section 3) instead of the network. Nothing about trust is relaxed: the same image-shipped root, the same TUF cache (so a stick cannot replay older metadata), the same length and sha256 checks against the signed targets, and RAUC still verifies the bundle's own signature. The one relaxation is freshness: the TUF reference time is moved back by `offline_grace` (default 90 days, max 1 year, `0` = strict), so a stick built weeks ago still verifies. Online checks never get the grace. Left: automatic detection and mounting of a stick, a gateway/dashboard entry point, a QEMU test with a real RAUC bundle and no network, and root rotation from the stick.
- **Metadata expiries:** this follows the shared interface (timestamp 1 d, snapshot 7 d, targets 30 d, root 1 y). Brief 30 B4.3 says 7 d / 30 d / 180 d; the pipeline sets them, the box only enforces what is signed. Flagged for the DEC owner.
- **Environment-bad re-offer** uses the gate's `bad-releases` count; the re-offer of an abandoned trial on Pi 5 / `efi` route and the alert are not done.
- **Data-migration hold** until commit and the E10 firmware-version record (B4.2) are not done.
- **SB-2 boot-entry re-check** is not part of this package.
- **Not yet run against a real RAUC install in QEMU**: the dry run used a fake `rauc` that writes the trial marker the way `os/rauc/handlers/rauc-pre-install` does. The image does not ship `onemindd`, this unit, `update.conf` or a channel root yet (that wiring is in `os/`, owned by the image/pipeline stream).
