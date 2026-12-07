<!-- SPDX-License-Identifier: Apache-2.0 -->
# Completeness critic: what the native research missed

**Date:** 2026-12-07 · **Status:** review of `06-NATIVE-MASTER-PLAN.md`, `native/kits.json` and the `native/` area, app and pattern files. Not a decision.
**Evidence:** every package name, version, component and size below comes from the shared Debian index (trixie unless marked "forky" = Debian 14). Licences marked "copyright" were read from Debian's own copyright files (metadata.ftp-master.debian.org, stable). **This is not legal advice.**
**Ties to:** D-007 (Debian 13), D-014, D-024, D-035, D-041, D-044, the Debian-native-first rule (2026-12-06), the sovereign rule.

## Answer first

The catalogue is solid where it looked: all 622 kit packages exist in Debian 13 (612) or trixie-backports (10), all are `main`, no package sits in two kits, and the 30 licences I re-read all matched. Four things are wrong or missing:

1. **Two founder-decision clashes.** The Power Desktop kit (sway + Hyprland tiling, "picked at the greeter") goes against D-041, which rejected Omarchy-style tiling and says "no new tiling window manager". Task 1.7's plan to make the licence gate *deny* AGPL would fail today's image: ghostscript (AGPL-3+, copyright) is already pulled in by `cups`, and D-035 allows AGPL engines run unmodified in their own container.
2. **Offline traps in an offline-first catalogue.** gnome-weather, metar, python3-forecast-solar and geoclue-2.0 need the internet. The health-emergency area file itself calls gnome-weather "useless offline", yet it sits in the Sky kit.
3. **Machine-readable errors.** In `kits.json`, ten Power Desktop names carry " (trixie-backports)" inside the package name, so they are not valid names and task 1.6's resolver will reject them. Seven base additions and seven kit packages are already in the image as dependencies, so the size numbers are too high.
4. **Whole everyday niches are missing:** money, family history, recipes, labels and inventory, a console screen reader for the screenless box, HF radio propagation and logging, Morse training, CD/DVD import, offline news, children's coding, and a boot-time memory test. All are in Debian 13 `main`.

## (a) Valuable Debian 13 packages no area file mentions

How I checked: 29 description probes (household, farm, medic, radio, child, blind user, developer, maker), plus two name sweeps. Each hit below is in **no** file under `native/` or reports 01 to 07. Sizes are Installed-Size, in MB.

| Who needs it | Package (version) | MB | Licence (copyright, main stanza) | Why |
|---|---|---|---|---|
| Household money | gnucash (1:5.10) | 28.74 (+42.23 common) | GPL-2+ | Full home and small-business accounts, offline |
| Household money | grisbi (3.0.4) | 2.28 | GPL-2+ with OpenSSL exception | Lighter personal finance |
| Household money (text) | hledger (1.32.3) · beancount (3.1.0) | 50.28 · 1.35 | GPL-3+ · GPL-2 | Plain-text accounts: git-friendly, easy for AI to read (fits config-as-code) |
| Household money | eqonomize (1.5.9) | 6.18 | GPL-3+ | Household budget |
| Family | gramps (6.0.1) | 49.89 | GPL-2+ | Family tree and genealogy; a classic "keep it forever" offline archive |
| Kitchen | anymeal (1.33) · gnome-recipes (2.0.4) | 0.93 · 1.19 (+10.65 data) | UNVERIFIED | Recipe box offline |
| Home / field inventory | glabels (3.4.1) · barcode (0.99) · dmtx-utils · brother-ql (0.9.4) | 1.27 · 0.25 · 0.10 · 0.12 | GPL-2 (glabels, from text) · GPL-3+ · UNVERIFIED · UNVERIFIED | Print labels and barcodes for supplies, kits, freezer, medicine stock |
| Tasks and time | taskwarrior (2.6.2) · timewarrior (1.7.1) | 2.95 · 1.17 | MIT · UNVERIFIED | Engines the Work app could use for CLI and agent tasks |
| Blind user, no screen | fenrir (2025.0.2.26) · yasr (0.6.9) | 2.59 · 0.13 | LGPL-3 · UNVERIFIED | **Console screen readers**: a headless box or rescue shell can speak. The Access kit only has orca, which is for the graphical desktop |
| Blind user | daisy-player (13.0) · console-braille (1.11) · python3-brlapi · ibus-braille | 0.43 · 1.14 · 0.41 · 0.45 | GPL-2+ · UNVERIFIED | Talking books (DAISY), braille on the console, braille from Python and input |
| Speech-impaired user | kmouth (25.04) | 4.27 | GPL-2+ | Type-and-say (AAC: a device that speaks for someone) on espeak-ng we already ship |
| Radio operator | voacapl (0.7.6) + pythonprop (0.30.1) | 0.79 (+7.76 data) · 1.62 | "special" (US government) plus CC0 · GPL-2+ | Offline HF propagation forecast: which band reaches which town now. Key for grid-down radio. `special` needs review |
| Radio operator | tucnak (4.67) | 6.65 | GPL-2 | VHF/UHF logging |
| Radio operator | cwcp (3.6.1) · xdemorse (3.6.7) · morse2ascii | 0.21 · 0.17 · 0.15 | GPL-2+ (unixcw) · UNVERIFIED | Morse training and decoding: the last-resort mode |
| Farmer | python3-pywws (24.8.0) · te923con (0.6.1) | 0.70 · 0.03 | UNVERIFIED | Read a backyard weather station into the Weather Data kit |
| Child | basic256 (2.0.99.10) · qlogo (0.961) · ucblogo | 2.20 · 1.20 · 2.74 | GPL-2+ · UNVERIFIED | First programming for kids; Learn kit has games and typing but no coding |
| Child / family | task-junior-desktop-blend (0.10) · gnome-chess · gnuchess (6.2.9) · ksudoku | 0.01 · 3.18 · 0.73 · 3.91 | UNVERIFIED | Debian Junior blend (a ready list for children) and offline board games |
| Musician | lingot (1.1.1) · lilypond (2.24.4) | 0.50 · 15.75 | GPL-2+ · UNVERIFIED | Instrument tuner; sheet music |
| Media library | whipper (0.10.0) · abcde (2.9.3) · picard (2.13.3) · beets (2.2.0) · handbrake (1.9.2) | 1.17 · 0.33 · 9.99 · 1.65 · 5.46 | GPL-3+ · GPL-2+ or Artistic · GPL-2+ · UNVERIFIED · GPL-2+ | Turn CDs and DVDs into the box's library. handbrake encodes H.264/H.265: patent flag, as for ffmpeg |
| News offline | newsboat (2.36) | 9.13 | MIT | RSS reader that saves articles for later. Calls/Mail audits never cover feeds |
| Rescue | memtest86+ (7.20) | 12.46 | GPL-2 | Boot-time RAM test. The Rescue kit has `memtester`, which runs inside Linux and misses bad RAM under the kernel. Secure Boot signing status UNVERIFIED |
| Rescue | rear (2.7) | 3.48 | GPL-3+ | Bare-metal recovery, for comparison with whole-box restore (#3.10). Read for its patterns only: RAUC stays |
| Archive | zpaqfranz (62.2) · gtkhash (1.5) | 2.38 · 0.49 | MIT and others · UNVERIFIED | Deduplicated archive with built-in hash checks; checksums with a click |
| Desktop | ddcutil (2.2.0) | 1.38 | GPL-2+ | Change monitor brightness over the cable. Fills the Home audit gap "bar lacks brightness" |
| Words | artha (1.0.5) · mythes-en-us | 0.19 · 21.01 | GPL-2+ · UNVERIFIED | Offline thesaurus for Notes and Legacy |
| Ham + LoRa (forky) | meshy (26.11.1, GTK MeshCore client) | 2.71 | UNVERIFIED | Debian 14 MeshCore GUI; see (d)5 |

Counted: **27 rows covering 50 packages**, all `main`, none named in any area file.

## (b) kits.json spot check (30 packages deep; all 622 automatically)

Automatic pass on all 622: 612 resolve in trixie and are `main`, with descriptions that match their kit; the 10 backports names resolve once the suffix is removed. The kit sizes add up. Deep pass (description and copyright file read): mosquitto, ghostscript, prusa-slicer, cura-engine, mnemosyne, orthanc, tesseract, prosody, rclone, osmium-tool, satdump, yggdrasil, i2pd, python3-meshtastic, mergerfs, snapraid, valkey, starship, atuin, kitty, oscar, cronometer, nwipe, pat, rtklib, tilemaker, tippecanoe, open3d, mujoco, clamav. **All 30 licence claims matched** (for example, slic3r-prusa main stanza AGPL-3, cura-engine AGPL-3+, clamav GPL-2, tilemaker FTWPL, orthanc GPL-3+). Errors found:

| # | Kit | Error | Fix |
|---|---|---|---|
| 1 | power-desktop | 10 names are written as `"hyprland (trixie-backports)"` and so on. They are not package names, and the resolver in task 1.6 fails on them | Plain name plus a `suite: trixie-backports` field |
| 2 | sky-astronomy | `gnome-weather` fetches forecasts online. Its own area file says "useless offline" | Remove |
| 3 | weather-data | `metar` = "utility to download/decode METAR reports": needs the internet | Mark "needs internet" or remove |
| 4 | power-energy | `python3-forecast-solar` asks a web API; `python3-aiosolaredge` is likely a cloud API (UNVERIFIED) | Mark "needs internet" |
| 5 | laptop-tablet | `xinput-calibrator` is "for X.Org"; our desktop is labwc on Wayland | Remove; use libinput calibration |
| 6 | laptop-tablet | `geoclue-2.0` locates by network services; offline it only works with GPS (UNVERIFIED config) | Pin to gpsd-only, or mark |
| 7 | access-input / laptop-tablet | `kmag`, `magnus` (X11 magnifiers) and `onboard` (X11 keyboard) on Wayland are UNVERIFIED; `wvkbd` already covers the on-screen keyboard | Test on labwc before shipping |
| 8 | 6 kits | Already in the image through dependencies, yet counted in kit size: libtesseract5, libmodbus5, libcodec2-1.2, ghostscript, gnupg, libwacom-common, libraw23t64 (dependency walk, first alternative) | Move them to `already_in_image` |
| 9 | robotics kits | "Catalog only" lives only in the `name` string. No machine field exists, so a Software screen would list them | Add `"status": "parked"` |
| 10 | ai-local-core, ai-workbench | `python3-openai` and `debgpt` are cloud-LLM clients (fine under founder call 8). The offline behaviour of `python3-tiktoken`, which may download its token tables on first use, is UNVERIFIED | Label "cloud key"; test tiktoken offline |

## (c) Master-plan claims without evidence

1. "Our image ships about 218 named Debian packages": the index's direct list has **200** (best effort, `OURS-NOTES.txt`). No source for 218.
2. "None of the 109 packages is in the image today": true for the direct list only. **7 are already pulled in as dependencies** (gstreamer1.0-plugins-base, gstreamer1.0-plugins-good, libgphoto2-6t64, libheif1, libvulkan1, lsof, ocl-icd-libopencl1), so the 280.04 MB delta is too high.
3. "NVIDIA 550 licence forbids critical applications such as navigation": no citation.
4. "Redis 8 (RSALv2, SSPLv1 or AGPLv3)", "Immich and PhotoPrism are AGPL-3.0", "LibreTranslate AGPL-3.0", "TAK Server GPL-3.0, Java, 8 GiB", "Matrix (AGPL)": none is cited in the plan.
5. "firmware-sof-signed: sound on most 2019+ Intel laptops"; "firmware-mediatek: many 2022+ mini PCs": no hardware source.
6. "Each byte travels with each full update": RAUC can do adaptive or delta updates. UNVERIFIED for our channel.
7. "Founder calls of 2026-12-07, items 2, 5, 7, 8" are the basis for whole sections, but none is recorded in `docs/DECISIONS.md`.
8. "Rebuild Debian 14's llama.cpp on trixie with backports libggml1": verified that the versions exist (llama.cpp 1:1.1.0, whisper.cpp 1.9.6 in forky; libggml1 1.1.1~bpo13 in backports). That the **build dependencies** resolve on trixie is UNVERIFIED.
9. "MeshCore: Debian 14 only → own small MIT client": forky has `python3-meshcore` 2.3.19 (MIT and GPL-2+ files) and `meshcore-cli` 1.5.7. The plan does not weigh rebuilding them.
10. Section 4 says "All 52 kits are Debian 13 `main` only" while Power Desktop needs trixie-backports. That contradicts itself (the backports note in the same section is buried).

## (d) Contradictions with founder decisions

| # | Decision | What contradicts it | Severity |
|---|---|---|---|
| 1 | **D-041**: "Omarchy-style tiling … rejected"; "no new tiling window manager" | Power Desktop kit: sway and Hyprland (Omarchy's compositor) plus quickshell, picked at the greeter | High. Drop it, or take it to Zeus as a new decision |
| 2 | **D-035**: AGPL engines allowed unmodified in their own container | Task 1.7 "refuse AGPL". It would also fail **today's image**: ghostscript is AGPL-3+ (copyright main stanza) and is a hard dependency of `cups` and `cups-filters`. 4 kits hold AGPL packages | High. Gate AGPL as "review/notice", not "deny" |
| 3 | **D-035**: GPL/AGPL engines run "in their own container" | Kits deliver app engines as host sysext packs: motion (Cameras 3.6), orthanc (GPL-3+), prusa-slicer. Question 12 proposes re-wording D-035, which reopens a founder decision | Medium. Zeus decides; no PR should rely on it first |
| 4 | **Sovereign rule** (works offline, no outside account) | gnome-weather, metar, forecast-solar, geoclue, cloud LLM clients are listed without a "needs internet" label | Medium |
| 5 | **Debian-native first** | "Own small MIT MeshCore client" (D-024 path) while Debian 14 ships python3-meshcore and meshcore-cli, the same rebuild route the plan uses for llama.cpp | Medium. Compare before building our own |
| 6 | **k3s locked** for apps | Containers kit adds podman and libvirt "outside k3s": a second app runtime the Market and gateway do not see. D-014 approved VMs, not a parallel container runtime | Medium. Keep it as a lab tool behind approval |
| 7 | **D-044**: one mesh engine (Headscale + own client) | Private Network kit adds Yggdrasil and I2P overlay meshes; base adds babeld/batctl | Low. Label them as radio or lab meshes, not the product mesh |
| 8 | **D-014**: Tor "as an optional app" | Tor shipped as a host tool pack | Low |
| 9 | Robotics build parked | Kits are catalogue-only as asked, but nothing machine-readable enforces it (b)9 | Low |

RAUC and the read-only image: no contradiction found. Every add-on path is sysext, Flatpak or container.
