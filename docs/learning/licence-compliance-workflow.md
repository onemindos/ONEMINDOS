<!-- SPDX-License-Identifier: Apache-2.0 -->
# Licence compliance workflow (founder guide)

**Answer first:** yes, OneMind OS can ship Debian packages plus our own Apache-2.0 code as signed images (D-001). We owe a few written promises and a clean paper trail. The repo already builds most of the paper; the source offer is not yet published on the release, and nobody has shown a lawyer any of it.

**This is not legal advice; a lawyer must review it before OneMind is sold.** Anything marked UNVERIFIED was not checked against a primary source. Details: `research-output/debian-deep/native/patterns/licensing-sovereignty.md` (the guide).

Terms: **SBOM** = software bill of materials, the list of every part in an image. **Copyleft** (GPL family) = "if you pass the program on, pass the source on too". **Corresponding source** = the exact source of what we shipped. **Non-free** = software whose licence is not fully open, such as NVIDIA's driver. **Firmware** = small programs that run inside hardware (Wi-Fi, CPU microcode).

## 1. What we owe, in 8 lines
1. Keep every part's licence text and copyright notice with the image (`THIRD-PARTY-NOTICES.txt`).
2. For GPL/LGPL parts, offer the exact source for 3 years after the last box ships (written offer, `SOURCE-OFFER.txt`).
3. Never link GPL code into our Apache-2.0 binaries; run it as a separate program or in its own container (D-035).
4. AGPL engines: unmodified only, own container, source link shown, listed and flagged for review (not refused, founder call 2026-12-07).
5. Non-free pieces (NVIDIA, firmware) ship only where allowed, unmodified, with their licence shown, and never become something the OS depends on.
6. The owner can install their own signing key and image, because GPL-3 forbids a box that only runs our signed build.
7. Models, maps and encyclopaedias keep their own licences (CC BY-SA, ODbL, AI model terms), shown with the pack.
8. Do not use the "Debian" name in our product name; we say "built on Debian 13", with a disclaimer. And: a lawyer reviews before the first sale.

## 2. The workflow

| WHEN | WHAT | WHO | HOW IT IS CHECKED |
|---|---|---|---|
| A PR adds a package or engine | Record its licence (SPDX id) and Debian area (`main`, `contrib`, `non-free`). Give it a light: green, yellow or red (section 4). Add the line to the capabilities catalogue. A red item is not added. | The builder agent writes it; the reviewer confirms | Package: its name goes in `os/update/licence-watch.txt`; the gate reads its `debian/copyright`. Engine: row in `deploy/engines.yaml`, checked by `scripts/check-engines.py`. Review of the PR |
| Every image build | Make the SBOM and the licence report; run the licence gate. **Flag for review** = the item is listed in `licences.md` with reason, owner and date, and the build goes on. Only red (non-free, non-commercial, unknown model licence) fails the build | CI (automatic); Zeus reads the flag list at release | `os/update/scan-rootfs.sh` runs `licence-gate.py`; outputs `.spdx.json`, `.licences.json`, `.licences.md`. Fails on exit 1 |
| Every release | 1) Publish the SBOM and licence list with the release. 2) Publish the written source offer. 3) Source = Debian source packages at the pinned snapshot date (`os/versions.lock.yaml`, `snapshot.debian.org`) plus our repo at the release tag. 4) Keep the release records (SBOM, notices, offer text, snapshot date, tag, sha256) for at least 3 years after the last box ships. 5) Mirror the pinned Debian source ourselves, so a Debian outage cannot break our promise | Merge coordinator runs the release; Zeus ticks the checklist (section 6) | Release assets list (`.github/workflows/security-nightly.yml`); a release-records folder (missing today, see section 3) |
| A new kit or offline pack | Same checks as a package. Each model, map or content pack carries a `LICENCE` file, a source link and a manifest row (licence, commercial use yes/no, redistribution yes/no). Wikipedia is CC BY-SA, OpenStreetMap is ODbL: attribution, and the share-alike applies to the data, not to our code. AI models: Apache/MIT green; OpenRAIL, Llama, Gemma terms yellow and optional download; "research only" red | Builder; reviewer | Gate checks a model list's `licence` field (unknown = denied). No check for the manifest fields or for content packs yet |
| Non-free items | **Firmware** (`non-free-firmware`): may ship by founder decision 2026-11-21, one licence row per package, unmodified, `FIRMWARE=no` build kept. **NVIDIA driver 550**: only on the opt-in NVIDIA board image, never the default image; show the licence and have the owner accept it on first use; no marketing for navigation, military or autonomous use. **CUDA toolkit**: user-installed until a lawyer or we have read its licence (UNVERIFIED). Same for `libdvd-pkg`, `unrar` | Builder; Zeus decides any change | `os/rootfs/firmware/resolve.sh` refuses a firmware package without a row; `os/boards/x86_64-efi-nvidia/gpu/licences.txt`; gate denies `contrib`/`non-free` sections |
| Names and logos | Ours: "OneMind" belongs to us; Apache-2.0 gives nobody our name. Debian's: never in our product name or logo; text says "built on Debian GNU/Linux 13, not affiliated with or endorsed by Debian". No other company's logo in our UI beyond plain factual naming | Zeus; site and UI builders | A text check for "Debian" in names and a `TRADEMARKS.md` do not exist yet |
| Every quarter | Re-run the gate on the newest image; read the flag list; re-read NVIDIA, Llama, Gemma and Wikipedia terms for changes; check the snapshot mirror is still reachable; check the Debian firmware and licence news | Zeus with a builder agent | One checklist in the release records |
| Before the first sale | A lawyer reviews this workflow, the guide and the sample release records. Bring: this file, the guide, the latest `THIRD-PARTY-NOTICES.txt`, `SOURCE-OFFER.txt`, `licences.md`, the SBOM, `deploy/engines.yaml`, the NVIDIA and firmware licence rows, the product page wording and the questions in section 5 | Zeus | The lawyer's written answer, saved in the repo (founder-requested decision entry) |

## 3. What exists today versus what is missing

| Exists today (checked in the repo) | Missing or unclear |
|---|---|
| `THIRD-PARTY-NOTICES.txt` written at image build from the real package list: `os/rootfs/notices/third_party_notices.py` | The notices script says "not stated" and goes on; no build fails on it |
| `SOURCE-OFFER.txt` in the image: `os/rootfs/layers/onemind/usr/share/doc/onemind/SOURCE-OFFER.txt` (points to the pinned snapshot and `apt-get source`) | The offer is not attached to the release as its own file (UNVERIFIED: `security-nightly.yml` lists the SBOM, CVE report, VEX, gate and licences files, not the offer or notices). It does not state the 3-year term (UNVERIFIED; read it) |
| SBOM `.spdx.json`, `.licences.json`, `.licences.md`, `.vex.json` per image: `os/update/scan-rootfs.sh`, attached to the release in `.github/workflows/security-nightly.yml` | The release attaches `.spdx.json` and `.licences.json`, but the signed update manifest (`os/update/build-release.sh`) lists only bundle, SBOM and CVE report |
| Licence gate for watched packages and model lists, denies `contrib`/`non-free`: `os/update/licence-gate.py`, list in `os/update/licence-watch.txt`, test `os/update/tests/test_licence_gate.py` | AGPL counts as "open" and passes silently, so it is not flagged or listed; the gate covers only the watch list, not every package |
| Engine register with SPDX id, runs-as, modified flag; GPL/AGPL must be a container: `deploy/engines.yaml`, `scripts/check-engines.py` | None for packages in the base image beyond the watch list |
| Firmware rows and refusal: `os/rootfs/firmware/licences.txt`, `resolve.sh`; NVIDIA on its own board: `os/boards/x86_64-efi-nvidia/gpu/licences.txt` | The NVIDIA licence screen and acceptance on first use (UNVERIFIED, not found); CUDA licence not read |
| Pinned Debian snapshot: `os/versions.lock.yaml` | No mirror of the pinned Debian source; no stored release records; no source script |
| SPDX header lint on our files: `scripts/lint.sh`; JS licence check: `scripts/npm-licence-check.py`; DCO sign-off | No check that our Go and Python dependencies are free of GPL (the "aggregation guard") |
| Owner-key idea in the Secure Boot plan | No test that an owner-signed image boots (UNVERIFIED) |
| Trademark advice in `research-output/17-business-licensing-gtm.md` | No `TRADEMARKS.md`, no Debian disclaimer check; no licences screen in Settings (nothing found in dashboard/desktop) |
| Not legal advice notes in the guide | No lawyer has reviewed anything |

## 4. The traffic light, short

| Light | Example from our image or kits | Rule |
|---|---|---|
| Green | `restic`, `nats-server`, `tesseract-ocr`, Noto fonts | Notices file only |
| Green | `bash`, `coreutils`, `grub2`, Linux kernel, `ffmpeg` as a program | Source offer; never link into our code |
| Green | Apache/MIT AI models, OSM glyph fonts (OFL) | Licence and attribution |
| Yellow | `firmware-sof-signed`, `firmware-mediatek` (non-free-firmware) | Licence row, unmodified, `FIRMWARE=no` build |
| Yellow | `ghostscript` (AGPL-3+, already in via `cups`), `prusa-slicer` | Flag, list, unmodified, own container where an engine, source link shown |
| Yellow | Wikipedia ZIM packs (CC BY-SA), OSM tiles (ODbL) | Attribution, licence file with the pack |
| Yellow | Llama or Gemma terms, OpenRAIL models; H.264/HEVC/AAC codecs | Optional download with terms shown; lawyer before selling boxes with codecs on |
| Yellow, own board only | NVIDIA driver 550 | Opt-in image, licence shown, no critical-use marketing |
| Red | NVIDIA CUDA toolkit (licence unread), `libdvd-pkg`, `unrar`, Redis 8 | User-installed or replaced (Valkey) |
| Red | "Research only" models, Microsoft/Apple fonts, "Debian" as our brand | Never ship; owner may download research models themselves |

## 5. Questions for the lawyer
1. Does our signed-image plus owner-key design satisfy GPL-3 for a home box (consumer "User Product")?
2. `llm` 0.23 is in Debian `contrib`: may it ship in the default AI kit, or stay optional?
3. NVIDIA driver clause 1.1(d) (unmodified binaries) versus DKMS-built modules: allowed in our image? Is the "critical applications" indemnity (clauses 2.10, 2.11) a risk for us as seller?
4. May a sold box carry `non-free-firmware`, and what wording do we need on the product page?
5. Do we need to pay patent pools for boxes that decode H.264/HEVC/AAC, in which countries?
6. Is the written source offer plus a self-run mirror enough, and is 3 years the right term for every component?
7. AGPL engines (ghostscript, Immich, PhotoPrism, prusa-slicer): is "unmodified, own container, source link" enough if we host for others later?
8. Does shipping Wikipedia (CC BY-SA) and OSM (ODbL) data on a sold box add duties beyond attribution?
9. Model terms (Llama, Gemma, OpenRAIL): may we offer them as downloads inside OneMind's Model Manager?
10. How should the Debian disclaimer and our own trademark be written, and should we register "OneMind"?
11. Export rules for strong encryption (LUKS, TLS, WireGuard) when selling hardware across borders.
12. The "no relicensing, DCO, no CLA" pledge: any gap for contributors' code?

## 6. The founder's checklist
Before every release:
- [ ] The release lists the SBOM, `licences.md` and `THIRD-PARTY-NOTICES.txt`.
- [ ] The written source offer is attached and names the 3-year term.
- [ ] The Debian snapshot date and our release tag are recorded in the release records.
- [ ] The flag-for-review list was read by me; each AGPL or yellow item has a reason, owner and date.
- [ ] No red item is in the image; NVIDIA and CUDA are not in the default image.
- [ ] The About screen shows the licences and the Debian disclaimer.
Before the first sale:
- [ ] A lawyer has read this file and the guide; their answers are saved in the repo.
- [ ] The release records of one real release were shown to them.
- [ ] The product page says "built on Debian 13, not affiliated with Debian" and does not promise NVIDIA use for navigation or military work.
- [ ] The owner-key install steps are in the recovery kit and have been tested once.

## 7. Next steps for the build (each one PR)
1. **Source offer on the release:** attach `SOURCE-OFFER.txt` and `THIRD-PARTY-NOTICES.txt` as release assets, state the 3-year term, and add them to the signed manifest (`os/update/build-release.sh`, `security-nightly.yml`).
2. **Corresponding-source script:** `scripts/release/corresponding-source.sh` fetches the Debian source packages at the pinned snapshot for every package in the image, records URL and sha256 in the release records, and can run against our own mirror.
3. **Licence gate: flag, not refuse, for AGPL:** `os/update/licence-gate.py` marks AGPL as `review` (listed in `licences.md` with reason, owner, date), keeps denying non-free, contrib and unknown models, and fails on "not stated"; update the test.
4. **Licences screen in Settings > About:** show the licence list from the image's notices and `licences.json`, the Debian disclaimer, and the source-offer link; wired to the gateway and the `onemind` CLI.
5. **Trademark and aggregation guards:** add `TRADEMARKS.md`, a text check that "Debian" is never in a product name, and a test that our Go and Python dependencies carry no GPL or AGPL licence.
