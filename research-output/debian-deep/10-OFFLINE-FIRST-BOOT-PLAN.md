<!-- SPDX-License-Identifier: Apache-2.0 -->
# Offline first boot: findings and plan (2026-12-07)

For Zeus. Follows founder call #4 ("fix the offline first-boot gaps") and #6 (one recipe, signed offline packs).
Repo state: main `cc1478383`. Built: PR **#1842** (`alpha/offline-first-boot-1`).

## The answer first

- **All 5 gaps are real.** Two need correcting: an offline app install is **blocked, never silently unscanned**. And a scanner kit on its own unlocks nothing, because offline the box cannot fetch the app's own image either.
- **The foundation is signed offline packs, not a bigger image.** Every other fix (the AI brain, books, maps, app images, scanner data) is a pack. I built the pack check first (PR #1842). It works with real files today; before the key ceremony it truthfully says "cannot be checked yet".
- **Size caps:** keep the standard image at **4.5 GiB of files, about 2.5 GB per update** (today: 3.3 GiB and 2.0 GB). **Do not make a separate offline image.** Offline means the same image plus packs, copied from the installer stick or a second disk onto `/data`.
- **Local AI:** the quickest real win is a "small brain" pack: Qwen3-1.7B (1.1 GB) plus embeddings (0.15 GB) plus a runtime. Debian-native llama.cpp is one Debian release away (it is in forky now). NVIDIA waits for the boxes.

## 1. The gaps, checked in the code

| # | Claim | Verdict | Evidence (file:line) |
|---|---|---|---|
| 1 | Legacy has no local brain | **Confirmed, plus:** the model loader is not wired to anything | Legacy only talks to a local Ollama (`core/onemind_core/legacy/model.py:23,31-35`). Ollama is kept out of the image (`os/rootfs/starter-apps.txt:11`). `legacy/modelkit.py:1-9` checks files but runs only as a CLI: no gateway code calls it |
| 2 | Only 4 of 79 apps install offline | **Confirmed** | `starter-apps.txt:12-15` (memos, vikunja, adguard-home, ntfy, 147 MB); 79 `apps/*/onemind.app.yaml` |
| 3 | No offline scan | **Confirmed, two corrections.** (a) The install is refused, not let through unscanned: the scan stops at the first refused image pull, is marked "unavailable", and the approval refuses it. (b) The scan copies the app image from its registry, so offline there is nothing to scan unless the image comes in a pack | `appstore/imagescan.py:541-545`, `:637-647`; ClamAV always runs freshclam online `:91-92,649-654`; Trivy DB "after one online sync" `:16-18`. Only the 4 starters pass, using the scan shipped with the image (`appstore/preloaded.py:15-27`) |
| 3+ | New finding | **The pinned ClamAV image already holds dated signatures** | Measured: its last layer (112.8 MB) is `freshclam` run when the image was built. Our code ignores it and downloads instead (`imagescan.py:91`) |
| 4 | TAK image digest is a placeholder | **Confirmed** | All zeros in `apps/tak-server/README.md:38` and `apps/tak-server/manifests/deployment.yaml:102`; the build recipe exists but has never run (`README.md:67`) |
| 5 | Three apps download content on first start | **Confirmed** | Offline Maps fetches from npm and GitHub (`apps/offline-maps/manifests/map_viewer.py:54-65`). LibreTranslate downloads its models (`apps/libretranslate/README.md:47,61`, `manifests/deployment.yaml:9-10`). Kiwix downloads every book (`apps/kiwix/manifests/library-sync.sh:3,10`) |

## 2. Real sizes (measured 2026-12-07 unless marked)

| Item | Size | Source |
|---|---|---|
| OS file tree, x86_64-efi | **3,305 MiB** in a 4,736 MiB ext4 | CI run 47808269786 (main, green), assemble log |
| Update bundle (`.raucb`) | **1,996,155,159 B (1.86 GiB)** | same run, artifact listing |
| Disk image `.img.xz` | **1,817,265,304 B** | same run |
| Installer artifact (x86) | 6.18 GB (zip) | same run, artifacts API |
| System slot (A and B each) | 10 GiB on x86, 8 GiB on the Pi 5 | `os/boards/x86_64-efi/layout.yaml:10-11`, `os/boards/rpi5/layout.yaml:17-18` |
| ext4 size rule | files × 1.3 + 384 MiB | `os/assemble/assemble.py:327` |
| k3s air-gap images (amd64, inside the image) | **198.3 MB** (plus an 81.7 MB binary) | GitHub release, pin `os/versions.lock.yaml:49-53` |
| The 4 starter app images | 147 MB | `starter-apps.txt:12-15` |
| Scanner: trivy / regctl / cosign / clamav image | 63.4 / 5.4 / 67.1 / 189.3 MB | registry manifests at the pinned digests |
| Trivy DB / Trivy Java DB | 142.7 MB / **1,003.5 MB** | same |
| Ollama runtime image (0.40.19, amd64) | **3,435 MB** (it bundles the GPU libraries) | registry, pin `apps/ollama/manifests/*:36` |
| llama.cpp server image (CPU) | ~314 MB, **estimate** (`server` tag, not pinned) | registry |
| whisper.cpp image | 506 MB | registry, pin `os/versions.lock.yaml` `whisper:` |
| Models: Qwen3-1.7B / Qwen3-4B / nomic-embed | 1.11 / 2.50 / 0.15 GB | `apps/ollama/models/models.yaml:15,25,35` |
| Survival and medical books (Kiwix) | ~0.83 GB core: post-disaster 645, food 98, medical 70, water 21 MB | research 03 §4.5 (Kiwix mirror, not re-measured) |

## 3. The most effective fixes, ranked (power from first boot per GB and per week of work)

| Rank | Fix | Pack size | Work | Why this rank |
|---|---|---|---|---|
| 1 | **Signed offline packs**: check (built, #1842), then "adopt" as an owner-approved action that routes files to their place | 0 GB | done + ~1 wk | Every other fix needs it. Uses the patterns already in the repo (tips pack, map catalogue, modelkit) |
| 2 | **Small-brain model pack**: Qwen3-1.7B + nomic-embed + runtime, loaded through modelkit | 1.3 GB + runtime (Ollama 3.4 GB, or llama.cpp ~0.3 GB) | ~1 wk | Legacy goes from silent to answering offline: the biggest change a person feels |
| 3 | **Survival and medical book pack** + a Kiwix "use a book already on the disk" mode (Debian `kiwix-tools`) | ~0.8 GB | ~1 wk | Real knowledge with no internet, for under 1 GB |
| 4 | **Offline Maps without the first-start download** (use the map assets already in the image) | ~0 GB | 2-3 days | Fixes a broken first start for free |
| 5 | **Scanner kit pack** + scanning an image from a local archive + using the signatures already inside the ClamAV image when offline | ~0.47 GB (1.47 GB with the Java DB) | ~1 wk | Opens every Market app offline, but only together with app-image packs. That is why I did not build it first |
| 6 | **Build and pin the TAK server image** (the recipe exists) | size UNVERIFIED | 2-4 days on a Linux builder | Field use. Needs a publishing step, not code |

Not ranked: offline time and GPS belong to the other builder (chrony, gpsd).

## 4. Image size caps: standard against offline

| | Standard image | "Offline" |
|---|---|---|
| Recommendation | **Files ≤ 4.5 GiB, update ≤ 2.5 GB** | **Not a separate image.** The same image plus packs on `/data` |
| Today | 3.3 GiB, 2.0 GB | n/a |
| Standard offline set (packs) | n/a | ~3-7 GB: small brain 1.3 GB + runtime 0.3-3.4 GB + books 0.8 GB + scanner 0.5 GB + one region map |
| Full offline set (packs) | n/a | 150-250 GB on a data disk (research 03 §5, estimate) |

Why these numbers:
- **The A/B slot.** The ext4 rule (×1.3 + 384 MiB) fits at most ~7.5 GiB of files in a 10 GiB slot and ~5.9 GiB in the Pi 5's 8 GiB slot. A 4.5 GiB cap keeps 1.4 GiB of margin on the Pi and room for two years of growth. Every image byte is stored twice and downloaded again with every update.
- **Download time per update.** 2.5 GB takes ~13 min at 25 Mbit/s and ~33 min at 10 Mbit/s. A 7 GB "offline image" would take 37 min and 93 min, on every update, for content that rarely changes.
- **USB sticks.** The disk image is 1.8 GB compressed. The installer is 6.2 GB and needs an 8 GB stick. Packs on a 64 GB stick (the common size, under $10) give the standard offline set with room to spare. The installer can copy them to `/data` during install, which makes the box offline from first boot with no bigger image.
- **Space and RAM during an update.** RAUC downloads the bundle to `/data/rauc` (`internal/update/config.go:129`) and mounts it with dm-verity (`os/rauc/system.conf.in:10`). The bundle is not loaded into RAM, so RAM does not grow with image size. Free `/data` space does: the x86 layout gives `/data` ~9 GiB on a 32 GiB disk (`layout.yaml:5`), so a 2.5 GB bundle is fine and a 7 GB one is not.

## 5. The pack mechanism (one recipe, many packs)

1. **Format** (built): a folder holding `pack.json` (id, kind, version, build date, CPU, and every file with its size, sha256 and SPDX licence), `pack.json.sig` (an Ed25519 signature) and the files. Kinds: models, knowledge, maps, app-images, scanner. A later kind can be tools, the systemd-sysext "signed tool pack" from your call #2.
2. **Trust** (built): the public keys are in the read-only image (`/usr/lib/onemind/keys/packs/`), so only an OS update changes them. The image ships **no key yet**: a day-to-day pack key, certified by the ceremony root, is needed (Step 5).
3. **Check** (built): the signature before parsing, then the format, the CPU, every size, and on request every sha256 (cached). No symlinks are followed and no path can leave the pack folder. Licences outside the open list are refused. You can see it on the Storage page, with `onemind storage packs [FOLDER]`, and at `GET /v1/packs`.
4. **Adopt** (next PR): an owner-approved action. Models go to modelkit, books to the Kiwix library, maps to the map inbox, images to the folder k3s loads at start (F47 path), and scanner data to the scanner volume.
5. **Delivery:** the installer stick's `packs/` folder, a USB stick, or a second disk. CI builds packs with the same pinning as `os/rootfs/fetch-starter-images.py`, and the key holders sign them.
6. **Freshness:** every pack shows its build date and is never called "fresh". This matches the release scan rule in `preloaded.py`.

## 6. Local AI path

| Stage | What | Size | Status |
|---|---|---|---|
| Now | espeak-ng voice; Legacy with your own Anthropic key (online) or a local Ollama app | 0 / 3.4 GB runtime | shipped |
| Next (pack) | Qwen3-1.7B Q4_K_M (Apache-2.0, 14 tokens/s on 4 threads, `models.yaml:24`) + nomic-embed | 1.26 GB + runtime | needs adopt (rank 2) |
| Runtime choice | Ollama 0.40.19 (works with Legacy today, GPU-ready, 3.4 GB) **or** llama.cpp server (~0.3 GB, needs a small Legacy adapter) | | founder question 3 |
| Debian-native | `llama.cpp` 1:1.1.0 and `whisper.cpp` 1.9.6 are in forky/sid, **not trixie**; `ggml` 1.1.1 is in trixie-backports (sources.debian.org, read today). Route: rebuild Debian's source on trixie in CI and ship it as a signed tool pack (research 01, action 6) | small | spike next |
| NVIDIA/CUDA | Debian has driver 550 and CUDA 12.4 (non-free, old). The `x86_64-efi-nvidia` board exists. Vulkan (`mesa-vulkan-drivers`) is the vendor-neutral GPU route | | waits for the boxes |
| 4B model | Qwen3-4B, 2.5 GB, 6 tokens/s on CPU | 2.5 GB | full set only |

## 7. What I built (PART 2)

PR #1842, `alpha/offline-first-boot-1`, labelled `large` (908 lines written by hand, ~400 of them tests, plus the generated spec).
- `core/onemind_core/offline_packs.py`: the format and the check. `routers/offline_packs.py`: `GET /v1/packs` and `GET /v1/packs/{folder}`, owner only.
- Storage page panel "Offline packs" (loads when the owner opens it, then "Check every file"); CLI `onemind storage packs [FOLDER]`.
- MCP: the two owner-only reads are listed as owner-console routes (like storage housekeeping); an agent tool comes with the adopt step.
- Tests: 9 gateway tests (real Ed25519 keys and real files: unsigned, wrong key, edited manifest, flipped byte, missing file, symlink, path escape, closed licence, wrong CPU, no key, no folder, owner only), 4 dashboard tests, 2 CLI tests.
- Boot and first boot are not touched: no image, layout, unit or AppArmor change, so the proof is ci-core.
- I overruled the scanner-kit-first plan for the reason in gap 3: without the app images in a pack, the scanner has nothing to scan offline.

## 8. Open questions for you

1. **Caps:** standard image ≤ 4.5 GiB of files / ≤ 2.5 GB per update, and no separate offline image (packs instead). Agree?
2. **Brain on every box:** should every standard install copy the small-brain pack (1.3 GB + runtime) from the installer stick by default?
3. **Runtime:** keep Ollama (3.4 GB, works today, GPU-ready) or move to llama.cpp (0.3 GB, Debian-native later)?
4. **Pack key:** add a day-to-day pack-signing key, certified by the root, to the Step 5 ceremony? Until then no pack verifies.
5. **ClamAV signatures:** may we pass on the dated copy inside the ClamAV image (Cisco Talos terms not read yet), or rely on the scan done when each pack is built?
6. **Trivy Java DB (1.0 GB):** keep it out of the scanner kit and ship it as an add-on only for Java apps?
7. **TAK:** build and pin the image next, and preload it on field boxes?
