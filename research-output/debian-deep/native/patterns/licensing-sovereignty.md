# Licensing and sovereignty: combining Debian packages into OneMind OS

**This is a research note, not legal advice.** It reads licences and policies and states what they say. Anything marked **UNVERIFIED** was not checked against a primary source in this pass. A lawyer must confirm §10 before the first paid box ships.

## 1. Answer first

- **Yes, we can ship a Debian-based image and keep our own code Apache-2.0 (D-001).** Linux, Debian's tools and our gateway are separate programs in one image. The GPL calls this "aggregation" and it does not infect our code. What it does cost us: we must pass on licence texts, and we must make the matching source available.
- **The image already has one deliberate exception to "all free software":** `non-free-firmware` (CPU microcode, Wi-Fi, GPU firmware). Debian itself ships this on its official media since the 2022 vote. `FIRMWARE=no` builds a fully free image.
- **The biggest real risks are not the GPL.** They are (1) NVIDIA's driver licence, which forbids "critical applications" such as navigation, military and autonomous vehicles, (2) AI model licences that say "research only" or add use limits, and (3) GPL-3 rules on locked-down boxes, which our signed image touches.
- **Rule for the build:** every package, model and data file gets a licence row, and the build fails on a missing row or a red-list licence. Most of this machinery exists already (§8).

## 2. What our repo already enforces (read first)

| Source | What it says |
|---|---|
| `LICENSE` | Apache-2.0 for our code. |
| D-001 | Open core, Apache-2.0. Revenue is hardware, support, OEM programme, education. Guardrail: never copy code from PolyForm-NC, AGPL, GPL or unlicensed projects into Apache code. Patterns are fine, code is not. |
| D-035 (engine rules) | App binaries (phone, desktop) hold only permissive licences (MIT, BSD, Apache-2.0, MPL-2.0, CC0). GPL/AGPL engines run only unmodified (or changes published), in their own container, behind a standard protocol, data in open formats. Never: non-commercial APIs, "testing only" builds, paid-edition locks, someone else's trademark. |
| `scripts/check-engines.py` | CI check of the engine register; `APP_LICENCES` allow-list is 0BSD, Apache-2.0, BSD-2/3, CC0-1.0, public domain, MIT, MPL-2.0. |
| `os/rootfs/notices/third_party_notices.py` | At image build, writes `/usr/share/doc/onemind/THIRD-PARTY-NOTICES.txt` and `SOURCE-OFFER.txt` from the real package list, each package's `debian/copyright`, pinned binaries (k3s, NATS, Tailscale client, restic, Headscale), Go modules, Python and JS packages. Flags copyleft. |
| `os/rootfs/firmware/licences.txt` + `resolve.sh` | Every closed firmware package needs a licence row or the build refuses it. "Nothing else closed-source ships." |
| `os/boards/x86_64-efi-nvidia/gpu/licences.txt` | The GPU board is a separate, opt-in image; the default image has none of it. |
| `research-output/17-business-licensing-gtm.md` | Our protection is the trademark, not the licence. DCO sign-off, no CLA, no-relicensing pledge. Same "not legal advice" caveat. |
| Meshtastic (GPL-3.0; DECISIONS.md mesh entry) | Its bridge lives in its own repo; MeshCore (MIT) is the 1.0 messenger. |

Conflict to flag (not reopen): D-035 says GPL engines run "in their own container, unmodified". The **base OS** is different: Debian's GPL tools (bash, coreutils, GRUB, RAUC's tooling) ship in the root filesystem itself. §4 and §6 explain why that is fine, but D-035's wording should say "app engines" so nobody reads it as banning the Debian base.

## 3. Debian's archive areas, in plain words

Terms: **DFSG** = Debian Free Software Guidelines, the ten-point test for "free" in the Debian Social Contract. **Archive area** = the part of Debian's package repository a package lives in. Sources: debian.org/social_contract, debian.org/doc/debian-policy (chapter 2.2), debian.org/vote/2022/vote_003.

| Area | Meaning | In our image today |
|---|---|---|
| `main` | Passes the DFSG and does not need anything outside `main` to work. Debian's policy says this is the only area that is part of the Debian system. | Almost everything. |
| `contrib` | Free itself, but needs something non-free to work or build (an installer for a non-free thing, a build script for non-free source). | Only inside the GPU board (e.g. `nvidia-modprobe`, `nvidia-open-kernel-dkms` is contrib per our index). |
| `non-free` | Does not meet the DFSG (use limits, no source, no redistribution freedom). Not part of Debian. | None in the default image. Only the GPU board, install step only. |
| `non-free-firmware` | Split out in Debian 12: firmware blobs the hardware needs. Debian's 2022 general resolution (option 5 won, 289 votes) lets official media include it and says it is still not part of the Debian system. | Yes, by founder decision 2026-11-21 (microcode, Wi-Fi, GPU). Switchable with `FIRMWARE=no`. |

What the founder should take from this: **the licence label of the area is the first filter.** `main` is safe to combine in principle. Everything else needs a row, a reason and a switch to turn it off. Debian's own `debian/copyright` file for each package is the record of each part's licence, and our notices script already reads it.

## 4. What "distributing an image" obliges us to do

Giving someone an image (download, USB stick, a box we sell) is **conveying** in GPL words. Primary texts: gnu.org/licenses (GPL-2.0, GPL-3.0, LGPL, AGPL), apache.org/licenses/LICENSE-2.0, opensource.org, spdx.org.

| Licence family | Typical Debian examples (from `debian/copyright` we read) | What we owe when we ship a binary |
|---|---|---|
| MIT / BSD / ISC / Expat | many; `shim` is mostly BSD-2-Clause, `chromium` mostly BSD-3-Clause | Keep the copyright notice and licence text with the binary. Done by `/usr/share/doc/<pkg>/copyright` plus our notices file. |
| Apache-2.0 | `tesseract-ocr` (Apache-2.0 and MIT), k3s, NATS | Licence text, keep NOTICE files, mark our changes. Includes a patent grant that ends if you sue over patents. |
| MPL-2.0 | Firefox parts | File-level copyleft: changes to MPL files must be offered as source. Mixing with Apache code in one binary is allowed. |
| LGPL-2.1+ / 3 | `rauc` (LGPL-2.1+ and GPL-3+ files, per its copyright file), `libmp3lame` (LGPL-2+) | Licence text, and the user must be able to swap the library for their own version (dynamic linking or source offer). Debian's shared libraries satisfy the swap rule. |
| GPL-2 / GPL-3 | `bash`, `coreutils`, `grub2` (GPL-3+ per its copyright file), `x264` (GPL-2+), `kiwix-tools` (GPL-3.0-or-later), Linux kernel (GPL-2 with syscall exception, UNVERIFIED here) | Licence text, **complete corresponding source** for exactly what we ship, and no extra restrictions on the recipient. |
| AGPL | not in the default image | Same as GPL plus: users who reach it over the network must be offered its source. See §6. |

### 4.1 Source offer: how Debian helps
- Debian publishes the source of every package, and **snapshot.debian.org** keeps every historical version by date. Our images pin one snapshot date (`os/versions.lock.yaml`), so "the source for this image" is **the snapshot URL for the date in the image's `build-info.txt`**, plus our own repo at the tagged commit.
- GPL-3 section 6 offers three ways: ship the source with the binary, a written offer valid at least three years, or (for network distribution) a place to download it next to the binary. Our `SOURCE-OFFER.txt` is the written-offer route. Keep the Debian snapshot reachable for three years after the last box ships, and **mirror it ourselves** for offline-first customers (the snapshot being down must not break our promise). A mirror of the sources for one pinned date is small next to the image. UNVERIFIED: exact size, measure it.
- Fonts, firmware and models are also "things we convey": see their rows below.

### 4.2 Our own code
Apache-2.0 with DCO sign-off, SPDX header in each file (already the repo convention). Our trademark and Market curation stay ours (D-001).

## 5. Aggregation versus derivative work

Terms: **derivative work** = a work built from another so that it needs the original's licence. **Aggregation** = separate programs shipped together. The FSF's GPL FAQ says separate programs that talk through pipes, sockets or command lines are normally separate works; programs that link into one binary or share complex internal data are normally one work. (Source: gnu.org/licenses/gpl-faq, "mere aggregation". Courts have not settled the edges: UNVERIFIED as law.)

| Our pattern | Reading | Verdict |
|---|---|---|
| Image contains Linux + bash + our Go daemon side by side | Aggregation on one medium | Green |
| Our gateway runs `ffmpeg`, `restic`, `rauc` as subprocesses, or calls them through a socket | Separate programs | Green |
| Our daemon (Go) **links** a GPL library into the same binary | One combined work, our binary must be GPL-compatible | Red for Apache binaries. Use the tool as a subprocess, or choose an LGPL/permissive library |
| Our code links an **LGPL** library dynamically | Allowed, user can swap the library | Green. Static linking needs care |
| Our code links Debian's **libx265** (GPL-2+ per its copyright file) or FFmpeg built GPL (Debian's FFmpeg binaries are GPL-2+/GPL-3+ per its copyright file) | One work, GPL applies | Yellow. Call the `ffmpeg` binary instead of linking |
| A GPL daemon in a container, we talk HTTP | Separate programs | Green (this is D-035's pattern) |
| We **modify** a GPL program | We must publish our changes (source offer for that package) | Yellow. Keep patches upstream-able, publish a patch repo |

Apache-2.0 is one-way compatible with GPL-3 (Apache code can go into a GPL-3 work) but **not with GPL-2-only**. That is why linking is the line to watch, and why the build should list every GPL-2-only component (the kernel is the main one and is never linked to our code).

## 6. AGPL and network services

**AGPL** adds one rule to the GPL: if users interact with the program over a network, you must offer them its source, including your changes. Running an **unmodified** AGPL program, as its authors ship it, only requires pointing users to the source. Modifying it and offering it as a service requires publishing the changes. Debian's Social Contract and DFSG accept AGPL; it sits in `main`.

OneMind's position (D-001, D-035): AGPL programs may run **unmodified, in their own container, behind a protocol**, never copied into our code. Our box is a single-owner box, so the "users over a network" are the owner's family and staff. If the box is later offered as a **hosted service** to other people, an AGPL component we modified would trigger the source duty. Practical rule: **no modified AGPL, ever; unmodified AGPL only with its source link shown in the app's About screen.** Several competitors' licences (Olares AGPL, Umbrel PolyForm-NC) show why this matters; see file 17.

## 7. Locked images: GPL-3 "anti-tivoization"

**Tivoization** = shipping GPL-3 software on a device that only runs the vendor's signed build, so the user cannot run their own modified version. GPL-3 section 6 fixes this for **User Products**: a "consumer product" (typically used for personal, family or household purposes) or anything built into a dwelling. If we convey GPL-3 object code in or for a User Product, we must give the user the **Installation Information** (methods, procedures, authorization keys) needed to install and run modified versions. Two limits in the text: it does **not** oblige us to keep providing updates, warranty or support for a modified device, and network access may be denied if the modification harms the network. (Source: gpl-3.0.txt, section 6, read this session.)

What this means for a Secure Boot, read-only, RAUC image:

| Fact | Consequence |
|---|---|
| GPL-3 programs ship in the image (bash, GRUB `GPL-3+`, parts of RAUC) | Section 6 applies to a consumer box. A home box sold to a family likely counts (doubtful cases go in favour of coverage, per the text). UNVERIFIED how a court treats a home server. |
| **The OWNER holds the keys** (founder decision, Secure Boot plan, D-008 spirit) | This is the clean answer: the owner can enrol their own Secure Boot key (MOK or firmware db), sign their own image and install it. Installation Information is then in the owner's hands. |
| If **we** held the only signing key and the box refused all other images | Textbook tivoization. We could not ship GPL-3 parts in that box. |
| Our signed RAUC bundles and update service | Fine, as long as an owner-key path exists and RAUC accepts owner-signed bundles. |

Build requirement: document, test and ship "install your own key and your own image" (a recovery-kit step), and never create a state where only our key can boot. Note: Debian's `shim` is Microsoft-signed by design, so the default boot already allows enrolling a user key (MOK); keep that path alive. The Linux kernel is GPL-2 (not GPL-3), so the strict rule does not apply to it, but the same owner-key design covers it.

## 8. Patent-encumbered codecs, firmware, fonts

### 8.1 Codecs
**Patents are not licences.** A patent can cover software that is copyright-free. Debian ships `libx264-164`, `libx265-215`, `libavcodec61`, `lame` and `libmp3lame0` all in **main** (our index), because Debian's rule is about copyright licences, not patents; Debian leaves patent risk to the user and the country. The MP3 patents have expired (UNVERIFIED here); H.264, H.265/HEVC and AAC still sit in patent pools (Via LA, Access Advance, UNVERIFIED current terms).

| Item | Debian area | Verdict |
|---|---|---|
| Play and decode H.264, HEVC, AAC through FFmpeg/VLC | main | Yellow. We ship software; patent holders may ask the **seller of a box** for royalties in some countries. Ask counsel before selling boxes that decode HEVC. Prefer hardware decoders (VA-API) and open codecs (AV1, VP9, Opus, FLAC) as defaults. |
| Encode H.264/HEVC (x264, x265) | main, GPL | Yellow. Ship, but do not enable by default. |
| `libdvd-pkg` (contrib, installer for a DVD decryption library) | contrib | Red in the image. User-installed only (DMCA-type laws). |
| `unrar` (non-free), `rar` (non-free); `unrar-free` is main | non-free / main | Red for the non-free ones; `unrar-free` is green. |
| Fraunhofer `libfdk-aac` | not in Debian 13 trixie (0 rows in our index) | Not in Debian 13. Do not add from elsewhere (non-free, patent). |

### 8.2 Firmware blobs
Debian's `firmware-nonfree` source package (version `20250410-2` in trixie) has a `debian/copyright` listing a separate licence per vendor, mostly "permission to redistribute in binary form, unmodified, with notices". Its header also lists files **Debian removed** because the licence allows redistribution only as part of a kernel (e.g. `emi26`, `keyspan`, `rsi`). So the Debian package is already filtered. Rules for us: ship it unmodified, keep the per-vendor licence texts (the package copyright file does this), keep a `FIRMWARE=no` build, say plainly in the product page that the image includes closed firmware for hardware to work. Sovereignty note: a box with closed firmware is **not** a fully open box, whatever we say; the fully-open build is the honest answer for the strictest buyers.

### 8.3 Fonts
Debian's `fonts-noto-core`, `fonts-liberation`, `fonts-dejavu-core` are in main. Typical licences are SIL OFL-1.1 (Noto, Liberation) and the Bitstream Vera / DejaVu licence (UNVERIFIED per package this pass; `debian/copyright` files are the source). OFL: you may ship and bundle fonts, you may not sell the font alone, and modified versions must not use the reserved name. Green. **Do not ship Microsoft or Apple fonts**, and do not bundle "free for personal use" fonts in the brand kit.

## 9. NVIDIA driver and CUDA

Read this session: the actual `debian/copyright` of `nvidia-graphics-drivers` 550.163.01-2 (the "NVIDIA Driver License Agreement"). Packages are in Debian non-free (`nvidia-driver`, `nvidia-cuda-toolkit`, `nvidia-cuda-dev`); `nvidia-open-kernel-dkms` is contrib (all per our index).

| Clause (paraphrased from the text) | What it means for an image |
|---|---|
| 1.1(d): you may distribute the SOFTWARE **for use with operating systems under an OSI-approved open source licence**, if the **binaries are unmodified** and the Agreement is given to each recipient | We may include it in a Debian/Linux image. We must ship the licence text and not modify or repack the binaries. DKMS building the kernel modules from the shipped source on the build host is the normal Debian way; the licence also allows modifying source parts (1.1(b)). UNVERIFIED whether a lawyer treats a DKMS-built module as "unmodified". |
| License is "non-exclusive, **revocable**, non-transferable" | NVIDIA can end it. Sovereignty risk: never make the OS depend on it. |
| 2.1: only with microprocessors/SoCs/GPUs **designed and sold by NVIDIA** | No use on other vendors' hardware. |
| 2.7: you may not sell, rent or distribute the SOFTWARE except as granted; no commercial hosting services | Selling a box that contains it rests only on 1.1(d). Hosting the GPU as a paid service is excluded. |
| 2.8: GeForce/Titan software only on hardware you own, **not for datacenter deployment** | A consumer-GPU box in a home is fine; renting a rack of GeForce cards is not. |
| **2.10: not certified for "Critical Applications", examples listed: avionics, navigation, autonomous vehicles, automotive, military, medical, life support.** And 2.11: **you indemnify NVIDIA** for claims from such use | Directly relevant to robotics and TAK/navigation. We must not market the NVIDIA image for those uses, and the indemnity clause is a **lawyer question** (§11). The AI-never-actuates-without-approval rule helps but does not remove this. |
| Components under other licences (GPL-2.0+, Expat, zlib/libpng parts) | Each keeps its own licence. |

Decision for the table: NVIDIA stays **opt-in on its own board** (as already built), shown to the owner with this licence before first use, never in the default image. Prefer open drivers (nouveau and NVK in Mesa, main) where they are enough, and say so. **CUDA toolkit (`nvidia-cuda-toolkit`): its licence text was NOT read this pass. UNVERIFIED.** Treat as red for the image until read; offer as a user-installed add-on.

## 10. AI models, datasets, content

Model licences are **not** Debian's business; Debian's index has no `llama.cpp`, `ollama` or `whisper.cpp` (0 rows in trixie), so those engines come from upstream (MIT for llama.cpp and Ollama, per their repositories, UNVERIFIED this pass) and go through our engine register (D-035/D-032).

| Model licence type | Can it ship in an image or offline pack? |
|---|---|
| Apache-2.0, MIT, BSD (many Mistral, Qwen, Whisper-class releases) | Green, with licence and attribution. Check each model card; the licence can differ per size. |
| OpenRAIL / RAIL family (use-restriction clauses that must pass downstream) | Yellow. Can ship, but the use restrictions travel with it; show them. Not "open source" under the OSI definition. |
| Llama community licence, Gemma terms (custom licences: attribution, naming rules, an acceptable-use policy; Llama adds a large-company user threshold) | Yellow. UNVERIFIED current text. Shipping is allowed with the licence; the terms conflict with D-035's "no outside account, open licence" spirit, so list them as **optional downloads**, not default. |
| "Research only", "non-commercial", gated behind accepting terms on a website | Red. Never in the image or a sold pack. The owner may download it themselves; show the terms. |
| Models whose weights are fine but **training data or outputs** have limits | Read the model card; UNVERIFIED case by case. |

Content and datasets:
- **Wikipedia** text is CC BY-SA (UNVERIFIED current version, per wikimediafoundation.org terms). A Kiwix ZIM pack (`kiwix-tools` GPL-3.0-or-later and `libzim9` are in Debian main per our index) may be shipped with attribution and the share-alike condition applying to the content itself, not to our code. Keep each ZIM's licence file with it.
- **OpenStreetMap** data is ODbL: attribution, and share-alike for derived databases. Planet tiles on our box fall under it (UNVERIFIED, read osm.org/copyright before shipping tiles).
- Voice models and OCR data: `tesseract-ocr` is Apache-2.0 per its copyright file; language data packages have their own rows (UNVERIFIED).
- Name trap: Debian's `piper` is a mouse-configuration tool, not the text-to-speech engine. Never install it for speech.

## 11. Trademark

- **"Debian" is a trademark of Software in the Public Interest.** Debian's policy (debian.org/trademark, read this session): you may not use Debian trademarks in a product or service name, may not use confusingly similar names, and may not use the Debian logo in your own branding. You may say your project is based on Debian if you make clear it is **not part of it or endorsed by it**. Example disclaimer on the page: "X PROJECT is not affiliated with Debian." Do not abbreviate, hyphenate or combine "Debian" with other words; ask the address on debian.org/trademark for edge cases.
- So: product name is **OneMind OS**, text says "built on Debian GNU/Linux 13", with the disclaimer on the website and in the About screen. Removing Debian's branding from the image is allowed and normal.
- Same rule runs the other way: Apache-2.0 gives nobody our name. Publish `TRADEMARKS.md` (recommended in file 17).
- Apps in Market: no one else's logo or name in our UI beyond plain factual naming.

## 12. Export control of cryptography (pointer only)
A box with strong encryption (LUKS, TLS, WireGuard, restic) is covered by export rules in some countries. In the US the relevant regime is EAR, with an exception path for publicly available open-source encryption that involves notifying the government (UNVERIFIED current form). Selling hardware across borders is a separate matter. **Lawyer or export adviser question, §14.**

## 13. Traffic-light table

| Class | Examples | Light | Conditions |
|---|---|---|---|
| Debian `main`, permissive (MIT, BSD, ISC, Apache-2.0, Expat, zlib) | `restic` (BSD-2 upstream), `nats-server`, `tesseract-ocr`, `shim` | **Green** | Notices file. |
| Debian `main`, LGPL | `rauc` libs, `libmp3lame0` | **Green** | Shared linking, licence text, swap path. |
| Debian `main`, GPL-2/3 tools used as separate programs | `bash`, `coreutils`, `grub2`, `ffmpeg` binary, Linux | **Green** | Source offer + snapshot mirror; owner-key path (§7). Never link into Apache binaries. |
| Debian `main`, GPL libraries (libx265, GPL-built libavcodec) | `libx265-215`, `libavcodec61` | **Yellow** | Use via subprocess. Patent note (§8.1). |
| `main` AGPL | any | **Yellow** | Unmodified, own container, source link visible. Never modified. |
| `non-free-firmware` | microcode, Wi-Fi, GPU firmware | **Yellow** | Licence row per package, unmodified, `FIRMWARE=no` option, honest wording. |
| Fonts OFL/Vera | Noto, Liberation, DejaVu | **Green** | Keep licence; no reserved-name reuse. |
| Open models (Apache/MIT) | per model card | **Green** | Attribution; check per size. |
| OpenRAIL, Llama/Gemma custom terms | per model card | **Yellow** | Optional download, show terms, no default. |
| CC BY-SA / ODbL content | Wikipedia ZIM, OSM tiles | **Yellow** | Attribution, share-alike on the data, licence file with it. |
| Patented codecs on by default | H.264/HEVC/AAC | **Yellow** | Counsel check before selling; prefer open codecs. |
| NVIDIA driver 550 | `nvidia-driver`, `libcuda1` | **Yellow (own board only)** | Opt-in image, licence shown, unmodified binaries, no critical-application marketing. |
| NVIDIA CUDA toolkit | `nvidia-cuda-toolkit` | **Red** (UNVERIFIED) | User-installed until licence is read. |
| `contrib` DRM/crypto helpers | `libdvd-pkg` | **Red** | User-installed. |
| `non-free` apps | `unrar`, `rar` | **Red** | Use `unrar-free` or skip. |
| "Research only" / gated models | per model card | **Red** | User downloads themselves. |
| Microsoft/Apple fonts, "personal use" fonts | any | **Red** | Never. |
| Debian name or logo as our brand | any | **Red** | Disclaimer instead. |

## 14. Checklist the build must enforce automatically

Most already exist (marked "have"); the rest are the next shippable steps, each one small enough for one Codex agent.

1. **have:** Every installed Debian package has a licence read from its own `debian/copyright` (`third_party_notices.py`). **Add:** fail the build on "not stated".
2. **Add:** a licence **allow-list and deny-list** file (SPDX IDs) next to `scripts/check-engines.py`; deny `AGPL-*`, `*-NC`, `CC-BY-NC*`, `SSPL`, `BUSL`, `LicenseRef-research-only` in the default image; require an exception row (reason, owner, date) for anything else.
3. **Add:** fail if any package from `contrib` or `non-free` (not `non-free-firmware`) is installed on a board whose `board.yaml` does not declare it. Read the `Section:` / archive area from the apt state at build.
4. **have:** firmware rows (`resolve.sh`) and GPU rows (`test_gpu_variant.py`). Keep `FIRMWARE=no` in CI as a nightly build.
5. **Add:** an "aggregation guard" test: no Go, Python or Rust dependency in our binaries has a GPL or AGPL licence (`go-licenses` or `go list` + SPDX; `npm-licence-check.py` already covers JS).
6. **have:** `SOURCE-OFFER.txt` in the image. **Add:** a release step that mirrors the pinned Debian snapshot's source for the build date and records the URL and sha256 in the release notes; keep it 3+ years.
7. **Add:** per-release `licences.json` (SBOM in SPDX or CycloneDX format) attached to the release and shown in the About screen.
8. **Add:** model and content packs carry a `LICENCE` and `SOURCE` file and a manifest row (name, version, SPDX or licence URL, "commercial use: yes/no", "redistribution: yes/no"); the Market and Model Manager (#371/#240) refuse to bundle a pack with `redistribution: no`. User-initiated downloads show the terms and record acceptance on the box only.
9. **Add:** a boot test (the "own key" test): an image signed by a test owner key boots after enrolling that key (supports §7). Pairs with the existing Secure Boot/UKI battery.
10. **Add:** a text check that "Debian" is never used as part of a product name in `brand/`, `site/`, UI strings; the disclaimer string exists.
11. **Add:** SPDX header check for our own files (already convention) and DCO check on every commit (already in place per file 17).
12. **Add:** codec defaults test: the default media profile uses open codecs; H.264/HEVC encode is off until enabled by the owner.

## 15. Open questions for a real lawyer

1. Is a home OneMind box a GPL-3 "User Product", and is "owner can enrol their own Secure Boot key and install their own signed image" enough Installation Information (§7)? Does a box sold to businesses change it?
2. NVIDIA clause 1.1(d) "unmodified binaries": does DKMS building modules at image build count? Does clause 2.10/2.11 (critical applications, indemnity) make a robotics, TAK or navigation edition sellable with this driver in the image?
3. Is a source offer by pointer to Debian's snapshot plus our own mirror enough for GPL-2 and GPL-3 on a sold box, and for how long (three-year minimum in GPL-3, confirm for GPL-2)?
4. Patent exposure for a **seller** of boxes that decode or encode H.264/HEVC/AAC, per target country.
5. Llama, Gemma and other custom model licences: may we put them in a sold offline pack, or only offer a download? Also output and training-data restrictions.
6. Does shipping a Wikipedia ZIM or OSM tiles pack inside a paid product create any share-alike duty on the product itself (we believe not, UNVERIFIED)?
7. US export classification and notice for a product with strong cryptography sold abroad.
8. Whether the trademark line "built on Debian, not affiliated" is enough, and registering "OneMind" in the target markets.
9. Whether keeping the Apache core and an optional paid Market/relay is compatible with every GPL/AGPL component we mirror (the "aggregation" reading) in each target jurisdiction.

## 16. Next step tied to the build

Requirement: the sovereignty checklist in D-036 and the engine register in D-032/D-035. First shippable step: items 2, 3 and 6 above (deny-list file, archive-area check, snapshot source mirror) in one small train, plus the D-035 wording fix in §2. Learning note for Zeus: a licence is the author's permission slip; the area label is Debian's summary of it; and a patent is a different permission slip that a licence does not cover.
