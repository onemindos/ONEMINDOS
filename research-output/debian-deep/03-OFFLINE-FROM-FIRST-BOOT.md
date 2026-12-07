<!-- SPDX-License-Identifier: Apache-2.0 -->
# 03 - Offline from the first boot: what to put in the image

Research for the founder, 2026-12-07. Read-only audit of the repo (research-debian-deep worktree). Outside facts carry a URL; anything I could not check is marked **UNVERIFIED**.
Rules applied: Debian-native first, real data only (no demo data), sovereign (works offline, open licence, no outside account).

## 0. The answer first

**Today the box is offline-complete for the operating system itself, the dashboard, the map overview and 4 small apps. It is not offline-complete for the three things a "doomsday" owner reaches for first: the AI assistant (Legacy), reference knowledge (Wikipedia, medicine), and installing any other app.**

Plain words used below:
- **Air-gap image archive**: a file of container images that k3s (our small Kubernetes) loads at start, so nothing is downloaded.
- **ZIM file**: one offline book (for example all of Wikipedia) that Kiwix shows in a browser.
- **PMTiles**: one file holding a map; the box draws it with no map server.
- **GGUF**: the file format of a local AI model.
- **Offline pack**: a folder of big files on the data disk or a USB stick, signed by us, checked by the box before use.
- **Image** (OS image): the read-only system we ship; every byte in it is stored twice (A and B slot) and downloaded again with each update.

### Top 5 findings
1. **Legacy has no brain offline.** It talks only to a local Ollama (`core/onemind_core/legacy/model.py:20-33`, loopback only), but Ollama is a Market app kept out of the image on purpose (`os/rootfs/starter-apps.txt:10`) and no model file ships. The loader for model files from local disk already exists (`core/onemind_core/legacy/modelkit.py:1-9`); only the delivery is missing. The box can speak (espeak-ng, `os/boards/x86_64-efi/packages-debian.txt:38`) but has nothing to say.
2. **Only 4 of 79 catalogue apps install offline** (memos, vikunja, adguard-home, ntfy, about 147 MB: `os/rootfs/starter-apps.txt:11-14`, `docs/learning/offline-starter-apps.md:14-18`). The catalogue is in the image (`os/rootfs/Containerfile:346`, `COPY apps/`), so the Market lists 79 apps but 75 pull their images from the internet. Three more holes sit inside apps people would install: Offline Maps downloads its viewer libraries on first start (`apps/offline-maps/manifests/map_viewer.py:9-10,54-65,381`), LibreTranslate downloads language models on first start (`apps/libretranslate/README.md:47,61`), Kiwix downloads every book (`apps/kiwix/manifests/library-sync.sh:7,12`).
3. **The box cannot scan a new app with no internet.** The scanner needs ClamAV signatures (`core/onemind_core/appstore/imagescan.py:81,91`, host `database.clamav.net`), a Trivy database after "one online sync" (`imagescan.py:16-18,62-63`) and four scanner images (`imagescan.py:61-69`) that no archive carries. The 4 starter apps avoid this with a scan record shipped in the image (`core/onemind_core/appstore/preloaded.py:15-27`); every other app is stuck.
4. **Time is the quiet killer.** The image's chrony drop-in only sets `allow`, `ratelimit`, `cmdport 0` (`os/rootfs/layers/debian-services/etc/chrony/conf.d/`). I found no GPS or RTC time source configured, although `gpsd` is in the image (`os/rootfs/packages/debian-common.txt`, "I2" block) and chrony's unit already allows the RTC device (`chrony.service:31`). A box that boots offline with a dead clock battery has a wrong date; certificate checks, update freshness and the 7-day scan rule all depend on the date. Stick updates have a 90-day grace (`internal/update/README.md:85`) but nothing sets the clock with no network.
5. **Already good:** world overview map zoom 0-6 (44.8 MB) and a 13.5 MB town index are in the image (`os/rootfs/fetch-basemap.sh:3-16`, `os/versions.lock.yaml` `builtin_map`); the dashboard uses no CDN (fonts self-hosted: `ui/src/styles/fonts.css:1-2`; map glyphs local: `deploy/engines.yaml` `basemaps-assets`); Python packages are baked in at build with hashes (`os/rootfs/Containerfile:239-241`); stick updates and USB map import exist as first slices (`internal/update/README.md:85`, `core/onemind_core/geo/map_import.py:1-8`).

## 1. How I audited

| Area | What I read |
|---|---|
| `os/` | `rootfs/packages/*.txt`, `firmware/`, `fetch-k3s.sh`, `fetch-basemap.sh`, `fetch-starter-images.py`, `starter-apps.txt`, `Containerfile`, `layers/base/etc/rancher/k3s/*`, `versions.lock.yaml`, `update/` (KEYS, CHANNEL) |
| `apps/` | 79 manifests; manifests grepped for `curl`, `wget`, `pip`, `apt`, `pull`, `download` |
| `core/` | every `httpx`/`urllib` use, `legacy/`, `content/`, `geo/`, `appstore/`, `builtin_apps/` |
| `dashboard/`, `ui/` | fonts, CDN, tile sources |
| `deploy/` | `engines.yaml`, `recorder/` |
| docs | `docs/leap/ROADMAP.md`, `PIPELINE.md`, research 09, 10, 13, `docs/learning/offline-starter-apps.md`, `oneradio-debian.md` |
| tests | `test/qemu/CRITERIA-FIRSTBOOT.md` (F17, F47, F49, F60, F66) |

Not found in the repo (so listed as gaps): any Kiwix, Ollama or model file in the image; a ClamAV package in the image; a chrony refclock line; an input-method package; a copy of `docs/` in the image (the `Containerfile` has no `COPY docs`).

## 2. What the QEMU battery already proves offline

The test VM has no route to the internet (`test/qemu/CRITERIA-FIRSTBOOT.md:579-581`).

| Test | What it proves with no internet | Reference |
|---|---|---|
| F1-F4 | first boot, dashboard served from the image, reboot, A/B update | `CRITERIA-FIRSTBOOT.md:20-24` |
| F17 / section 31 | chrony starts; "names no server" is accepted as a pass | `:156-170`, `:424-426` |
| F42 | an app installs from k3s's own busybox image | `:504-514` |
| **F47** | memos installs from `/usr/lib/onemind/starter-images/` with no `Pulling` event, then is removed | `:571-585` |
| F49 | espeak-ng speaks (WAV returned) | `:619` |
| F60-F61 | OneRadio tools run | `:636-645` |
| F66 | Flatpak present, installation on `/data`, no remote until approved | `:663` |

F47 states what it does not prove (`:585`): that the other three starter apps install, and anything on a board built without starter images. **No test proves "useful with the cable out for a week"**: no clock test, no model test, no knowledge test, no map-pack test, no scan test.

## 3. What works with the cable unplugged from first boot

Status: **YES** works offline, **PART** partly, **NET** needs the internet. Fix words: **BASE** (bundle in the image), **PACK** (optional offline pack), **CAN'T** (cannot be offline; reason given).

### 3a. OneMind's own features

| Feature | Status | Exact dependency | Fix |
|---|---|---|---|
| First boot, hub role, dashboard, gateway, NATS, CA, box name | YES | F1, F2, F40 | none |
| Box clock | **PART** | chrony with default sources only; no GPS/RTC source (`conf.d/`); `chrony-wait` gives up after 60 s and boots anyway (`chrony-wait.service.d`, header) | BASE: GPS refclock, orphan local clock, owner "set the time" step (4.9) |
| Time zone | YES | tzdata (`debian-common.txt` "Clock") | none |
| OS updates | **PART** | online channel; stick via `onemind update --mirror <dir>` works but no auto-detect, no dashboard entry, no QEMU test (`internal/update/README.md:85`) | finish the stick path (section 5, action 12) |
| Map overview and town search | YES | built in (`fetch-basemap.sh`) | none |
| Map of my region (streets) | **PART** | import from `.incoming` (`geo/map_import.py:1-8`) or extract from a local planet file (`geo/map_packs.py:90-92`); none ships | PACK: regional PMTiles (4.4) |
| Street address search | **NET, not built** | index is towns only (`fetch-basemap.sh:15-16`); roadmap lists "offline address lookup" as not built (`docs/leap/ROADMAP.md` "Not built yet") | PACK: street geocoder (4.4) |
| Routing | NET, not built | no router found in `os/`, `apps/` (UNVERIFIED beyond a grep) | PACK, later |
| Legacy (AI assistant) | **NET (no model)** | needs local Ollama and a GGUF (`legacy/model.py:20-33`); neither ships. Anthropic cloud mode is an optional own-key provider (`legacy/provider.py:28`) | PACK: model kit (4.3); cloud mode CAN'T |
| Legacy voice | YES on x86 | espeak-ng (`packages-debian.txt:38`); F49 | BASE; check arm boards (UNVERIFIED) |
| Voice commands, Recorder | **NET (no engine)** | whisper.cpp runs as a container (`os/versions.lock.yaml` `whisper:`, about lines 316-345), amd64 only, models from Hugging Face | PACK: image archive + `ggml-base.en.bin` |
| Semantic search re-rank | **NET (no model)** | Ollama embeddings (`core/onemind_core/search/embed.py:2`); plain search works | PACK: `embed-nomic` |
| Translate | **NET** | LibreTranslate downloads models at first start (`apps/libretranslate/README.md:47`); Argos engine only "planned" (`deploy/engines.yaml`) | PACK: preloaded model volume |
| Library, Kiwix, Library-chat | **NET** | `library-sync.sh:7,12` downloads; catalogue browse needs `opds.library.kiwix.org` (`core/onemind_core/content/kiwix.py:3,23`) | PACK: ZIM files + adopt-local mode (4.5) |
| Kolibri | **NET** | content from Studio or "a USB drive" (`apps/kolibri/README.md:65`) | PACK: channels on USB |
| Offline Maps app | **NET once** | viewer libraries fetched from npm and GitHub (`map_viewer.py:54-65`) | BASE: reuse the dashboard's local assets, or preload a volume |
| Weather | **NET** | owner-set forecast origin, HTTPS fetch (`builtin_apps/weather/__init__.py:35-37,137`); self-hosted Open-Meteo is only planned, AGPL (`deploy/engines.yaml`) | CAN'T (forecast data comes from outside); honest "needs internet", last cached forecast |
| Messages (Matrix) | **PART** | local Synapse container (`builtin_apps/messages/matrix.py:72-95`); image not preloaded | PACK: Synapse image archive |
| Calls | YES on LAN | Debian coturn in image (`debian-common.txt` "Calls (F4)"; F72, F73) | none |
| Calendar, Contacts | YES | Debian Radicale (`debian-common.txt`) | none |
| Files, Photos, Notes, Vault, Projects, Boards, Clock, Calculator, Health, Family | YES (per app UNVERIFIED) | no outbound HTTP in `builtin_apps/*` except weather, messages, media (local) | none |
| Feed, News | UNVERIFIED | descriptors only (`builtin_apps/feed/manifest.yaml`); fresh news needs the internet by nature | CAN'T for fresh items; show cache |
| Mail sending | NET | `msmtp` to an outside provider (`debian-common.txt`) | CAN'T off the LAN |
| Connectors (Todoist, Drive, GitHub) | NET | `core/onemind_core/connectors/*` | CAN'T (they are the outside service) |
| Reach from anywhere | LAN yes; remote needs a link | own Headscale, UPnP (`debian-common.txt`) | CAN'T with no uplink |
| Backups | YES to local disk or NAS; offsite NET | restic in image | none |
| Install a catalogue app | **PART** | 4 of 79 offline (F47) | PACK: app bundles (4.1) |
| Scan a new app | **NET** | `imagescan.py:61-69,81,91` | PACK: scanner kit (4.8) |
| Bring any image | NET | pulls the image (`appstore/bringany.py:1-20`) | CAN'T unless the owner brings the image on a stick |
| TAK server app | **NET and unbuilt** | image digest is all zeros: `ghcr.io/onemindos/tak-server:5.7-RELEASE-14-om1@sha256:0000...` (`apps/tak-server/README.md:38`); PostGIS also pulled (`:37`) | build and pin first, then PACK |
| TAK enrol (server running) | YES on LAN | `core/onemind_core/tak/enroll.py` | none |
| Radio (OneRadio core) | YES | hamlib, direwolf, rtl-sdr, ax25, soapysdr in image (`debian-common.txt` last block; F60) | none |
| Desktop apps (Flatpak) | NET | Flathub remote only after owner approval (F66) | PACK: local repo or bundles (4.12) |
| Fonts on the box screen | **PART** | base has `fonts-dejavu-core` only (`debian-common.txt:63`); kiosk is Chromium (`packages-debian.txt:9`) | BASE: `fonts-noto-core` (4.10) |
| Hardware drivers | YES for listed chips | `os/rootfs/firmware/debian-amd64.txt` | BASE: extend after lab check (4.11) |
| Man pages, help | **PART** | `man-db`, `man onemind` (F14); no `docs/` in image; dashboard `tips` screen exists (`dashboard/src/screens/tips`) | BASE: our help pages (4.7) |
| Dashboard fonts, scripts, tiles | YES | Inter self-hosted; no CDN script found in `dashboard/index.html`, `ui/src` | none |

### 3b. The Market in numbers

79 catalogue apps (`apps/*/onemind.app.yaml`), about 129 `image:` lines in manifests, 79 files pin by digest. Only memos, vikunja, adguard-home, ntfy ship. Typical multi-image apps: nextcloud (app + postgres + valkey), immich (server + postgres + valkey), tak-server (PostGIS + own image). Image sizes other than the 4 starters are **UNVERIFIED** (the repo records sizes only for them).

## 4. What to package, item by item

"Debian?" = checked on packages.debian.org/trixie. Tier: **B** base image, **P** offline pack, **X** stays out.

### 4.1 Container images for built-in apps

| Item | Disk | Licence | Debian 13? | Tier |
|---|---|---|---|---|
| k3s + its air-gap archive | archive size UNVERIFIED (pinned: `os/versions.lock.yaml:53`) | Apache-2.0 | no (pinned upstream) | B (done) |
| Starters: memos, vikunja, adguard-home, ntfy | about 147 MB compressed | per app | no | B (done) |
| Candidates for the base list | mosquitto (alpine), whisper.cpp, Synapse: sizes UNVERIFIED | EPL / MIT / AGPL | no | decide after action 1 |
| Every other catalogue app | tens of GB in total (UNVERIFIED) | various | no | P: "App bundle" packs per Market kit |

Rule I suggest for the base starter list (extends `starter-apps.txt:5-9`): passes its scan, under about 60 MB, and a stranger needs it on day one. Everything larger is a pack in the **same OCI-archive format** as `fetch-starter-images.py`, so `preloaded.py` and the "Installs offline" approval text need no new mechanism, only a second folder on `/data`.

Debian-native first for Kiwix: `kiwix-tools` is in trixie, 3.7.0 (37 kB download, 134 kB installed; packages.debian.org/trixie/kiwix-tools), while the Market ships container 3.8.2 (`apps/kiwix/README.md`). If a Kiwix server goes into the base, use Debian's package under a systemd sandbox (like `onemind-turn.service`); keep the container for the Market and say why in the PR.

### 4.2 Local registry and local apt mirror

| Item | Size | Licence | Debian 13? | Verdict |
|---|---|---|---|---|
| containerd import folder (in use) | 0 | n/a | built into k3s | **enough for one box** |
| k3s embedded mirror (Spegel), already on | 0 | Apache-2.0 | built into k3s | B (done: `30-onemind-registry-mirror.yaml`): boxes of one owner serve each other |
| `docker-registry` (Distribution) | 5.4 MB download, 22.2 MB installed | Apache-2.0 | **yes** 2.8.3 (packages.debian.org/trixie/docker-registry) | X base; P workshop tier |
| zot | UNVERIFIED | UNVERIFIED | not checked | X (Debian has Distribution; use it first) |
| `apt-cacher-ng` | 0.69 MB / 1.9 MB | UNVERIFIED | **yes** 3.7.5 | X: a cache only helps after one download |
| `reprepro` | 0.44 MB / 1.2 MB | UNVERIFIED | **yes** 5.4.6 | P: build a small signed apt repo of exactly what we need |
| `debmirror` | 0.04 MB | UNVERIFIED | **yes** 2.47 | X: full mirror too big (amd64 alone 931 GB, www.debian.org/mirror/size) |
| `apt-offline` | 0.05 MB | UNVERIFIED | **yes** 1.8.6 | P tool for a developer's second machine |

The box's root is read-only and updates by RAUC image, not `apt`; the build pins a Debian snapshot (`os/rootfs/sources/configure-apt.sh:4-9,27`). A package repo on the box would serve add-ons (developer tools), never OS updates. Suggestion: **no apt mirror in any base image**; a signed `reprepro` repository pack for the full tier only.

### 4.3 AI models

The loader refuses any file whose size or sha256 differs and accepts only open licences (`legacy/modelkit.py:25-27`).

| Role | Model | Size | Licence | Source | Tier |
|---|---|---|---|---|---|
| Legacy default | Qwen3-4B-Instruct-2507 Q4_K_M | 2.50 GB | Apache-2.0 | `apps/ollama/models/models.yaml:14-23` | P (full) |
| Legacy, slow CPUs | Qwen3-1.7B Q4_K_M | 1.11 GB | Apache-2.0 | `models.yaml:24-32` | P (standard) |
| Embeddings | nomic-embed-text-v1.5 Q8_0 | 146 MB | Apache-2.0 | `models.yaml:33-41` | P (standard) |
| STT, commands | whisper base.en | 148 MB | MIT | `versions.lock.yaml` `whisper.models` | P |
| STT, Recorder | whisper small q5_1 (multilingual) | 190 MB | MIT | same | P |
| STT, best | whisper large-v3-turbo q5_0 | 574 MB | MIT | same | P (full) |
| Voice activity | Silero VAD | 0.9 MB | MIT | same | P |
| TTS, robotic | espeak-ng | 27.8 MB measured with voice data; Debian 2.3 MB download, 3.8 MB installed | GPL-3.0+ (UNVERIFIED) | `packages-debian.txt:35-38`; packages.debian.org/trixie/espeak-ng 1.52.0 | **B (done)** |
| TTS, natural | Piper voices | UNVERIFIED | Piper repo MIT (huggingface.co/rhasspy/piper-voices); **each voice's own licence UNVERIFIED** | UNVERIFIED | P, only voices with a confirmed open licence |
| Other chat models | Phi-4-mini, Granite, SmolLM3, Mistral 7B | UNVERIFIED | MIT / Apache-2.0 claimed; I did not read the cards | UNVERIFIED | decide after a licence read |
| Out by the sovereignty rule | Llama, Gemma, other community licences | n/a | custom use limits (UNVERIFIED wording) | n/a | X |

Runtimes: Debian 13 has **no** `llama.cpp` package (packages.debian.org/trixie/llama.cpp: "Package not available in this suite"), and whisper.cpp is forky-only (`versions.lock.yaml` comment, about lines 318-322). The runtime therefore stays a pinned container (Ollama 0.40.19: `apps/ollama/README.md:35`; size UNVERIFIED). State "Debian has no native way" in the PR.
Speed measured by the repo: 6 tokens/s for the 4B and 14 tokens/s for the 1.7B on 4 droplet threads (`models.yaml:11,24`); my reading is that only the 1.7B is realistic on a Pi-class board (not measured).

### 4.4 Maps

| Item | Size | Licence | Debian? | Tier |
|---|---|---|---|---|
| World overview zoom 0-6 | 44.76 MB | ODbL + Natural Earth (public domain) | no | **B (done)** |
| Town index (GeoNames cities1000) | 13.5 MB | CC BY 4.0 | no | **B (done)** |
| Map glyphs, sprites | UNVERIFIED | OFL-1.1 / MIT | no | B (done) |
| Regional pack to zoom 14 | UNVERIFIED per region (the Protomaps source build is 137 GB: `fetch-basemap.sh:9`) | ODbL | no | **P** |
| Whole planet to zoom 14 | founder already holds a 75 GB whole-world vector-tile set (OpenMapTiles schema, Oct 2024; his own note) | ODbL | no | P (full tier); the box reads it via `map.planet_pack` (`geo/map_packs.py:96-97`) |
| `osmium-tool` | 0.74 MB / 2.4 MB | UNVERIFIED | **yes** 1.18.0 | X on box; builder kit |
| Street geocoder (Nominatim, Photon, Pelias) | UNVERIFIED, typically many GB per region | UNVERIFIED | not checked | P, later |
| Routing (Valhalla, OSRM, GraphHopper) | UNVERIFIED | UNVERIFIED | not checked | P, later |

ODbL needs the "OpenStreetMap" credit (already shown: `dashboard/src/pages/map/StreetMap.tsx:69`); every pack carries a NOTICE as `fetch-basemap.sh` writes.

### 4.5 Reference knowledge (Kiwix / ZIM)

Sizes read from `lb.download.kiwix.org/zim/wikipedia/` on 2026-12-07 and from comments in `core/onemind_core/content/packs.py:19-39`. Licences: Wikipedia and Stack Exchange text is CC BY-SA (the repo says check each book: `packs.py:10-11`); Kiwix software GPL-3.0 (`apps/kiwix/README.md`).

| Book | Size | Tier suggestion |
|---|---|---|
| Wikipedia EN all with pictures (2026-08) | 119 GB | full, big disk |
| Wikipedia EN all, no pictures (2026-06) | 49 GB | full default |
| Wikipedia EN all, intro only (2026-09) | 13 GB | standard alternative |
| Wikipedia EN top articles (2026-09) | 6.5 GB | standard |
| Wikipedia EN Simple English | 2.9 GB | standard |
| WikiMed (2026-10) | 1.7 GB | standard |
| MDWiki | 2.3 GB | standard |
| Medical Library (zimgit) | 70 MB | standard |
| Post Disaster Resource Library | 645 MB | everywhere there is a disk |
| Water Treatment Library | 21 MB | everywhere |
| Food for Preppers | 98 MB | everywhere |
| Outdoors / Gardening Q&A | 142 MB / 933 MB | standard |
| Other languages | UNVERIFIED | per-language pack (founder choice) |

The curated "medical" and "survival" packs total about 6 GB. The Kiwix app's library manager only downloads (`library-sync.sh`); it needs a second mode: adopt a ZIM already on the disk or stick and check its sha256 against the signed pack manifest (the script already has the sha256 check). Kiwix server: Debian yes (4.1). ZIM files are not in Debian.

### 4.6 Kolibri content
Channels import from USB (`apps/kolibri/README.md:65`). Sizes and licences differ per channel (`README.md:42`): UNVERIFIED. Tier P, one pack per channel the founder picks.

### 4.7 Offline docs, man pages, our own help

| Item | Size | Licence | Debian? | Tier |
|---|---|---|---|---|
| `man-db` and `man onemind` | in base | GPL | in base | B (done, F14) |
| `manpages` | UNVERIFIED | various | yes (UNVERIFIED version) | B if small, else P |
| `doc-debian` | 0.15 MB / 0.19 MB | UNVERIFIED | **yes** 11.3 (packages.debian.org/trixie/doc-debian) | B |
| Debian Reference | UNVERIFIED | GPL | not confirmed | P |
| Our own help (first hour, recovery, tips) | small text | Apache-2.0 | n/a | **B**, static pages served by the gateway; `docs/` is not copied into the image today |

### 4.8 The scanner kit and ClamAV database
- ClamAV is used only inside the app scanner, pinned image `docker.io/clamav/clamav@sha256:806639a6...` (`imagescan.py:69`). The base image has no ClamAV.
- Debian 13 has `clamav-freshclam` 1.4.6 (168 kB / 400 kB); its page says it "relies on an Internet connection", and no database package exists (packages.debian.org/trixie/clamav-freshclam; `clamav-data` is only a name freshclam provides, per packages.debian.org/trixie/clamav-daemon).
- Signature size: UNVERIFIED. Redistribution terms (published by Cisco Talos): UNVERIFIED, read before packing.
- Trivy DB is pinned by digest `ghcr.io/aquasecurity/trivy-db@sha256:000cc9c2...` (`imagescan.py:62`) and copied to a volume at one online sync (`imagescan.py:16-18`).
- Proposal, **scanner-kit pack**: the four scanner images as archives + Trivy DB + ClamAV `.cvd` files + a date. The approval card says "scanned with signatures from DATE"; the 7-day rule (`scan.py:6`) is met offline by the owner's typed confirmation, the way `preloaded.py:24-26` already does for shipped scans. No silent claim of "fresh".

### 4.9 Time without the internet

| Source | What it is | Debian 13 | In our image |
|---|---|---|---|
| RTC | the board's clock chip | kernel + chrony `rtcsync` | chrony may touch it (`chrony.service:31`); a battery is hardware (Pi 5 needs an optional one: UNVERIFIED) |
| GPS | USB receiver | `gpsd` 3.25 (packages.debian.org/trixie/gpsd; ships `ntpshmmon`) | gpsd is in; **no chrony refclock line**. chrony's doc: the SOCK driver is what gpsd feeds; SHM is "deprecated in favor of SOCK" (chrony-project.org/doc/4.6/chrony.conf.html) |
| LAN peer | another box with a better clock | chrony `allow` (on) | one box with GPS can serve the home |
| Orphan mode | boxes agree among themselves | `local stratum 10 orphan` (same doc) | not configured |
| Owner types the time | step in setup | n/a | **not built**: onboarding has a zone step only (`routers/onboarding.py:9,37`) |
| Time server | pool default | chrony | default (Debian's stock `chrony.conf` not fetched: UNVERIFIED) |

Proposal: (1) drop-in `conf.d/20-onemind-offline.conf` with a gpsd SOCK refclock, `local stratum 10 orphan`, `makestep 1 3`; (2) an onboarding "Check the time" card showing the box's own date, with confirm or set, and the plain reason; (3) a date floor at the image build date.

### 4.10 Fonts and input methods

| Item | Size | Licence | Debian? | Tier |
|---|---|---|---|---|
| `fonts-dejavu-core` | small | free | in base | B |
| Inter variable | one woff2 | OFL-1.1 | n/a | B (done) |
| `fonts-noto-core` | 11.9 MB / 42.6 MB | OFL (UNVERIFIED on page) | **yes** 20201225-2 (packages.debian.org/trixie/fonts-noto-core) | **B**: else non-Latin names show as empty boxes |
| CJK, emoji fonts | UNVERIFIED | OFL | yes (names UNVERIFIED) | P language pack |
| Input methods (`ibus`, `fcitx5`) | UNVERIFIED | GPL/LGPL | yes (UNVERIFIED) | P language pack; console keyboard layouts already in (F30-F32) |
| Hunspell dictionaries | UNVERIFIED | various | yes | P |
| `tesseract-ocr-eng` | 1.56 MB / 4.0 MB | Apache-2.0 | **yes** 4.1.0-2 | B if scanned-PDF search is wanted (tesseract is "planned" in `engines.yaml`) |

### 4.11 Firmware and drivers
In: Intel and AMD microcode, `firmware-iwlwifi`, `-atheros`, `-brcm80211`, `-realtek`, `-intel-graphics`, `-amd-graphics`, `-misc-nonfree` (`os/rootfs/firmware/debian-amd64.txt`), each with a licence row; a fully open build exists (`FIRMWARE=no`, `firmware/README.md`). Gaps to check against the lab machines and the Dell (their chip list is not in the repo): MediaTek Wi-Fi (`firmware-mediatek`), server NICs (`firmware-bnx2x`, `firmware-qlogic`), NVIDIA on the NVIDIA board; all UNVERIFIED, all Debian packages (tier B, size UNVERIFIED). A missing driver offline cannot be fetched later, so put a wider **driver pack** on the installer stick rather than into every slot.

### 4.12 Toolchains, caches, Flatpak, radio, TAK

| Item | Size | Licence | Debian? | Tier |
|---|---|---|---|---|
| Go, Node, Python toolchains | UNVERIFIED | BSD / MIT / PSF | `golang-go`, `nodejs`, `python3-pip` (names not checked) | P "workshop pack" via `reprepro`, signed |
| Go, npm, PyPI caches for our repo | UNVERIFIED (repo builds with hashes: `Containerfile:205-241`) | mixed | no | P developer tier |
| Flatpak runtimes and apps | UNVERIFIED | mixed | `flatpak` in base | P; exact offline-install command UNVERIFIED |
| OneRadio core | about 19 MB (`debian-common.txt` last block) | GPL/LGPL | yes | **B (done)** |
| `wsjtx` | 2.5 MB / 10.7 MB | UNVERIFIED | **yes** 2.7.0 | P "Radio kit" (`ROADMAP.md`: kits, not base) |
| Meshtastic (Python) | UNVERIFIED | UNVERIFIED | `python3-meshtastic` 2.6.0-1 per `docs/learning/oneradio-debian.md:24`; brings BlueZ | P |
| Reticulum | n/a | forbids harm uses (`research-output/09-iot-mesh-offgrid-tak.md:16`) | not in Debian (UNVERIFIED) | X |
| TAK server + PostGIS images | UNVERIFIED | TAK distribution terms UNVERIFIED | no | P after the image exists |

## 5. Size budget: three tiers

Known: each system slot is **10 GiB** (`offline-starter-apps.md:22`); image bytes are stored in both slots. The repo has no recorded total image size (UNVERIFIED), so the base total is "to be measured" (action 1); pack sizes below are sourced sums, marked ESTIMATE.

| | **Lean** | **Standard** | **Full offline** |
|---|---|---|---|
| Image (A+B) | today's image + noto fonts + offline time drop-in + help pages (about 45 MB more) | same | same |
| Packs on the data disk | none required: 4 starters, world overview, towns | models about 1.4 GB (1.7B + embed + whisper base) + Ollama image (UNVERIFIED); knowledge about 15 GB (medical, survival, Simple English, top Wikipedia); one regional map (UNVERIFIED); scanner kit (UNVERIFIED) | models about 4.6 GB (4B, 1.7B, embed, whisper small and turbo); Wikipedia no pictures 49 GB or with pictures 119 GB plus standard knowledge; planet maps 75 GB; Kolibri; app bundles; workshop pack |
| Pack total (ESTIMATE) | 0 | about 20 to 30 GB | about 150 to 250 GB (no pictures); about 320 GB (pictures) |
| Suits | small cloud VM, Pi 5 with 64 to 128 GB card, demo box | Dell AIO daily hub, mini PC with 256 GB to 1 TB | R530 lab server, NAS-class box with 1 TB or more |
| Useful with no internet | OS, files, notes, tasks, LAN, voice alerts, world overview | adds AI assistant, voice, reference library, regional map, medical and survival books | adds all of Wikipedia, whole-world map, bigger models, many app installs |

Why packs and not image: every image byte is downloaded with each update and held twice (`offline-starter-apps.md:22`). Packs sit on `/data` once, rarely change, and survive A/B updates (F4).

### Delivering and verifying packs offline (mechanism only)
1. **Format.** A folder `onemind-pack-<name>-<date>/` with `manifest.json` (each file: sha256, size, licence, source, build date, CPU), `manifest.json.sig` and the files. This copies existing ideas: `models.yaml` (sha256, size, licence per file), the starter `index.json` (`CRITERIA-FIRSTBOOT.md:575`) and the signed map catalogue `regions.json(.sig)` (`geo/map_packs.py:46-48,271-282`).
2. **Signing.** A pack-signing key certified by the release root from the key ceremony (`os/update/KEYS.md:8-22`: TUF root on three YubiKeys, RAUC CA kept offline). Its public certificate ships read-only in the image, as `map-regions.pub` does (`map_packs.py:49`), so a stick built months later still verifies.
3. **Stick or disk.** The box reads (never runs) the folder, checks every sha256 and the signature, and shows an approval card with name, size, licence, date. After the owner approves, files are copied to `/data/onemind/packs/` through the same action-and-approval path as `app.install`.
4. **Freshness offline.** Updates already have a grace (`internal/update/README.md:85`, 90 days default, one year maximum). Packs show their own date on the card; never treated as "fresh".
5. **Where files go.** Models through `modelkit.py`; ZIMs to the Kiwix library; PMTiles to the map packs inbox (`map_import.py`); image archives to `/data/k3s/agent/images/` (the folder F47 checks); scanner data to the scanner volume.
6. **Building** is a connected-machine CI job with the same pinning as `fetch-starter-images.py`; key holders sign.
7. **Do not build** a second update system: TUF + RAUC is for the OS; packs use the lighter signed manifest above.

## 6. New first-boot QEMU cases that would prove "fully offline"

Pre-register first, then build (`test/qemu/PREREGISTRATION.sha256`). IDs are placeholders.

| ID | In words | Passes if |
|---|---|---|
| FO-1 No-route proof | The VM has a network device but the host drops every packet and DNS answers nothing; the harness first shows an outside `curl` fails. | every later FO test runs under this and reaches F1 |
| FO-2 Clock from nothing | Virtual hardware clock set years in the past, no network. After first boot the date is not before the image build date; the setup card shows it and the owner's confirmation sets it; it survives reboot. A second leg feeds a recorded GPS stream to gpsd (`gpsfake` is CI-only per `debian-common.txt` "I2") and checks chrony selected the GPS source. | floor held; owner time persists; GPS selected |
| FO-3 Every starter app | Install all four starters in turn, remove them. | four Ready, zero `Pulling` events |
| FO-4 No stray outbound | Log every outbound attempt during the whole battery; each must be on an allowlist (NTP, update check, mesh, UPnP, STUN) and fail gracefully. | no unexpected destination, no restart loop, no error banner |
| FO-5 Model pack | A small signed test pack (tiny test GGUF, test key) as a second disk: approved; Legacy answers one prompt locally; one flipped byte is refused naming the file; a wrong-key signature is refused. | answer received; both bad packs refused, nothing installed |
| FO-6 Knowledge pack | One small ZIM approved; it appears in Library; a search returns a page; Kiwix made no outbound connection. | page text; no network use |
| FO-7 Map pack | Import a small region PMTiles: Map shows tiles from it; world overview still works after removal. | tiles from the local file |
| FO-8 Scanner kit | A non-preloaded app installs from a bundle pack with the scanner kit: scan runs offline, card shows the signature date, stale scan needs the owner's typed confirmation; a bad ClamAV file is refused. | scan completes offline; rule enforced |
| FO-9 Stick update, cable out | Two signed test bundles installed from a stick with `--mirror`; reboot; gate commits; a tampered bundle and an old replay are refused (the "QEMU test with a real RAUC bundle and no network" `internal/update/README.md:85` lists as left). | install, commit, both refusals |
| FO-10 Honest empty states | With no network, weather, news and connectors say plainly "needs the internet": no demo values, no endless spinner. | no fake data; message present |
| FO-11 Fonts | The kiosk renders Arabic, Cyrillic and CJK titles; screenshot check finds no empty boxes. | no missing glyphs |
| FO-12 Week unplugged (soak, not per PR) | Standard tier, seven simulated days, no route, clock jumps. | no crash loop; logs capped; clock never goes backwards |

## 7. Top 12 actions, in order

Each is one small PR (one issue, under about 600 lines).
1. **Measure.** The image build prints a size table (per layer, package and archive, compressed and installed) as a CI artifact; fills every UNVERIFIED size above.
2. **Pre-register the offline criteria** (FO-1 to FO-4) in `test/qemu/CRITERIA-OFFLINE.md` before any code.
3. **Clock drop-in** (gpsd SOCK refclock, orphan local clock, makestep) and a build-date floor; FO-2.
4. **Onboarding "Check the time" card** showing the box's own clock.
5. **Add `fonts-noto-core`** (42.6 MB installed) to screen boards; FO-11.
6. **Ship our own help pages in the image**, served by the gateway.
7. **Define the pack format and signing** (manifest, signature, approval card, `/data/onemind/packs/`) with a test key; reuse `modelkit.py`, `regions.json.sig` and `preloaded.py` paths.
8. **Model pack v1** (Qwen3-1.7B, embed-nomic, whisper base.en, Ollama and whisper images as archives) from the `models.yaml` pins; FO-5. This turns Legacy on offline.
9. **Knowledge pack v1** (post-disaster, water, food, medical library: about 0.9 GB) plus Kiwix "adopt local ZIM" mode; FO-6.
10. **Remove the first-start downloads:** Offline Maps reuses the image's map assets (`map_viewer.py:54-65`), LibreTranslate gets a preloaded model volume, Kiwix gets adopt mode.
11. **Scanner-kit pack** and a plain "cannot scan offline" card until it ships; FO-8.
12. **Finish the stick update path** (auto-detect, dashboard entry, FO-9) and reuse the flow for packs.

Later: regional map packs and a street geocoder; build and pin the TAK image; arm64 whisper; app-bundle packs per Market kit; Debian "workshop" pack with reprepro.

## 8. Open questions for the founder

1. **How big may the image get?** Each megabyte is downloaded with every update and held twice. Do you accept that models and Wikipedia are packs on the data disk, not in the image?
2. **Does "doomsday-ready" mean every box ships with a brain?** A model costs 1.1 to 2.5 GB. Ship the 1.1 GB Qwen3-1.7B on every standard box, or only on request? Are Apache-2.0 and MIT models the only acceptable ones (Llama and Gemma then out)?
3. **Which knowledge, in which languages?** English first? Wikipedia without pictures (49 GB) or with (119 GB)? Medical and survival books (about 0.9 GB core) on every box including lean?
4. **Which region's map ships with a box?** One country, or chosen at setup from a USB? Do we pay for street search and routing offline (many GB, extra software) or keep towns only for now?
5. **Time:** require a few-dollar GPS puck in lean and field tiers, or is "owner types the time" enough?
6. **Offline scanning:** with no fresh signatures, should the box (a) install only signed bundles and say "scanned on DATE" (my suggestion) or (b) refuse every new app until online?
7. **Signatures from outside:** ClamAV signatures come from a company and their redistribution terms are unread. Is a dated copy acceptable under "no outside account", or rely on the build-time scan inside each app bundle?
8. **Who signs packs:** the ceremony key itself, or a day-to-day pack key certified by it (my suggestion)?
9. **TAK server:** its Market image digest is all zeros. Is building and pinning it the next step, and may boxes sold for field use ship it preloaded?
10. **Lean hardware:** a Pi 5 cannot run the 4B model well. Is "lean = no AI by default" acceptable?

## 9. Sources
Repo facts carry file:line above. Outside, all read 2026-12-07:
- packages.debian.org/trixie/{kiwix-tools, apt-cacher-ng, docker-registry, reprepro, debmirror, apt-offline, osmium-tool, clamav-freshclam, clamav-daemon, espeak-ng, fonts-noto-core, tesseract-ocr-eng, wsjtx, doc-debian, gpsd, llama.cpp}
- www.debian.org/mirror/size (the page's own timestamps looked inconsistent; treat as indicative)
- lb.download.kiwix.org/zim/wikipedia/
- chrony-project.org/doc/4.6/chrony.conf.html
- huggingface.co/rhasspy/piper-voices (repo licence tag only)
- Not reachable or not read: docs.kiwix.org (DNS failure), the k3s air-gap docs page, model cards of candidate models, ClamAV signature terms, Piper per-voice licences, Debian's stock `chrony.conf`, the size of the k3s air-gap archive and of Market images.
