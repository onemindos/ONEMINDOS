<!-- SPDX-License-Identifier: Apache-2.0 -->
# Starter apps that install with no internet

**Serves:** the founder's call of 2026-12-06 ("ship more with the image so it is 100% offline"), alpha worklist item 9, [founder note 20, section 3](founder/20-many-images-one-fix-and-safe-updates.md) (built-in apps' images ride in the image, data stays on `/data`), and the box-first offline moat. QEMU check: F47 in `test/qemu/CRITERIA-FIRSTBOOT.md` section 44.

## The problem

A Market app is a set of Kubernetes manifests that name container images by digest (a sha256 fingerprint of the exact bytes). On install, k3s downloads those images from the internet. A box with no internet could therefore install nothing. A second wall stood behind it: an approval needs a passing security scan **at most 7 days old**, and the scan records committed with the catalogue are older than that, while the box cannot rescan without internet either.

## What ships now

| App | What it is for | Its database | Image size (amd64, compressed) |
|---|---|---|---|
| memos | notes | SQLite on its volume | 25.5 MB |
| vikunja | tasks and to-do lists | SQLite on its volume | 54.7 MB |
| adguard-home | ad and tracker blocking for the home network | config and stats files on its volumes | 29.8 MB |
| ntfy | push notifications from the box to your phone | SQLite cache and users on its volume | 36.8 MB |
| **Total** | | | **about 147 MB** |

The list lives in `os/rootfs/starter-apps.txt`. The rule for it: a catalogue app whose committed scan passes, that is small, that keeps its data in an embedded database on its own volume, and that a new owner wants on day one. The starter kit's vaultwarden, actual-budget and uptime-kuma are not on it: their committed scans fail with fixable CRITICAL findings, so they could not be approved anyway. Ollama (gigabytes) and BentoPDF (176 MB) are left out for size.

**The size cost, in plain numbers.** Every byte in the image is downloaded with every OS update and stored twice, once per A/B slot (so about 294 MB of the two 10 GiB system slots). After k3s imports the images at first boot, their unpacked layers also take space on `/data` (roughly two to three times the compressed size; not measured yet). The build prints the exact total per CPU.

## How it works

1. **At image build** (`os/rootfs/fetch-starter-images.py`, the `starter-images` stage of `os/rootfs/Containerfile`): for each app, read every `image: ...@sha256:...` its manifests pin, download that image's index, pick this board's CPU build, then its manifest, config and layers. Every byte is checked against its digest, so the digest the app pins vouches for all of it (the same guarantee as the sha256 pins in `os/versions.lock.yaml`). Each image becomes one OCI archive in `/usr/lib/onemind/starter-images/`, plus `index.json`: the CPU, each archive with its sha256 and size, each app's images and the scan record the image ships for it.
2. **At every k3s start** (`k3s.service`, `/usr/lib/onemind/k3s-starter-images`): each archive is linked into `/data/k3s/agent/images/`, the folder k3s imports images from. This is exactly how k3s's own air-gap archive gets in (`os/rootfs/fetch-k3s.sh`). k3s marks imported images as pinned, and the box's image cleanup (`internal/imagegc`) never removes a pinned image, so a stopped app restarts offline.
3. **Why the pod finds the image.** Each archive names its image by its digest reference (`ghcr.io/usememos/memos@sha256:...`), which is the name kubelet asks the container runtime for when a pod pins a digest. The image is found, so nothing is pulled.
4. **The approval card** says "Installs offline: every image this app runs ships with this OS (N MB), so nothing is downloaded." The facts are also in the plan as `plan.offline`. They are not part of the plan fingerprint the owner approves: they describe the box, not the change.

**Debian native first.** The images are loaded by k3s's own import folder; no new service. The build script uses only Debian's `python3`. `skopeo` (in Debian) was checked first: it copies one CPU's build only by dropping the image index, which changes the digest the app's manifest names, or copies every CPU's build, at two to four times the size, and it cannot write the image name the container runtime looks the image up by.

## The scan rule for preloaded apps (decided here, flagged for the founder)

The 7-day rule stays exactly as it was for every image that would be downloaded. For an app whose **every** image ships in the OS image, for the machine it will run on:

1. **A fresh scan is used as before.** When the box has a scanner and can reach what it needs, it rescans first (`appstore/boxscan.py`), and its result wins. A failed scan, a malware hit, a blocked tier and a known-exploited CVE (KEV) are never lifted by anything below.
2. **The release scan is valid for that release** when the scan the image shipped for exactly those digests was at most 7 days old on the release date. The release date is the commit time the image was built from (the same date the man pages carry), recorded in `index.json` and signed with the image. In plain words: the 7-day rule is checked at the moment the release is signed, instead of at the moment of install, because an offline box cannot learn about newer problems anyway.
3. **Otherwise the owner confirms the scan date.** The card shows "Security scan: shipped with this OS release, scanned 2026-11-21 (N days ago)". Approving answers "confirm the scan date" (`scan_unconfirmed`), and the owner, in person, types the app id (`accept_scan`; dashboard dialog, `onemind actions approve --accept-scan APP_ID`). A standing approval or an agent never confirms it. The audit log records `app.scan.release` or `app.scan_date_accepted`.

**Today** the committed scans are from 2026-11-21, so on an image built now every starter app falls under rule 3 until the catalogue's rescan lands. Then rule 2 applies with no extra question.

**Not built yet (follow-ups):** an on-box rescan that works fully offline (Trivy and ClamAV databases shipped as a content pack, scanning the preloaded copy instead of downloading it); the phone's approval screen does not show the scan-date question yet, so an owner on the phone is told to confirm on the dashboard or the CLI; Postgres-backed apps would ship their schema in the app package the same way (no starter app needs Postgres today: each creates its SQLite schema itself at first start, from migrations inside its image, on its volume on `/data`).

## Where to look

- `os/rootfs/starter-apps.txt`, `os/rootfs/fetch-starter-images.py`, the `starter-images` stage in `os/rootfs/Containerfile`
- `os/rootfs/layers/base/usr/lib/onemind/k3s-starter-images`, `k3s.service`
- `core/onemind_core/appstore/preloaded.py` (plan facts, release scan), `ActionService._release_scan` in `core/onemind_core/actions.py`
- Tests: `core/tests/test_offline_install.py`, `test/unit/test_starter_images.py`, F47
