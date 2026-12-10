# OneMind OS update channel: the shared interface

**Status:** binding for the OS security pipeline (`os/update/`, `.github/workflows/security-nightly.yml`) and the on-box updater (`onemindd`, brief 30 B4.2). Both implement exactly this file. A change to it is a separate PR that both streams adopt.
**Serves:** poc-v0 §10.1; brief 30 B4.3 (release contract), BD-09 (update policy), B4.6 (keys), D-B1.5 (SBOM + CVE report).

**Terms used here.**
- **TUF** (The Update Framework) is a standard for signing update metadata so that a stolen online key, a replayed old file or a frozen mirror cannot trick a device into installing something bad.
- **Target** is any file the channel distributes, such as a RAUC bundle.
- **Role** is one signed metadata file with its own key: `root`, `targets`, `snapshot` or `timestamp`.

## 1. Channels and policy (BD-09)

| Channel | Content | Default `policy` on the box |
|---|---|---|
| `security` | Nightly rebuilds of the current release with Debian security fixes (same features) | `notify`: shows the update and waits for the owner (Z-02, founder 2026-11-28); `auto` is the owner's opt-in |
| `stable` | Feature releases | `notify`: shows the update and waits for the owner |

`policy` values:
- `auto` installs inside `window`.
- `notify` waits for the owner's approval.
- `off` does not check.

OS updates still pass through the gateway's approval rules (REC-DEC-13). `auto` only means that the owner has pre-approved this class of update.

## 2. Trust root on the box

- Each channel is its own TUF repository (TUF specification 1.0, compatible with python-tuf and go-tuf v2).
- The image ships the channel's root at `/usr/lib/onemind/tuf/<channel>/root.json`.
  - The image build gets it from `os/rootfs/layers/base/usr/lib/onemind/tuf/<channel>/root.json`.
  - The founder commits that file after the offline ceremony (`scripts/tuf-bootstrap-root.sh`).
  - Until then, images carry no root and the channel cannot be published.
- **Roles:**
  - `root`: offline keys, threshold set at the ceremony; the brief's default is 2-of-3 (K-ROOT).
  - `targets`, `snapshot`, `timestamp`: one online key each, threshold 1, used by CI (K-TUF-ONLINE).
- **Keys:** ed25519 (`"keytype": "ed25519"`, `"scheme": "ed25519"`).
- `consistent_snapshot` is **false**, so metadata files have fixed names (see §3).
- **Expiry:**

  | Role | Expires after | Re-signed |
  |---|---|---|
  | `timestamp` | 1 day | every 6 hours |
  | `snapshot` | 7 days | when 3 days or fewer remain |
  | `targets` | 30 days | when 10 days or fewer remain |
  | `root` | 1 year | at an offline ceremony (a new `<N+1>.root.json`, signed by the old and the new root keys) |

  The CI job `security-nightly.yml` → `timestamp` does the 6-hourly re-signing.

  Brief 30 B4.3 proposed 7, 30 and 180 days plus an offline-grace setting. This file follows the shorter values that the pipeline and updater streams were given. The founder owns the choice (§7).

## 3. Repository layout (flat)

The default GitHub channel and offline mirrors serve these files side by side under one base URL `<url>`.

```
<url>/1.root.json, 2.root.json, ...     every root version (the client walks the chain)
<url>/root.json                         the newest root (convenience; clients use the numbered files)
<url>/timestamp.json
<url>/snapshot.json                     not version-prefixed (consistent_snapshot = false)
<url>/targets.json
<url>/<basename of each target path>    e.g. onemind-x86_64-efi-0.1.20261112025704.raucb
```

- **Metadata:** standard TUF, with the metadata base URL = `<url>/`.
- **Target files:** the default download URL is `<url>/<basename(target path)>`. An image can set `targets_url` separately (see below).
  - Basenames are unique by construction, because they embed the board and the version.
  - The flat layout works on hosts that have no directories, such as GitHub Release assets.
  - With go-tuf v2, the updater downloads the file itself and checks it with `TargetFiles.VerifyLengthHashes`, instead of calling `DownloadTarget` with a base URL.
  - Length and sha256 come from `targets.json`. A file that fails the check is discarded, whatever served it.
- **HTTP:** clients must follow HTTP redirects, because GitHub serves release assets through a redirect.
- **Order:** the publisher uploads targets first, then `targets.json`, `snapshot.json`, and `timestamp.json` last. A client that reads mid-update sees either the old set or the new one.

### S3-compatible release storage

`bundle_store: null` in `os/update/channel.json` keeps all release files on GitHub. To enable storage, set the following public configuration fields.

| Field | Meaning |
|---|---|
| `public_base` | Stable HTTPS origin serving public object downloads |
| `endpoint`, `bucket`, `region` | Regional HTTPS S3 API endpoint, destination bucket and signing region |
| `bridge_version` | Empty string for dual publication, then the exact version of the signed bridge |
| `recover_to_github` | Optional boolean. Set true to build a recovery image that uses the GitHub channel for future downloads |

First publish a GitHub-sized bridge on security and promote it to stable. Its read-only update configuration sets `targets_url=<public_base>/objects/{sha256}/{name}`. During dual publication, each bundle and its reports are available from both hosts. Set the bridge version only after lab boxes complete that update. Later bundles carry a signed minimum source version so an older box selects the GitHub-hosted bridge first. Each channel retains the bridge and its reports through normal pruning.

The protected nightly upload job checks local bytes against the signed targets, then reads each public object and checks its exact length and SHA-256 before GitHub publishes the new timestamp. Stable verifies the same objects before promotion. Storage-only version tags on GitHub include a `.raucb.sha256` receipt. The RAUC signature, metadata URL, trusted root and owner approval policy stay in effect throughout the move.

If verification fails, leave the current timestamp in place. If an advertised object becomes unavailable, pause the rollout and restore the exact object at the same URL. Keep a flat offline mirror with fresh signed metadata for recovery during an origin outage.

To return to GitHub, keep the old origin reachable and set `recover_to_github` to true. Publish a GitHub-sized recovery and promote it to each channel. Its own bundle is served on both hosts. Its image uses the existing GitHub metadata URL for subsequent downloads. Once lab boxes reach it from both origins, set `bundle_store` to null. Each channel requires its matching signed recovery, pins that target and its reports, and signs the recovery version as the minimum for subsequent GitHub-only releases. Keep the old origin serving the recovery object for offline and rolled-back boxes until the owner accepts another recovery path.

## 4. Box configuration: `/etc/onemind/update.conf`

```
# comment lines start with #; one key=value per line; unknown keys are ignored
channel=security
url=https://github.com/onemindos/ONEMINDOS/releases/download/os-channel-security
window=02:00-05:00
policy=notify
```

| Key | Meaning | Default |
|---|---|---|
| `channel` | `security` or `stable`; picks `/usr/lib/onemind/tuf/<channel>/root.json` | `security` |
| `url` | Channel base URL (§3). A LAN or USB mirror is just another `url`, because trust comes from TUF, not the host | the GitHub Releases URL of the channel |
| `targets_url` | Target base URL or template. The storage configuration uses the signed SHA-256 and target basename | `url` |
| `window` | Local-time maintenance window `HH:MM-HH:MM`; may wrap past midnight (`23:00-04:00`) | `02:00-05:00` |
| `policy` | `auto`, `notify` or `off` (§1) | `notify` on both channels (Z-02, founder 2026-11-28); the owner opts in to `auto` (`owner.conf` under the state directory, set through `PUT /v1/os/settings`) |

- The image ships the default file at `os/rootfs/layers/base/etc/onemind/update.conf`.
- Owner changes are stored where the updater keeps writable state. Location and precedence belong to the updater stream.

## 5. Targets and their custom metadata

Each security build adds, per board, three targets under `<board>/<version>/`:

| Target path | What |
|---|---|
| `<board>/<version>/onemind-<board>-<version>.raucb` | The signed RAUC bundle (verity format) |
| `<board>/<version>/onemind-<board>-<version>.spdx.json` | SBOM of the rootfs (syft, SPDX JSON) |
| `<board>/<version>/onemind-<board>-<version>.cve-report.json` | Trivy JSON with the Debian-tracker VEX applied |

Custom metadata of a **bundle** target (all fields always present):

```json
{
  "board": "x86_64-efi",
  "version": "0.1.20261112025704",
  "compatible": "onemind-x86_64-efi",
  "min_from_version": "0.1.0",
  "security": true,
  "built_from_snapshot": "20261112T025704Z",
  "sbom": "x86_64-efi/0.1.20261112025704/onemind-x86_64-efi-0.1.20261112025704.spdx.json",
  "cve_report": "x86_64-efi/0.1.20261112025704/onemind-x86_64-efi-0.1.20261112025704.cve-report.json"
}
```

A bundle can also carry `rollout` (§5.1) and `bundle_store`. The latter records the public `base`, mode (`dual`, `external` or `recovery`), and the required bridge version for an external bundle. Boxes resolve the download through their configured `targets_url`.

**Fields:**
- `compatible` is the RAUC compatible string from `os/boards/<board>/board.yaml`. It equals `[system] compatible` in the box's `/etc/rauc/system.conf`, and RAUC itself refuses a mismatch.
- `sbom` and `cve_report` name the sibling targets, so they are verified the same way.
- The SBOM and CVE-report targets carry `{"board", "version", "kind": "sbom" | "cve_report"}`.

**Versions:**
- Format: `<base_version>.<YYYYMMDDHHMMSS>`, where the last part is the snapshot.debian.org timestamp and `base_version` comes from `os/update/channel.json`.
- They are monotonic with the snapshot. The same value is written to `ONEMIND_VERSION` in the bundle's `/usr/lib/os-release` and to the RAUC manifest.
- Compare them as dot-separated integers.

**Client selection:**
1. Keep only `.raucb` targets with `custom.board` equal to the box's board and `custom.compatible` equal to its RAUC compatible.
2. Keep only versions newer than the booted `ONEMIND_VERSION`.
3. Keep only those whose `min_from_version` is at or below the booted version.
4. Take the highest remaining version.
5. Never offer a release listed in the box's `bad-releases` (B4.2).

6. Apply the staged rollout of §5.1 to the chosen release, unless the owner asked to install now.

### 5.1 Staged rollout (founder, 2026-12-06)

A release can reach a small share of boxes first, be paused, and widen over time. The parameters sit in the bundle target's custom metadata, so they are inside the signed `targets.json`:

```json
"rollout": {"percent": 10, "start": "2026-12-07T14:00:00Z", "paused": false}
```

| Field | Meaning | Missing |
|---|---|---|
| `percent` | Whole number 0 to 100: the share of boxes that take the release on their own | 100 |
| `start` | RFC 3339 UTC time; before it, no box takes the release on its own | already started |
| `paused` | `true` stops the spread; boxes that already updated keep the release | `false` |

**On the box** (`internal/update/rollout.go`):
- The box computes its own bucket: the first 8 bytes of `sha256("onemind-rollout/v1" 0x00 <machine id> 0x00 <version>)`, read big-endian, modulo 100. The result is 0 to 99, the same every time for one box and one release, and spread evenly over boxes. Because the version is in the hash, a box is not always among the first.
- It takes the release on its own only when `bucket < percent`, the rollout is not paused, and `start` has passed. A box that cannot read its machine id counts as bucket 99, so it waits for 100%.
- **The owner always decides last.** `onemind update apply`, or an approved `os.update.install` for that exact version, installs a held release anyway.
- While the newest release is held, an older listed release that is open to the box is still taken. Pausing a bad release does not strand boxes on an even older one.
- A `rollout` value the box cannot read holds that one release; the owner can still install it. The rest of the channel keeps working.
- **Private and sovereign:** the decision is made on the box. Nothing is sent anywhere for it, no server takes part, and the bucket stays in the local status file only. Health reporting is not needed.
- The box reports, in its heartbeat `update.staged_rollout`, the version, percent, pause state, start, and whether it is waiting for a later wave. It never reports its bucket.

**On the publisher** (`os/update/tuf-repo.py`):
- `build --rollout-percent N [--rollout-paused] [--rollout-start T]` writes the field into each new bundle target. The default is 100%, not paused, start = signing time, so nothing changes until a percent is chosen.
- `rollout --version V [--board B] [--percent N] [--pause | --resume] [--start T]` changes a release already on the channel. It re-signs `targets.json`, `snapshot.json` and `timestamp.json` over the same files. Nothing is rebuilt and no RAUC key is used.
- Only the online targets key can change a rollout. TUF's version checks stop anyone from replaying an older, narrower `targets.json`, and the 1-day timestamp stops anyone from freezing one.
- A security-critical release is simply published at 100%.

An updater from before this field ignores it and takes the release at once. Only boxes whose updater knows the field follow staged rollouts.

**Retention and anti-rollback:**
- The channel keeps the newest 3 versions per board.
- The publisher refuses a version that is not newer than every version already listed for that board.

## 6. Publishing (CI side) and keys

| Secret (GitHub Actions) | Used by | Without it |
|---|---|---|
| `ONEMIND_RAUC_SIGNING_KEY`, `ONEMIND_RAUC_SIGNING_CERT` | `build` (bundle signature) | throwaway CA per run, dry run |
| `ONEMIND_RAUC_KEYRING_CERT` (optional, public) | `build`: the CA cert put into the image's `/etc/rauc/keyring.pem` | the signing cert itself is the keyring |
| `ONEMIND_TUF_TARGETS_KEY`, `ONEMIND_TUF_SNAPSHOT_KEY`, `ONEMIND_TUF_TIMESTAMP_KEY` | `tuf`, `timestamp` | throwaway TUF root and keys per run, dry run |
| `ONEMIND_TUF_ROOT_KEY` | **not read by CI, by design**: the root signs offline (§2); it is listed so nobody adds it | n/a |

**Publishing switch:** the repository variable `ONEMIND_SECURITY_PUBLISH`. CI publishes only when all of these hold:
- the variable is `true`;
- every required secret above exists;
- the channel root is committed;
- the run is not a `dry_run` dispatch.

Otherwise the run is a dry run: it builds, scans, tests, signs with throwaway keys, verifies, and keeps the results as workflow artifacts only.

## 7. Open choices (founder-owned; defaults in place)

- **Real keys and their custody.** These are K-ROOT, K-RAUC-CA/SIGN and K-TUF-ONLINE (B4.6, Z-04). The pipeline only names the secrets. It never creates a production key.
- **Hosting.** The default is GitHub Releases on this repository:
  - the rolling release `os-channel-<channel>` holds the TUF repository;
  - the release `os-<channel>-<version>` holds each build's bundles, SBOMs, CVE reports, VEX, gate results and metadata copy.

  To move the channel, serve the same flat files from the new host, then change `url` in two places: `os/update/channel.json` (CI) and `os/rootfs/layers/base/etc/onemind/update.conf` (the image default). Boxes already in the field keep their old `url` until an update or the owner changes it, so keep the old location serving, or redirecting, for at least one release cycle.
- **Expiry values** (§2) versus brief 30 B4.3's 7, 30 and 180 days plus offline grace.
