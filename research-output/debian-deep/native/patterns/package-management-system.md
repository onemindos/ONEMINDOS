# The package system OneMind needs: design, plus system software in plain words

**Date:** 2026-12-07 | **Serves:** founder ask "a system to manage all of these packages as we use them"; D-007 (Debian 13 base), D-041 (Spaces and kits), the four user layers approved in the founder calls of 2026-12-07.
**Not legal advice.** Licences below are read from Debian's own copyright files; a lawyer must confirm before a release.
**Evidence:** package names, versions, sections and sizes come from the shared Debian index (trixie unless stated). Licences come from `debian/copyright` on sources.debian.org. Anything not checked is marked UNVERIFIED.

## The short answer

1. **Yes: building an OS image like ours is what being "an OS maker" means.** We do not write the kernel or APT. We choose, pin, test, sign and ship a set of Debian parts as one product. That makes OneMind a **derivative** of Debian.
2. **APT is how Debian parts get installed. On a box it only runs at build time.** The box root is read-only, so people add software through four other layers (kits, Flatpak, config overlays, signed tool packs).
3. **Most of this system already exists in pieces.** What is missing is ONE list that ties it together: package, who needs it, licence, size, security status.
4. **The new thing to build is a "kit manifest" (a small file in git) plus an inventory and a Software screen.** Nine of ten build steps below are small, Codex-sized PRs.
5. **Every install stays an approved action,** checked offline before it is switched on.

---

## Part 1. System software in plain words

**System software** is everything that sits between the hardware and the apps you click. You never see it when it works. An **operating system (OS)** is a stack of it.

```
 +--------------------------------------------------------------+
 |  Apps            browser, maps, files, OneMind dashboard      |  what people use
 +--------------------------------------------------------------+
 |  Desktop         windows, panel, notifications (labwc, waybar)|  what people see
 +--------------------------------------------------------------+
 |  Services        networking, DNS, clock, backups, k3s, gateway|  run in the background
 +--------------------------------------------------------------+
 |  Libraries       shared code that every program reuses        |
 +--------------------------------------------------------------+
 |  Package manager APT + dpkg: installs, upgrades, removes parts|  the "app store" of Debian
 +--------------------------------------------------------------+
 |  Init (systemd)  the first program; starts and watches the rest|
 +--------------------------------------------------------------+
 |  Boot            firmware -> boot loader -> kernel hand-off   |
 +--------------------------------------------------------------+
 |  Kernel (Linux)  talks to the hardware, shares CPU and memory |
 +--------------------------------------------------------------+
 |  Hardware        CPU, disk, network, GPU, radios              |
 +--------------------------------------------------------------+
```

| Term | One-line meaning |
|---|---|
| Kernel | The core program that controls the hardware; Linux here. |
| Boot | The chain that wakes the machine and starts the kernel. |
| Init / systemd | The first program the kernel starts; it launches and supervises every service. Debian 13 ships `systemd` 257.13. |
| Library | Code shared by many programs (for example, the one that draws fonts). |
| Package | A zip-like bundle of files plus a label: name, version, what it needs, licence. Debian's format is `.deb`. |
| `dpkg` | The low-level tool that unpacks one `.deb`. |
| APT | The smart front end: it reads lists of available packages, works out what else each needs, downloads, checks signatures, calls `dpkg`. |
| Repository | A signed web folder of `.deb` files plus an index. Debian runs the main one. |
| Distribution (distro) | A kernel plus a chosen set of packages, a package manager, an installer, and a promise to keep them updated. Debian is one; Ubuntu is another. |
| Derivative | A distro built from another's packages. Ubuntu is a Debian derivative; so is OneMind. |
| Image | One finished disk copy of the whole system, ready to write to a machine. |
| A/B update | Two system slots; the new one is written to the idle slot and booted; if it fails the box returns to the old one (RAUC does this for us). |
| SBOM | "Software bill of materials": the full ingredient list of an image. |

**What exactly OneMind does as an OS maker (today, from our repo):**

| Job | How we do it | Where |
|---|---|---|
| Choose the parts | Package lists per board, with firmware lists separate | `os/rootfs/packages/*.txt`, `os/rootfs/firmware/` |
| Freeze Debian in time | APT points at a dated copy of Debian, so a rebuild gives the same bytes | `os/rootfs/sources/configure-apt.sh`, snapshot in `os/versions.lock.yaml` (`20261111T000000Z`) |
| Add our own code | Layers copied over Debian's files | `os/rootfs/layers/` |
| Check licences | Reads each watched package's copyright file; fails on non-open | `os/update/licence-gate.py`, `os/update/licence-watch.txt` |
| List ingredients | SBOM (syft, SPDX JSON) per build | `os/update/CHANNEL.md` line 99 |
| Check security | Compares installed versions with Debian's security tracker every night; picks a newer snapshot when a fix exists | `os/update/check-security.py`, `pick-snapshot.py`, `debian-vex.py` |
| Scan | Virus scan and CVE scan gate | `os/update/scan-gate.py`, `scan-rootfs.sh` |
| Sign and ship | Signed RAUC bundle, TUF metadata for the update channel | `os/update/build-release.sh`, `tuf-repo.py`, `KEYS.md` |
| Add things after install | Flatpak apps, Market kits (app bundles), signed host extensions | `internal/flatpak/`, `core/onemind_core/appstore/kits.py`, `internal/hostext/` |

**Are we "becoming the creator of an operating system"?** Partly, and that is the right size. We are not writing a kernel (years of work, no benefit). We build a **product distribution**: Debian's parts, our selection, our update and safety design, our apps. Ubuntu, Raspberry Pi OS and Tails do the same on top of Debian. See the Ubuntu-pattern report in this folder when it lands (UNVERIFIED here, written by another agent).

**What APT is for in our world:** at build time APT fills the image from the frozen Debian copy. On a running box nobody runs `apt install`; the root is read-only. So the question "how do we add the 500th tool?" is answered by the layers in Part 2, not by APT on the box.

---

## Part 2. The package system design

### 2.1 Four things, kept apart

| Thing | What it is | Changes when |
|---|---|---|
| **Base image list** | Packages inside the signed OS image | An OS release |
| **Kit** | A named bundle with a purpose ("Terminal comfort", "Local AI", "Mapping tools"). A kit is a manifest, not a binary. | The kit author edits the manifest |
| **Pack** | The built, signed thing a kit becomes: a sysext image, a Flatpak, or an offline bundle | A kit version is built against an OS version |
| **Inventory** | One table of everything above, built by machine | Every build and every install |

### 2.2 The kit manifest (kept in git)

One YAML file per kit in a `kits/` folder of the repo (later a community registry in git, as approved). Short, strict, size-limited, validated by one validator used by CI, the box and the SDK.

```yaml
schema: onemind.kit/v1
id: terminal-comfort
version: 1.2.0
name: Terminal comfort
description: Faster shell tools (search, jump, monitor).   # plain words, one or two lines
delivery: sysext            # data | flatpak | sysext | confext | image   (one value)
os_match: { id: onemind, version_id: ">=2026.12", level: 1 }   # which OS releases it may merge into
packages:                   # Debian packages, minimum versions, from main only unless flagged
  - { name: fzf,     min: "0.60", section: main }
  - { name: ripgrep, min: "14.0", section: main }
licences: [MIT, Unlicense, GPL-3]       # filled by tooling, checked by the gate
size_mb: { download: 14, installed: 41 }   # filled by tooling
hardware: { arch: [amd64, arm64], ram_mb: 512, needs: [] }   # e.g. gpu: nvidia
tier: tool-pack             # data | config | tool-pack | unsigned  (trust tier, drives the approval card)
tests:
  - run: "command -v rg"
  - run: "fzf --version"
removes: clean              # nothing left in /usr or /etc after removal
```

Rules:
- **Versions are minimums, not pins.** The pins live in the frozen Debian snapshot; the build resolves the exact versions and writes them into the built pack's own metadata.
- **Names are checked against the Debian index in CI.** A package name that Debian lacks fails the kit (this prevents name traps).
- **Fields filled by tooling, not by hand:** `licences`, `size_mb`, resolved versions, hashes.
- **Debian-native first:** a manifest that wants something Debian already has must use Debian's package; a "build our own" entry needs a `why:` line.
- **Fits what exists:** the Space kit format (`dashboard/src/shell/spaces/kitFile.ts`) and the Market kit (`apps/_bundles/<id>/bundle.json`, read by `core/onemind_core/appstore/kits.py`) stay as they are. The new manifest wraps them as `delivery: data` and `delivery: image`/app bundle so the screen shows all kits in one list.

### 2.3 How a kit becomes a signed pack

| Delivery | How it is built | Where it lives on the box |
|---|---|---|
| `data` | Validated file only (layouts, themes) | `/data` |
| `flatpak` | Existing Flatpak flow, one installation on `/data` | `internal/flatpak/` |
| `confext` | Allow-listed config files in a signed image | `/var/lib/confexts` |
| `sysext` | A tool pack: files for `/usr`, signed | `/var/lib/extensions` |
| `image` (offline pack) | A tarball bundle of kits for USB install in air-gapped sites | USB, then staged |

**Sysext build (CI only, never on the box):**
1. Resolve the kit's packages from the SAME frozen Debian snapshot as the OS release it targets (so library versions match the base).
2. Build the image with `mkosi` 25.3-7 (main, LGPL-2.1+, 1.47 MB) plus `systemd-repart` 257.13 (main), which makes the disk image and its dm-verity hash tree (a hash tree that detects any changed byte).
3. Write the `extension-release` file: `ID=onemind`, `VERSION_ID` or `SYSEXT_LEVEL` copied from the OS release it was built for.
4. Sign the verity root hash with the pack-signing key. Today `internal/hostext/` already verifies this exact format against "the OneMind key set" and applies the image policy `root=signed+absent:usr=signed+absent`.
5. Record inputs (package, resolved version, licence, hash) in a per-pack SBOM, and add the pack to the pack index.

**Keys (open question for Zeus, not decided):** use the existing release keys (rooted in the YubiKey ceremony) for pack signing, or a separate "pack signing" key that the release key certifies. Recommendation: a separate pack key certified by the release root, so a leaked pack key can be revoked without touching OS updates. The ceremony runbook (`os/update/CEREMONY-RUNBOOK.md`) would need one more step. UNVERIFIED how the current key set (`os/update/KEYS.md`) is arranged for this; read it before building step 5.

**What happens on an OS update:**

| Case | Result |
|---|---|
| Pack's `os_match` still fits the new OS | Merged as before |
| It no longer fits | Not merged; dashboard says "needs an update by its author"; the base boots normally (this is how systemd-sysext behaves) |
| A newer pack version is already in the index | Offered as an update, applied only after approval |
| The OS update is rolled back by the health gate | The old slot's packs match again; nothing to do |

We make the pack index part of the same signed TUF channel as the OS (`os/update/tuf-repo.py`), so one verification chain covers both and everything works offline from a USB copy.

### 2.4 Our own apt repository (only for what Debian lacks)

We expect a small number of rebuilt or backported packages: for example the AI engines the founder flagged (`llama.cpp`, `whisper.cpp` are in Debian testing, not trixie; `llm-anthropic` is in unstable only; see the founder-calls note of 2026-12-07).

| Question | Recommendation |
|---|---|
| Tool | `reprepro` 5.4.6 (main, GPL-2+/public-domain/Expat mix, 1.20 MB): small, text-config, no server. `aptly` 1.6.1 (main, GPL-2+/Expat, 31 MB) is heavier but has snapshots and a REST API; pick it only if we need many named snapshots. |
| Build | `sbuild` 0.89.3 (clean chroot builds) with `dpkg-dev` 1.22.22; check with `lintian` 2.122 |
| Signing | A repo key (separate from release keys), public key shipped inside the image under `/etc/apt/keyrings`, referenced with `Signed-By` |
| Priority | APT pinning: `Package: * / Pin: origin onemind / Pin-Priority: 100`, so Debian's package wins unless a named package is pinned up (`Pin-Priority: 990` only for the exact names we rebuild). Rebuilt versions carry a suffix like `+onemind1` for clear provenance. |
| Why-line | Every package in our repo has a file `why.md`: what Debian lacks, the upstream source, the licence, the date we can delete it (when Debian ships it) |
| Hosting | A static folder on our release host and inside offline packs. No server to run. Works with a plain file path for air-gapped sites |
| Mirror for offline work | `debmirror` 2.47 or `apt-cacher-ng` 3.7.5 (both main) if a site wants a local Debian mirror; `apt-offline` 1.8.6 (main) for carrying updates by USB. Optional, later. |

**Licence flag:** `mkosi`, `reprepro`, `aptly` run only in our CI, never ship to people, so their licences do not touch the product. Check each one when it first goes into CI.

### 2.5 ONE inventory

A single table, generated by machine, one row per package per place it appears. This is the heart of the system.

| Column | Source |
|---|---|
| package, version, arch, section | image `packages.txt`, kit manifests, pack SBOMs |
| source package | `dpkg` status (already read by `check-security.py`) |
| needed by | base list line, or the kit id(s), or a dependency of those |
| licence (SPDX) | `debian/copyright` via `licence-gate.py`, kit manifest `licences` |
| licence verdict | open / review / denied (existing gate output) |
| size installed | `Installed-Size`, and the packs' sizes |
| security status | `check-security.py` per package plus `debian-vex.py` (OpenVEX) |
| support status | `debian-security-support` list (see 2.6) |
| delivery | base / data / flatpak / sysext / confext / image |
| state on this box | installed? enabled? since when? |
| origin | debian-main / debian-contrib / debian-non-free-firmware / onemind-repo / flathub-or-other (UNVERIFIED for Flatpak sources) |

How it is fed:
- **Build time:** the SBOM (syft SPDX JSON) is already produced per image. Note: `syft` is NOT in Debian 13 (only in forky 1.57.2) and `trivy` is in no Debian suite searched, so they stay CI tools fetched by pinned checksum (as `os/update/fetch-tools.sh` does for other tools; UNVERIFIED which of the two it fetches today).
- **Kit build time:** each pack carries a small SBOM. An inventory builder merges base SBOM + pack SBOMs into `inventory.json` (schema `onemind.inventory/v1`), signed with the update channel.
- **Box time:** the node daemon adds "state on this box" and keeps it on `/data`.
- **Format:** SPDX JSON stays the exchange format. Optionally CycloneDX later; `python3-cyclonedx-lib` 9.1.0 is in main if we need it.

### 2.6 Security tracking

| Tool | What it gives | Our use |
|---|---|---|
| Debian security tracker JSON | Which CVE is fixed in which version | Already used nightly (`check-security.py`) for the base. Extend to packs by feeding their package lists in. |
| `debsecan` 0.4.20.1 (main, GPL-2+, 0.11 MB) | The same question as a Debian-official tool | Use as a cross-check in CI, and as an offline-capable check on the box against a carried copy of its data. We keep our own script as the main path because it handles source-version rules and our VEX output. |
| `debian-security-support` 13+2026.01.04 (main, GPL-3.0+/GPL-2.0, 0.16 MB) | A list of packages Debian will NOT fully support (limited or ended support) | Add to the image. The inventory shows "limited support" in amber; kits that name such packages get a warning; the nightly can fail a kit build. |
| `needrestart` 3.11, `unattended-upgrades` 2.12 | Restart hints, automatic updates on normal Debian | Not used: the image is read-only and updates are whole signed bundles. Noted so nobody adds them by habit. |

Rules: a pack with a fixable critical CVE is blocked from the index until rebuilt; a kit installed on a box with a new advisory shows "update available" and a red badge if no fix exists.

### 2.7 Usage tracking that stays on the box

Goal: the owner sees what is installed, what is actually used, what is big and idle. Nothing leaves the box by default.

- **Local usage log** (`/data`): kit id, version, installed date, last launched, launch count (from the app launcher and the services each kit declares in its manifest). Plain counters, no content, no user identity.
- **Popcon-like, but local:** Debian's `popularity-contest` 1.78 (main, GPL-2+) sends a weekly vote to Debian. We do NOT enable it. We copy the idea: the same counts, kept on the box, shown on the Software screen as "not used in 90 days".
- **Optional sharing (opt-in, off by default, sovereign):** the owner may export a "usage report" file and send or publish it where they choose. No account, no automatic upload, no central server of ours. If a community registry later wants popularity, it receives owner-initiated, anonymous, rounded counts.
- **Fleet:** on a mesh of boxes the hub can show the whole fleet's kits and sizes, still over the owner's own fabric.

### 2.8 How people reach it (Dashboard, CLI, API, SDK, MCP)

One API in the gateway (`core/`), one generated SDK, and every surface calls it:

| Surface | What it offers |
|---|---|
| **Dashboard "Software" screen** | Tabs: Installed, Browse, Updates, Base system. A kit card shows plain description, licence badge (green open / amber review / red not free), size, hardware fit ("needs a GPU: this box has none"), security badge, tier badge, last used. Buttons: Install (opens the approval card), Remove, Roll back to previous version. A "Why is this here?" link lists who needs each package. |
| **CLI** | `onemind kit list / show / install / remove / rollback / verify / inventory export` |
| **API** | `GET /kits`, `GET /kits/{id}`, `POST /kits/{id}/install` (creates an approval, does nothing until approved), `GET /inventory`, `GET /inventory/security` |
| **SDK** | Generated from the OpenAPI spec as today (`make -C sdk gen`) |
| **MCP** | Tools `kit_list`, `kit_inspect`, `kit_propose_install`. The AI may list, explain and PROPOSE; the owner approves. AI never installs by itself. |

### 2.9 The gate: every install is an approved action

1. **Propose:** owner, CLI, API or AI creates an install request. No change yet.
2. **Show:** the approval card lists packages, licences, size, hardware fit, tier, signer, "what this can touch" (a sysext adds files to `/usr`; a confext changes `/etc`).
3. **Verify offline:** signature of pack (and the index) against the box's key set, `os_match` against the running OS, SBOM licences against policy (denied = refuse; review = extra warning), hash check. No network needed.
4. **Scan before enable:** ClamAV (`clamav` 1.4.6 in main) over the staged image, in quarantine first (the stage-then-move design in `internal/hostext/hostext.go` already works this way).
5. **Approve:** one tap by the owner, with the existing step-up rules for higher tiers (higher risk tiers need a stronger check).
6. **Enable and health-check:** merge, run the manifest's `tests`; if any fails, unmerge and report.
7. **Record:** audit log entry, inventory row, rollback copy kept (previous pack version stays until the next one is confirmed).
8. **Unsigned or community packs:** only the `data` and `flatpak` layers for unsigned content, with a red label; unsigned sysext or confext are refused (image policy is signed-only).

### 2.10 Licence rules for kits

| Rule | Why |
|---|---|
| Kits list only `main` packages by default | `main` is free by Debian's rules and fits our Apache-2.0 product and the sovereignty rule |
| `contrib` (free but depends on non-free things) is allowed only with an explicit flag and a plain warning. Example: `llm` is in contrib in trixie, per the founder note, UNVERIFIED here; re-check with the index before adding. | Founder asked for `llm`; the owner must see the caveat |
| `non-free` (for example NVIDIA's driver and CUDA toolkit, per the founder note) is never in the base and never in a default kit; offered only as an owner-initiated download kit with a red label and a "not open source" notice | Sovereignty (open licence, swappable) |
| AGPL / GPL-3 programs run as separate programs, not linked into our Apache code | Matches D-001 guardrail |
| Model and voice files need a recorded licence; "research only" or non-commercial is denied | `licence-gate.py` already denies unknown model licences |
| Patent-encumbered codecs: flag in the manifest (`codecs:`) so the screen can say so | Legal exposure differs by country (not legal advice) |

---

## Part 3. What exists versus what is new

| Piece | Status | Evidence |
|---|---|---|
| Frozen Debian copy, package lists, layers | Exists | `os/rootfs/` |
| Nightly security check, snapshot switch, VEX, scan gate | Exists | `os/update/` |
| Licence gate (packages and models) | Exists, watch list only | `licence-gate.py`, `licence-watch.txt` |
| SBOM per image (syft SPDX) | Exists | `CHANNEL.md` |
| Signed A/B updates (RAUC) and TUF channel | Exists | `os/update/` |
| Host extension install and verify (sysext/confext, signed-only policy) | Exists on the box | `internal/hostext/` |
| Flatpak install on `/data` | Exists | `internal/flatpak/`, #1097 |
| Market kits (app bundles), one approval | Exists | `core/onemind_core/appstore/kits.py`, `kitinstall.py` |
| Space kit file format | Exists | `dashboard/src/shell/spaces/kitFile.ts` |
| `onemind` CLI, gateway API, SDK generation | Exist (no kit/inventory commands for tool packs) | `cmd/onemind`, `core/`, `sdk/` |
| Kit manifest, validator, `kits/` folder | **New** | none in repo |
| Pack builder (mkosi + repart + signing), pack index in TUF | **New** | none in repo (no mkosi/reprepro/aptly/debsecan mentions found outside research) |
| Own apt repo (`+onemind` packages, pin file) | **New** | none |
| Whole-system inventory (`inventory.json`) | **New** (pieces exist) | none |
| Pack security and support tracking | **New** (base exists) | none |
| `debian-security-support` in the image | **New** | not in the base list |
| Local usage log and Software screen | **New** | none |
| Pack signing key and ceremony step | **New, needs a founder call** | `KEYS.md` has the release set |

## Ten build steps for Codex agents

Each is one PR, under about 600 lines, tests in the same PR, one `changes/` fragment, `git commit -s`. Order matters. No robotics work. Real data only.

| # | Step | Files it touches (new unless noted) | Test |
|---|---|---|---|
| 1 | **Kit manifest schema + validator.** Schema `onemind.kit/v1`, size limit, strict fields, the allowed `delivery` and `tier` values, a `licences-must-be-open` check for `main` | `sdk/schemas/kit-v1.json`, `scripts/kits/validate.py`, `kits/README.md`, `kits/example-terminal-comfort.yaml` | Unit: good file passes; unknown field, bad tier, oversize, missing licence fail |
| 2 | **Debian-name check for kits.** CI step that resolves each package name and min version against the frozen snapshot's `Packages` index and fills `size_mb` and `licences` | `scripts/kits/resolve.py`, `.github/workflows/kits.yml` (new) | Unit on a small fixture index; a made-up package name fails; a name-trap (wrong description) is reported |
| 3 | **Inventory builder.** Merge base `packages.txt` + syft SPDX + licence-gate output + security report into `inventory.json` and a Markdown view | `os/update/inventory.py`, `os/update/tests/test_inventory.py` | Fixtures from `os/update/tests/fixtures`: columns present, "needed by" correct, denied licence flagged |
| 4 | **Support status in the image and inventory.** Add `debian-security-support` to the base list, read its list into the inventory | `os/rootfs/packages/debian-common.txt` (edit), `os/update/licence-watch.txt` (edit), `os/update/inventory.py` | Unit for the parser; image build leg only (single-leg run per the "train is not a debugger" rule) |
| 5 | **Pack builder (CI).** Given a manifest, build a sysext with mkosi + systemd-repart from the frozen snapshot, write `extension-release`, sign with a throwaway test key, emit pack SBOM | `scripts/kits/build-pack.sh`, `os/kits/mkosi.conf.d/` | Build one tiny pack in a CI VM; `internal/hostext` verify accepts it; wrong `VERSION_ID` is refused |
| 6 | **Pack index in the update channel.** Add pack files and `packs.json` to the TUF targets; client verifies | `os/update/tuf-repo.py` (edit), `os/update/CHANNEL.md` (edit), `os/update/tests/test_tuf_packs.py` | Existing TUF test pattern: pack hash tamper fails; index rollback refused |
| 7 | **Gateway kit API + approval.** Endpoints `GET /kits`, `POST /kits/{id}/install` (proposes), `DELETE`, rollback; reuse the approval engine and `internal/hostext` through the node daemon; scan-before-enable | `core/onemind_core/kits_api.py`, `internal/hostext/` (small edit), `sdk/openapi/onemind-v1.json` (regenerated) | `make -C core test`: install without approval does nothing; denied licence refused; failed health test unmerges |
| 8 | **CLI + MCP tools.** `onemind kit ...`, MCP tools list/inspect/propose | `cmd/onemind/kit.go`, `internal/mcpbridge/` (edit) | Go tests next to existing CLI tests; MCP cannot call install, only propose |
| 9 | **Software screen.** Tabs Installed/Browse/Updates/Base, licence/size/security/tier badges, approval card, remove/rollback, "why is this here" | `dashboard/src/screens/software/`, route wiring | Dashboard unit tests; empty state is honest ("no kits installed"); no demo data |
| 10 | **Own apt repo + local usage log.** `reprepro` config with `+onemind` suffix and priority-100 pin file, `why.md` check, first backport (llama.cpp or whisper.cpp from Debian testing source); node daemon usage counters shown on the Software screen | `os/apt-repo/` (conf, pin file, README), `scripts/apt-repo/build.sh`, `internal/kitusage/` | Pin test: Debian wins when both exist; a package without `why.md` fails CI; counters survive restart and never leave the box |

Open decisions for Zeus (not decided here): (a) a separate pack-signing key certified by the release root, or reuse the release key; (b) whether `contrib` packages such as `llm` may appear in kits at all or only as a flagged install; (c) community registry timing (after steps 1 to 9 work end to end).

## Sources

- Repo files read (paths above), `docs/DECISIONS.md` (D-001, D-007, D-041), `research-output/debian-deep/02-OMARCHY-AND-CUSTOMIZATION.md` (four layers, trust tiers, OS-match rule), the founder calls of 2026-12-07.
- Debian index and `debian/copyright` pages read 2026-12-07: mkosi 25.3-7 (LGPL-2.1+), reprepro 5.4.6 (GPL-2, GPL-2+, public-domain, Expat), aptly 1.6.1 (GPL-2+, Expat), debsecan 0.4.20.1 (GPL-2+), debian-security-support (GPL-3.0+ and GPL-2.0), popularity-contest 1.78 (GPL-2+), cosign 2.5.0 (Apache-2.0, 68 MB: not needed here, listed because it is the common way to sign containers), systemd 257.13 (LGPL-2.1+ and others), apt 3.0.4 (GPL-2+ mix).
- systemd-sysext behaviour (OS-match, signed images, `/var/lib/extensions`): systemd documentation as summarised in report 02; UNVERIFIED by a fresh fetch in this report.
