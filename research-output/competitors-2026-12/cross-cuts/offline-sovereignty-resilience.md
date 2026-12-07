<!-- SPDX-License-Identifier: Apache-2.0 -->
# Cross-cut: offline, sovereignty and "doomsday-ready"

**Read on:** 2026-12-07. **Built from:** the 14 fact-checked group files in `../groups/`, plus three primary pages re-read today (listed in "Sources re-read"). **Repo state checked:** `docs/leap/STATUS.md` (generated 2026-11-21, so stale), `docs/DECISIONS.md`, `docs/design/SOVEREIGNTY.md` (audit of 2026-11-26), `apps/`, `internal/`. **Locked decisions respected:** D-001, D-007, D-019, D-024, D-032, D-036, D-044. Nothing is reopened; conflicts are flagged.

Terms (first use): **Sovereign** = the owner can run, keep, change and move everything, with no closed part someone else can take away. **Air-gapped** = never connected to the internet. **Phone home** = software that contacts its maker without being asked. **Trust root** = the top signing key a machine uses to decide whether an update is genuine. **TUF** = the signed-update scheme our updater uses. **LoRa** = long-range, low-speed radio for short texts and positions. **CoT** = the small message format TAK uses for dots on the map.

---

## 1. The answer first

1. **Nobody else ships the whole stack.** In 14 groups (about 150 products) we found no product that combines a full operating system, offline AI, an offline map, mesh/radio/TAK and a human-approval gate for AI. Every competitor has one or two slices. This is a finding from the group files, not proof that no such product exists; a private or very new one could have been missed.
2. **But each slice has a strong free rival, and the glue is the only part that is truly ours.** Offline library plus map plus local AI: Project NOMAD (Apache-2.0, about 45k stars). Mesh radio: MeshCore and Meshtastic. Tactical map: TAK and OpenTAKServer. Local AI: Ollama. Safe A/B updates: Home Assistant OS, umbrelOS, ZimaOS. A determined team can assemble 80 percent of OneMind from these today.
3. **Our "doomsday-ready" position is real but thin, and part of it is a promise, not a fact yet.** Works today in the repo: no-account first boot, offline install bundle, own mesh (Headscale), owner-held backups with a printed kit, an AI approval gate, an offline-maps app and an Ollama app in the Market, a CoT package in the Go code. Not yet true: a signed release exists (the key ceremony is pending), the owner can replace our update keys (our own audit S1), the TAK bridge and map twin are finished, and app images can be installed with no internet (audit S5).
4. **On sovereignty, the real field is small.** Only StartOS (keys the owner picks, strongest offline posture in its group), Debian-family tools (Proxmox, FreedomBox, YunoHost), TAK/OpenTAKServer, the radio projects and the privacy phones (GrapheneOS and similar) honestly pass "offline, no account". The big platforms, Olares, Synology/QNAP remote features, RHEL/SUSE updates and Ubuntu Pro do not.
5. **Nobody lets the owner replace the update-signing keys by default, including us.** This is an open lane. We have a design (D-019 sovereign mode) but it is not built.
6. **Who could copy us fastest:** Canonical (Ubuntu Core 26 + inference snaps + Landscape), then Omarchy (money and agent focus), then NOMAD growing an image and an approval gate. The copy cost for each is a year or more; a gate of ours that is merely "built" is not a moat until it is proven and audited.

---

## 2. Comparison across camps

Legend: **Y** = yes (source in group file), **P** = partly, **N** = no, **?** = UNVERIFIED. "Keys" = can the owner hold or replace the OS-update signing key.

| Camp (examples) | Works offline from first boot | Needs account / cloud | Phones home | Owner holds keys | Export everything | Field kit (mesh / radio / maps / TAK) | Offline AI | Approval gate for AI |
|---|---|---|---|---|---|---|---|---|
| **OneMind OS (today, per repo)** | P: wizard and install bundle are local; app images still pulled from registries (S5) | N (optional only: iPhone push needs Apple) | N by rule, no telemetry (SOVEREIGNTY.md) | P: backup keys yes; update trust root no (S1) | Y by rule D-036; per-app tests | P: offline-maps and Kiwix apps, MeshCore planned, CoT package, TAK bridge unfinished | P: Ollama app, assistant | Y (gateway), password-only for now (D-045) |
| Ubuntu / Canonical (Desktop, Core, Pro) | Y for the OS; Core points at Snap Store | Pro needs a Canonical token; store is Canonical-run | Insights opt-in | N | N/A | N | AI "announced more than shipped" | N |
| Ubuntu-based desktops (Pop, Mint, Zorin) | Y (some ?) | N | ? | N | N/A | N | N | N |
| Arch / Omarchy | P: installers want a network or mirror | N for OS; agent vendors need theirs | ? | You hold your own keys, but nothing is signed for you | N/A | N | Y (local models) | N |
| Fedora / Atomic / Universal Blue | Y | N | ? | N (project holds keys) | N/A | N | Bluefin: local-model tooling | N |
| Enterprise (RHEL, SUSE, Oracle) | Y once installed | Subscription registration for updates | Opt-in details ? | RHEL sealed images: customer-held | N/A | N | RHEL AI (paid) | N |
| Edge / immutable (Talos, Flatcar, Kairos, Core) | Y | Omni, ZEDEDA, Rancher: commercial or cloud | ? | Cluster owner holds node keys (Talos) | N/A | N | N | N |
| Home-server OS (umbrelOS, StartOS, ZimaOS, CasaOS) | Y mostly | Olares: Olares ID via phone app (internet need ?); ZimaOS: none | ? | **StartOS: owner picks keys**; umbrelOS: Umbrel's keys | Y (open apps) | N | umbrelOS MCP door, Olares AI | UNVERIFIED everywhere |
| Olares | P: marketed offline; activation runs through the LarePass phone app | Olares ID | ? | N | P | N | Y | N |
| NAS / virtualization (TrueNAS, Proxmox, Synology) | Y | Synology/QNAP accounts for remote; Unraid paid key (check ?) | ? | N (Proxmox: nothing to hold) | Y (open file systems) | N | N | N |
| Smart home (Home Assistant, openHAB, Homey) | Y; HA says it keeps working "even when the internet is down" | Cloud optional (HA Link paid) | ? | N (HAOS key sits in CI) | Y | N | HA: local voice + Ollama | N |
| Big platforms (Windows, Apple, Google, Amazon, Samsung) | P to N | **Y: account forced or pushed** | Y (extensive) | N | N | N | On-device models exist | N |
| Privacy / mobile (GrapheneOS, Tails, Qubes, postmarketOS) | Y | N | N | P (project signs updates) | N/A | N | N | N |
| AI boxes (NVIDIA DGX/Jetson, Tiiny, Ollama, Open WebUI) | Y after model download | NVIDIA dev account for downloads | AnythingLLM still contacts a CDN | N (vendor keys) | N/A | N | **Y: their core** | N |
| Off-grid and tactical (NOMAD, Kiwix, PrepperDisk, Meshtastic, MeshCore, Reticulum, TAK, OpenTAKServer) | **Y: their whole point** | N (TAK download via tak.gov account ?; Garmin/Starlink need accounts) | N | Owner holds TAK certs; radios use owner channel keys | Y (open formats, ZIM) | **Y** | NOMAD only | N |
| Robotics (ROS 2, PX4, ArduPilot; Viam, Formant, Isaac) | ROS/PX4/ArduPilot Y; fleet clouds N | Viam, Formant, InOrbit: account/cloud | Isaac needs NVIDIA host | N | N/A | N | N | N |

Reading the table: the only rows with a full "offline + no account + field kit" profile are the off-grid camp, and none of them is an operating system. The only rows with an AI approval gate are us.

---

## 3. Recurring patterns

Each pattern lists who shows it and where the evidence sits (group file, then its primary source).

1. **"Offline" usually means "offline after you download".** NOMAD: "designed for offline usage", internet only for install and optional downloads ([README](https://raw.githubusercontent.com/Crosstalk-Solutions/project-nomad/main/README.md), 2026-12-07). Ollama, LM Studio, Open WebUI, AnythingLLM (still contacts a CDN) ([ai-native-boxes](../groups/ai-native-boxes.md)). Kiwix and PrepperDisk ship content pre-loaded. Few verify true first-boot with zero network.
2. **The account is hidden in activation or remote access.** Olares: the LarePass phone app drives activation ([Olares docs](https://www.olares.com/docs/one/known-issues), 2026-12-07; whether the internet is required is UNVERIFIED, the page is silent). Synology QuickConnect, QNAP myQNAP, Garmin, Starlink, iPhone push. Windows removed the local-account shortcuts ([The Register](https://www.theregister.com/2025/10/07/windows_11_local_account_loophole/), via [big-platforms](../groups/big-platforms.md)). Pattern: the OS runs offline, but the "nice" feature is account-gated.
3. **Update keys belong to the maker, even in "open" projects.** umbrelOS (Umbrel's keys), Home Assistant (key in CI secrets per our teardown), Fedora, Canonical, Debian archive keys ([home-server-os](../groups/home-server-os.md), [smart-home-and-iot](../groups/smart-home-and-iot.md)). Exceptions: StartOS lets the owner choose which registries and keys to trust; RHEL sealed images and Talos node keys are customer-held ([enterprise-linux](../groups/enterprise-linux.md), [edge-and-immutable](../groups/edge-and-immutable.md)).
4. **Open licence, closed business gate.** Umbrel's PolyForm Noncommercial (needs a licence to sell hardware), Talos Omni under BSL 1.1, Cosmos (Commons Clause), Reticulum's licence that bans AI training and harmful systems ([home-server-os](../groups/home-server-os.md), [edge-and-immutable](../groups/edge-and-immutable.md), [offgrid-and-tactical](../groups/offgrid-and-tactical.md) 1.8). Owners can read the code but may not rely on the right to use it forever.
5. **Preparedness is sold as content plus hardware, not as an OS.** PrepperDisk USD 169 to 297 and "more than 8,100 households" (vendor claim); Kiwix hotspots CHF 280 to 330; Beartooth USD 2,498 per pair; goTenna by quote ([offgrid-and-tactical](../groups/offgrid-and-tactical.md)). People pay for "works with no account, no monthly fee". A printed promise of that kind is itself a selling point.
6. **No security on the "doomsday" tools.** NOMAD ships with no login; OpenTAKServer has an open permission bug (#460); Frigate had an unauthenticated admin-creation bug fixed in 0.18.4 ([offgrid-and-tactical](../groups/offgrid-and-tactical.md), [smart-home-and-iot](../groups/smart-home-and-iot.md)). Field tools favour ease over safety. Our approval gate and box CA are the contrast.
7. **TAK is becoming open.** The server and Android client are on GitHub under GPL-3 and independent servers are growing (OpenTAKServer 1.8.4 on 2026-12-02; FreeTAKServer stalled since 2024-10-29) ([offgrid-and-tactical](../groups/offgrid-and-tactical.md)). Radios plug in as TAK plugins (goTenna, Beartooth, Meshtastic). The field standard is TAK, and the radio is a plugin to it.
8. **Mesh radio is moving from flooding to roles.** Meshtastic floods (hop limit 3, ceiling 7); MeshCore uses repeaters and companions, MIT licence, 4.2k stars ([offgrid-and-tactical](../groups/offgrid-and-tactical.md)). Our D-024 already picks MeshCore.
9. **Image-based A/B updates are becoming normal, but the health gate is shallow.** HAOS, umbrelOS (Rugix), ZimaOS, Ubuntu Core, Talos, Flatcar, Red Hat image mode and SUSE 16.1 all do it; TrueNAS and Unraid roll back by hand; Proxmox has none ([nas-and-virtualization](../groups/nas-and-virtualization.md), [enterprise-linux](../groups/enterprise-linux.md)). Resilience in a blackout means an update that cannot brick the box, and this is our best provable edge.
10. **Hardware got expensive in 2026.** DGX Spark USD 3,999 to 4,699; Framework Desktop 128 GB about USD 3,449 ([ai-native-boxes](../groups/ai-native-boxes.md)). "Runs on the old PC in the closet" is a stronger story than a year ago, and "Debian 13 plus conservative kernel" must be paired with a newer-kernel option for new hardware ([ubuntu-based-desktops](../groups/ubuntu-based-desktops.md)).
11. **The Ubuntu camp's advantage is modern hardware, and it is eroding on trust.** TUXEDO OS is leaving Ubuntu for Debian Testing citing stale LTS software, Snap pressure and Canonical's AI roadmap ([Linuxiac, 2026-07-07](https://linuxiac.com/tuxedo-os-leaves-ubuntu-behind-for-a-debian-testing-base/)). Canonical's AI plan ships as removable snaps, local-first, "no global kill switch" ([Tom's Hardware](https://www.tomshardware.com/software/operating-systems/ubuntus-ai-roadmap-revealed-universal-ai-kill-switch-and-forced-ai-integration-are-not-part-of-the-plan-cloud-tracking-local-inference-and-agentic-system-tools-take-center-stage)). Ubuntu Core defaults to the Canonical-run Snap Store ([edge-and-immutable](../groups/edge-and-immutable.md)).
12. **Robotics assumes Ubuntu and an account.** ROS 2 Tier 1 is Ubuntu 26.04; Debian Trixie is Tier 3; Viam works from a 60-day cached config but needs an account; Formant and InOrbit are cloud-first ([robotics-and-drones](../groups/robotics-and-drones.md)). Parked per founder (no robotics until we have a robot).

---

## 4. What this means for OneMind

Status words come from the repo as read on 2026-12-07. STATUS.md is dated 2026-11-21 and is not a full audit; where a thing is not in STATUS.md I checked `apps/` and `internal/` and say so.

### Take (copy the pattern, not the code)

| Pattern | Who | Repo today | Concrete next step |
|---|---|---|---|
| Owner picks which registries and signing keys to trust | StartOS | Audit S1/S3/S4: only OneMind keys; no owner catalog; sovereign mode planned (D-019) | Build the **owner trust root** (owner adds their own TUF root and RAUC keyring) as one PR right after the key ceremony. This turns our weakest sovereignty claim into the one nobody else can make. |
| Cached catalog browsing offline | StartOS rc.5 | Market exists; offline app bundle and registry mirror missing (S5) | Ship an **offline app bundle** and an on-box image mirror; browse the Market from the last sync. Ties to CORE-UPDATE-7 (USB/LAN mirror, `todo` in STATUS.md). |
| UPS-aware graceful shutdown with `nut` | StartOS | Not found in repo (UNVERIFIED by search of `internal/`) | Debian-native first: wire the `nut` package; show battery state in the dashboard. Cheap and on-message for blackouts. |
| Content bundles by purpose and size | Kiwix, PrepperDisk | Kiwix and offline-maps apps exist | A "Prepared" kit: Kiwix preppers set plus a regional PMTiles file plus a small open model, with sizes shown up front and one install. |
| One-line tactical server on a Pi | OpenTAKServer | `internal/cot` exists; TAK bridge #1260 "needs real work" | Finish the bridge to a demonstrable minimum: OneMind dots appear in iTAK/ATAK over the owner's own box, no account. Offer TAK Server/TAKX as optional apps (D-032). |
| Role-based radio nodes (companion, repeater, room) | MeshCore | D-024: MeshCore in 1.0, Meshtastic bridge 1.1; two-way proof needs a second radio (#860) | Model nodes by role on the OneMind map; buy the second radio; publish one two-radio field proof. |
| A printed "no account, no fee, no end-of-life date" promise | PrepperDisk | SOVEREIGNTY.md checklist exists but is internal | Publish the checklist as a page on the site with a status per item, honest about S1 to S12. |
| Publish watts and runtime per image | PrepperDisk | Not found | Add measured idle watts and battery runtime for each box image to its page after the next hardware test. |
| Hardware attestation for phones | GrapheneOS | Founder call 2026-12-04: remember phone only with solid biometric proof | Keep as designed; do not widen. |

### Adapt (change it to fit us)

| Pattern | Who | Our change | Next step |
|---|---|---|---|
| Local AI as a family of apps | NOMAD, Ollama, Open WebUI, Bluefin | We do not out-build Ollama; we gate it. The model is a Market app, the gateway decides what the AI may do. | Make "a model on the box" a first-class kit, default to Apache/MIT models (audit S11), and prove the AI cannot act without approval in a lab test the site can show. |
| Fleet-grade staged rollouts, audit logs | Mender, Talos, RHEL | Home-sized: one box, a few nodes, the health gate | Keep the A/B health gate as the headline; add "staged to my second box first" later. |
| Sealed images / customer-held keys | RHEL 10.3 sealed images, Fedora bootc | Same goal through signed UKIs and RAUC (D-019, D-043) | After the ceremony, publish a one-page proof of what a box verifies at boot, in plain words. |
| Sovereign phone (GrapheneOS) | privacy camp | Our phone app runs inside Android/iOS and must tolerate developer-identity checks coming in 2027 ([developer.android.com](https://developer.android.com/developer-verification), via [privacy-and-mobile](../groups/privacy-and-mobile.md)) | Keep Android sideload path and owner-signed build (`mobile/plugins/withReleaseSigning.js`); plan a store build as the second path. |
| Reticulum-style radio-agnostic transport | Reticulum | Design reference only: its licence bans AI training and harmful systems, so no code and a founder call is needed before any reuse | Write the radio gateway as pluggable links; do not take code. |

### Avoid

| Trap | Who shows it | Why |
|---|---|---|
| An account hidden in activation | Olares (LarePass, Olares ID), Synology, Garmin | Breaks "no outside account". Keep first boot local. iPhone push stays the one honest exception (Apple rule, SOVEREIGNTY.md). |
| Restricted licences on the core | Umbrel PolyForm NC, Talos Omni BSL, Cosmos | Contradicts D-001. Keep Apache-2.0 core and say so in every comparison. |
| No login "for ease" | NOMAD | Not acceptable for a box on a home network; keep the box CA and owner sign-in. |
| Cloud-tied "offline" tools | CloudTAK full ETL on AWS, Isaac Sim asset host, Hermes cloud keys (S11) | Never make a cloud dependency the default path. |
| Claiming "signed" or "owner holds the keys" before it is true | everyone does this | We have no signed release and S1 is open. The doc and site copy must say "planned" until the ceremony and owner trust root land. |
| Beating Home Assistant at device breadth | smart-home group | Not winnable; partner (Frigate is already a Market app). |
| New robotics work | robotics group | Parked until a robot exists (founder, 2026-11-14). |

---

## 5. How defensible is "doomsday-ready", and what would a rival need

**Verdict: defensible as a combination, not as any single feature.** The pieces are free and public, so the moat is the integrated, tested, gated whole plus trust that we keep the promises. That moat is partly built and partly paper.

What a rival would have to copy, and how long it would take them (my estimate, UNVERIFIED as a forecast):

| Layer | Hardest part to copy | Who is closest | Rough effort |
|---|---|---|---|
| Signed A/B image with health-gated rollback | Years of boot and rollback testing on real hardware | HAOS, umbrelOS, Ubuntu Core, Talos | Already done by several; not a moat alone |
| Owner-held update keys plus sovereign Secure Boot | Design and ceremony discipline, plus support when the owner loses a key | StartOS (partly), RHEL sealed images | Months for a motivated team; we have not shipped it either |
| Human-approval gateway for all AI actions (D-027, D-028, D-029) | Making it deep (every action, ledger, standing limits) rather than a prompt box | None found; umbrelOS/StartOS MCP approval behaviour UNVERIFIED | Months to a year; needs a security-minded culture |
| Offline library + map + local AI on the box | Packaging, sizes, updates of content | NOMAD (closest), PrepperDisk, IIAB | Weeks to months for NOMAD to add an image and A/B |
| Mesh + radio + TAK in the same product | Interop testing with real radios and TAK clients | OpenTAKServer + Meshtastic/MeshCore users glue it by hand | Months; radios and field time are the bottleneck |
| Own mesh with no vendor servers (D-044) | Hardened client build plus CI proof of no outbound calls | Few | Months |
| Trust and support | Years | Canonical, Red Hat | Not copyable quickly |

**What a competitor would do in practice.** Canonical adds an offline kit to Ubuntu Core (it already has a store, fleet tool, local-AI snaps and 15-year support), but it would keep the Canonical account and store, which is exactly the thing sovereign buyers refuse. Omarchy has the money and agent focus but is a rolling release with script updates and no gate. NOMAD could add an image and a login in a few releases and already has 45k stars. A TAK-first team would use OpenTAKServer on a Pi and never need us.

**So the claim to make is narrow and checkable:** "the one box that boots with no account, keeps working with the internet gone, lets the AI do nothing without your yes, and lets you hold the keys and take everything with you." Each clause has to be proven in a lab test and published, because rivals can match any single clause.

---

## 6. The five biggest risks to us on this axis

1. **We claim keys and signing we do not have yet.** No signed release exists, the owner cannot replace update keys (S1), and updates, catalog and desktop updater are hosted only on GitHub Releases (S2). One public loss of the root keys or a GitHub outage would stop updates on every box. *Mitigation:* run the YubiKey ceremony (D-031), build the owner trust root, add a second host and a mirrors list, and keep marketing at "planned" until then.
2. **"Doomsday-ready" fails at the first real offline install.** App images come from Docker Hub and GHCR (153 references, S5), the Ollama example pulls a Llama model (S11), and domain checks default to 1.1.1.1 (S10). *Mitigation:* an offline app bundle, an on-box mirror, models in the bundle, a "pull the network cable" lab test on the next CI train, and publish the result.
3. **The field half is unfinished and the TAK world moves without us.** TAK bridge #1260, Sync #1299, map twin and placing your box on the map are not built (founder notes); the mesh proof needs a second radio. OpenTAKServer ships weekly. *Mitigation:* a thin demonstrable slice first (a dot in iTAK, a message over two MeshCore radios), then widen.
4. **A free integrated rival closes the gap.** NOMAD (Apache-2.0, 45k stars) already gives library, maps and local AI; Canonical, Omarchy and Home Assistant are all adding local AI. If NOMAD adds an image, a login and A/B updates, our visible difference shrinks to the approval gate. *Mitigation:* make the gate and the owner-key story undeniable and demonstrable, and consider whether an NOMAD-style content kit should simply be a Market bundle of our own.
5. **Third-party rules and licences we cannot control.** Apple's APNs for iPhone push, Android developer-identity checks (global 2027), NVIDIA closed drivers (S8), closed firmware in the default image (S7), GPL radio and TAK code that must stay in separate repos (D-001, D-024, D-032), and Reticulum's licence that bans AI training. *Mitigation:* keep Android and web as the full-featured paths, keep `FIRMWARE=no` visible, keep GPL pieces as optional apps, and write each exception on the public sovereignty page rather than hide it.

---

## 7. Open questions for Zeus (not decisions we are making)

- Should the public promise be written as the SOVEREIGNTY.md checklist with live status per item? (Recommended; it needs no new decision, but it exposes S1 to S12.)
- Is a NOMAD-style offline content kit a first-class OneMind kit (our own bundle of Kiwix + PMTiles + model), or left to the Market? This touches D-041 (Spaces and kits); not reopened here.
- Reticulum's licence: confirm patterns-only, no code (it conflicts with D-001's open-licence intent for anything we ship).

## Sources re-read on 2026-12-07 (primary)

- Project NOMAD README: https://raw.githubusercontent.com/Crosstalk-Solutions/project-nomad/main/README.md (offline, no authentication, opt-in updates, Ollama, ProtoMaps, no mesh mentioned).
- Olares One known issues: https://www.olares.com/docs/one/known-issues (LarePass in activation; internet requirement not stated, UNVERIFIED).
- Home Assistant install page: https://www.home-assistant.io/installation/ ("your smart home keeps working even when the internet is down"; says nothing on accounts, so "no account" is UNVERIFIED from this page).
- All other facts come from the 14 group files in `../groups/` (already fact-checked, each with its own primary links and read dates) and from our repo files named above.

## Evidence gaps (UNVERIFIED, do not use in marketing yet)

- Whether Olares activation needs internet; whether umbrelOS or Unraid need an account or internet check at boot.
- Whether StartOS, umbrelOS or Olares gate AI actions behind human approval.
- Telemetry behaviour for most distros (group files say UNVERIFIED).
- Whether tak.gov still requires an account for official TAK builds.
- Whether any private or very new product combines all five of our layers.
