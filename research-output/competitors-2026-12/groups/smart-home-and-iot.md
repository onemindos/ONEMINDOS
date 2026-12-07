<!-- SPDX-License-Identifier: Apache-2.0 -->
# Competitor group: smart home and IoT platforms

**Date read:** 2026-12-07 (every web page below was read on this date unless noted). **Author note:** written for Zeus (founder). Earlier work this deepens: `research-output/02-competitors/home-assistant-os.md` (code teardown, 2026-11) and `balenaos.md` (2026-11-11). Locked decisions in `docs/DECISIONS.md` are not reopened.

## The answer first

- **Home Assistant is the real rival** in this group. It is open source (Apache-2.0), has about 92.8k GitHub stars, ships a read-only A/B OS (HAOS), sells a $199 box (Green), runs apps, and now has local voice and local-LLM support. Everyone else here is either narrower (openHAB, Hubitat, Homey), locked to one phone maker (Apple, Google, Samsung), a single app (Frigate), or aimed at companies building products (balena, Torizon, Foundries).
- **Frigate** (camera AI) matters in a different way: we already ship it as a Market app (`apps/frigate`), so it is a partner more than a rival.
- **Our edge** is a stricter safety model (AI cannot act without a human OK, a health check before an update is declared good, scan gate for apps) and being a general home/field box, not only a smart-home hub. **Their edge** is device breadth, years of real users, and polish. We must not claim to beat Home Assistant at device support.
- **Terms.** *Smart home hub* = a small computer that talks to lights, locks and sensors. *Local-first* = it keeps working with the internet cut. *Matter* = a shared industry standard so devices from different makers work together. *Zigbee / Z-Wave / Thread* = low-power radio languages used by sensors and switches. *OTA* = over-the-air update. *Yocto* = a toolkit that builds a custom Linux from source.

## Comparison table

| Competitor | Base | Update model | Price | Licence | Local-first | Shipped AI today | Apps | Stars / size signal | Latest (read 2026-12-07) | Threat 0-5 |
|---|---|---|---|---|---|---|---|---|---|---|
| Home Assistant OS | Buildroot Linux + Docker | RAUC A/B, user-triggered, mark-good at Supervisor start | Free; Green $199; Link $6.50/mo | Apache-2.0 | Yes, cloud optional | Assist voice (local or Link), Ollama local LLM, MCP server | "Apps" (ex add-ons) + HACS marketplace | Core 92.8k stars | HA 2026.12 (2026-12-02); HAOS 18.5 (Nov 6) | 4.5 |
| openHAB | Java app; openHABian (Debian-based Pi image) | Package/apt upgrades | Free | EPL-2.0 (core) | Yes | None found (UNVERIFIED for voice add-ons) | ~429 bindings (my count of the sidebar) | core 1.2k stars | 5.2.5 (Nov 18) | 1.5 |
| Hubitat Elevation | Proprietary firmware on own hub | Vendor firmware push | $59.95 refurb to $224.95 | Proprietary (UNVERIFIED, no licence page read) | Yes, on-hub rules | None found | Community Groovy apps/drivers | Forum active, size UNVERIFIED | C-8 Pro platform 2.5.0.159 seen in forum | 1 |
| Homey Pro | Proprietary on own hub | Vendor | $449; Cloud from $2.99/mo | Proprietary (UNVERIFIED) | Yes ("processes everything locally") | None on product page | Homey App Store (count not stated) | UNVERIFIED | n/a | 1 |
| SmartThings | Samsung cloud + hub | Vendor firmware (hub 0.63.7 rolling out from 2026-11-30) | App free; hub prices UNVERIFIED | Proprietary | Partial; users report cloud dependence | UNVERIFIED | Partner "Works with" ecosystem | UNVERIFIED | Hub fw 0.63.7 (status page, read 2026-12-07) | 1.5 |
| Apple Home (HomeView) | Apple OS | Apple | $299 hub (not in EU) | Proprietary | Home hub local, Siri AI in beta | Siri AI (beta) | HomeKit/Matter accessories | n/a | HomeView on sale 2026-11-13 | 1.5 |
| Google Home | Google cloud + Nest devices | Google | Free basics; Premium $10 or $20/mo | Proprietary | Basics free; Gemini needs Premium | Gemini for Home | Matter + Works with Google | n/a | Premium launched 2025-10-01 | 1.5 |
| Frigate NVR | Docker app (Debian-based image recommended) | App releases | Free; Frigate+ $50/yr | MIT (code); name is trademark | Yes, fully local | Object detection; GenAI review summaries (v0.17.0), multi-provider GenAI, chat agent, semantic search (v0.18.0) | Integrates with HA, MQTT | 38.3k stars | v0.18.4 (Dec 6) | 2.5 |
| balenaOS / balenaCloud | Yocto | Container-image OS update via cloud | Free 10 devices; $159 to $1,439/mo | Apache-2.0 (OS); openBalena AGPL | Needs balenaCloud for fleet features | None | Docker containers | meta-balena 989 stars | meta-balena v9.3.3 (Dec 5) | 2 |
| Torizon | Yocto + OSTree | OTA, offline update, recovery | OS free; Cloud free 5 devices, $249/mo for 50 | MIT for the OS Yocto layers; GPL-3.0 for the TorizonCore Builder tool ([github.com/torizon](https://github.com/torizon), read 2026-12-07) | Offline updates from paid tier | None | Containers | UNVERIFIED | n/a | 1 |
| Foundries.io | Linux microPlatform (Yocto) | TUF-secured OTA | Free 10 devices; paid tiers about $1,500 to $15,000/mo (UNVERIFIED, see section 11) | UNVERIFIED | Cloud platform | None found | Docker apps | UNVERIFIED | n/a | 1 |

---

## 1. Home Assistant OS (HAOS) and Home Assistant

- **What it is.** The most popular open-source smart-home brain, plus its own small operating system for running it. Works with "thousands of brands" ([integrations page](https://www.home-assistant.io/integrations/), read 2026-12-07; no exact count published).
- **Who makes it and how they earn.** Owned by the Open Home Foundation (non-profit); Nabu Casa, a commercial partner, sells the paid cloud service and hardware and gives most subscription profit to the foundation ([2026.12 release post](https://www.home-assistant.io/blog/2026/12/02/release-202612/)).
- **Base OS and build.** Buildroot (custom tiny Linux), read-only root, RAUC A/B updates, signed bundles. The update is marked good as soon as the Supervisor starts, before apps run; no Secure Boot, TPM or disk encryption found. All from our own code teardown: `research-output/02-competitors/home-assistant-os.md` (2026-11, pinned to commit fc301f5).
- **Hardware.** Raspberry Pi 4/5 (at least 2 GB RAM), Odroid, any x86-64 PC, VMs ([installation page](https://www.home-assistant.io/installation/)). Green: Rockchip RK3566 4-core Arm, 4 GB RAM, 32 GB eMMC, $199 / EUR 179, 1.7 W idle ([Green page](https://www.home-assistant.io/green/)). Yellow is still supported (same page). No NVIDIA/GPU story in the OS page (UNVERIFIED).
- **Apps and extensibility.** Apps (Docker containers managed by the Supervisor, `config.yaml` manifest, 1-8 security rating, apps are not signed per our teardown). Since 2026.11 the HACS community store is the built-in "Marketplace" (Settings > Marketplace); a separate HACS install is no longer possible, and the notes say Marketplace projects are "not tested, audited, or supported by the Home Assistant project" ([2026.11 notes](https://www.home-assistant.io/blog/2026/11/04/release-202611/), read 2026-12-07).
- **AI.** Shipped: Assist voice with on-device wake words ("Okay Nabu", "Hey Jarvis", "Hey Mycroft"), local speech via Speech-to-Phrase (fixed phrases, low power) or Whisper (needs about an Intel N100 or better) ([Voice PE page](https://www.home-assistant.io/voice-pe/)); local LLM via Ollama with device-control tools, default model `qwen3:4b-instruct`, advice to expose few devices because small models err ([Ollama integration](https://www.home-assistant.io/integrations/ollama/)); an MCP server (admin-only tools, read-only option) ([2026.12 post](https://www.home-assistant.io/blog/2026/12/02/release-202612/)). Labs: "next-generation voice" second wake-word check, still preview. Voice Preview Edition speaker: $69 (Voice PE page). Optional cloud speech runs on Microsoft Azure via Link.
- **Offline and sovereignty.** Works offline; Link (cloud) is optional. Local accounts. Telemetry: UNVERIFIED (not read). Keys: OS signing key sits in the project's CI secrets (our teardown), so the owner does not hold the update key.
- **Security and privacy.** Read-only root, signed OS bundles, AppArmor, 300 s hardware watchdog, backups encrypted (Argon2id) (our teardown). The privileged Supervisor controls Docker. HAOS 18.5 (Nov 6) was a Pi/Yellow kernel security fix ([releases](https://github.com/home-assistant/operating-system/releases)).
- **Customization and community.** 92.8k stars, 39.5k forks on Core ([repo](https://github.com/home-assistant/core)); very large forum; YAML, dashboards, Node-RED, ESPHome.
- **Licence.** Apache-2.0 (Core per repo page; OS per earlier teardown). Same as ours (D-001), so copying code is legally possible, though we copy patterns.
- **Price.** Software free. Link $6.50/mo or $65/yr, 31-day free trial, no card ([Nabu Casa pricing](https://www.nabucasa.com/pricing/)). Renamed from "Cloud" to "Link" in 2026.12.
- **Users love.** Huge device reach, fast release cadence (monthly), local control, active forum.
- **Users complain.** Updates breaking things without warning: ["Stop breaking my sh*t"](https://community.home-assistant.io/t/stop-breaking-my-sh-t/975784), [2026.8 thread](https://community.home-assistant.io/t/2026-8-approachable-by-design/1020028?page=17), [integrations fail after updates](https://community.home-assistant.io/t/multiple-integrations-fail-to-set-up-after-updates/984497). One user wrote that trust in updating "has been hurt".
- **Latest.** HA 2026.12 (2026-12-02), HAOS 18.5 (Nov 6 per releases page; year inferred as 2026 from our teardown).

## 2. openHAB

- **What it is.** An older, Java-based open-source smart-home engine with a rules-first design (Things, Channels, Items). Runs on Pi, Linux, Windows, macOS, Docker ([download page](https://www.openhab.org/download/)).
- **Maker and money.** openHAB Community and openHAB Foundation e.V. (a German non-profit) per site footer ([addons page](https://www.openhab.org/addons/)). Business model: UNVERIFIED (appears donation/sponsor based).
- **Base OS and build.** No own OS. openHABian is an image for Raspberry Pi (flashed with Pi Imager) or an add-on for an existing Debian system; requires Java 21 ([download page](https://www.openhab.org/download/)). Package-based, not read-only, no A/B rollback found. Secure Boot: none stated.
- **Hardware.** Hardware requirements not stated on the page (UNVERIFIED). Sells nothing.
- **Apps.** About 429 bindings by my tally of the sidebar; page states no count. A comparison blog claims about 400-450 vs Home Assistant's 2,600-2,800 (blog, unverified: [joinhomeshift](https://joinhomeshift.com/home-assistant-vs-openhab/)).
- **AI.** None found on the pages read. UNVERIFIED for community voice add-ons (a Voice add-on category exists).
- **Offline and sovereignty.** Local by design; cloud connector optional (UNVERIFIED details).
- **Security and privacy.** Not researched beyond the above (UNVERIFIED).
- **Community.** openhab-core 1.2k stars, 483 forks ([repo](https://github.com/openhab/openhab-core)); a long-running forum.
- **Licence.** EPL-2.0 for core (repo page). EPL is weak copyleft: patterns only.
- **Price.** Free.
- **Love / complain.** Flexible for complex logic, strong privacy. Complaints: steeper learning curve and clunkier UI than Home Assistant ([forum thread](https://community.openhab.org/t/comparison-to-home-assistant/151931?page=2); sources mostly 2023, no fresh 2026 complaints found).
- **Latest.** Stable 5.2.5 (Nov 18, per [releases](https://github.com/openhab/openhab-distro/releases); year inferred); 5.3.0.M6 milestone (Dec 5) is not stable.

## 3. Hubitat Elevation

- **What it is.** A US hub company; a box that runs your rules locally and talks Zigbee, Z-Wave and Matter.
- **Maker and money.** Hubitat Inc., earns from hardware. Subscriptions exist for optional cloud services (forum notices on "subscription login", [Hubitat community](https://community.hubitat.com/c/news/announcements/12)). Pricing of those: UNVERIFIED.
- **Base OS.** Proprietary firmware, closed. Update model: vendor firmware; one thread says "C8 Hub Update Failing every time" (May 2026, [forum list](https://community.hubitat.com/tag/c8)). Secure Boot/signing: UNVERIFIED.
- **Hardware.** C-8 Pro $174.95 sale / $199.95 list: Zigbee + US Z-Wave, Matter 1.5, Wi-Fi + Ethernet, Bluetooth. A Thread variant replaces Zigbee ($224.95). Refurbished C-8 Pro $119.95 sale ($149.95 list), C-8 $88.95 sale ($124.95 list), C-7 $59.95 sale ($89.95 list) ([products page](https://hubitat.com/products)). It only runs on its own hub.
- **Apps.** Community-written Groovy apps and drivers (Hubitat community forum); counts UNVERIFIED.
- **AI.** None found.
- **Offline and sovereignty.** Rules run on the hub, work through internet outages (product page claim). Account needed for the optional cloud features; telemetry UNVERIFIED.
- **Licence.** Proprietary (UNVERIFIED, not read).
- **Price.** See hardware.
- **Love.** Local speed and reliability claims, no required subscription.
- **Complain.** Slowdowns with many devices: [Z-Wave unresponsive until reboot](https://community.hubitat.com/t/c-8-pro-z-wave-network-becomes-unresponsive-until-hub-reboot-ghosts-removed-issue-persists/165089), [low-memory warnings](https://community.hubitat.com/t/c-8-recurring-low-memory-warnings-slow-or-missed-automations/165290), [slow responses](https://community.hubitat.com/t/slow-or-inconsistent-hubitat-responses/165471).
- **Latest.** Platform 2.5.0.159 as quoted in forum threads (date UNVERIFIED).

## 4. Homey (Homey Pro)

- **What it is.** A polished Dutch-made hub (Athom) with a friendly app and many radios.
- **Maker and money.** Athom; sells hardware, plus Homey Cloud from $2.99/mo and Cloud Backups at $10/yr ([Homey Pro page](https://www.homey.app/en-us/homey-pro/)).
- **Base OS.** Proprietary (UNVERIFIED). Update/signing: UNVERIFIED.
- **Hardware.** Homey Pro $449: 1.5 GHz quad-core ARMv8, 4 GB RAM, 8 GB eMMC; Wi-Fi, BLE 5, Matter 1.5, Thread border router, Zigbee 3.0, Z-Wave 700, infrared, 433 MHz. Homey Pro mini $249 (same page). Own hardware only.
- **Apps.** Homey App Store (cloud-served), official and community apps; no count stated.
- **AI.** Not mentioned on the page.
- **Offline.** The page says Homey Pro "runs entirely on-premise" and uses the cloud "only when necessary" (the claim is not made for Pro mini); the cloud is used for remote access, the App Store and voice assistants. Local API keys and port forwarding allowed.
- **Licence / price.** Proprietary (UNVERIFIED) / above.
- **Love / complain.** Not researched in depth. One forum thread compares it to Hubitat ([community](https://community.homey.app/t/homey-pro-comparison-to-hubitat/115889)); content not read (UNVERIFIED).
- **Latest.** UNVERIFIED.

## 5. SmartThings (Samsung)

- **What it is.** Samsung's smart-home platform: phone app, optional hubs (Samsung and Aeotec), cloud linking.
- **Maker and money.** Samsung. Revenue model (selling devices, ecosystem lock-in): UNVERIFIED; I could not read the product pages (smartthings.com/hubs redirects, then returned 404).
- **Base OS.** Proprietary. Hub firmware 0.63.7 was scheduled for Hub v2, v3, both Aeotec hubs and ThingsOne from 2026-11-30, incident closed 2026-12-05 ([status page](https://status.smartthings.com/), read 2026-12-07). An earlier draft quoted 0.60.12 (March 2026); that no longer appears on the page.
- **Hardware, apps, AI, licence, price.** UNVERIFIED (no primary page read). I found no 2026 SmartThings AI announcement in search results.
- **Offline.** Mixed. Users say local routines fail in cloud outages: [Oct 2025 outage thread](https://community.smartthings.com/t/is-smartthings-having-issues-20th-21st-oct-2025/306081); a reply there states the app is "always cloud based". Account required (UNVERIFIED but standard).
- **Complain.** [Zigbee devices offline, March 2026](https://community.smartthings.com/t/zigbee-devices-offline-and-not-being-able-to-onboard-march-2026/308582); [all Z-Wave devices stopped](https://community.smartthings.com/t/all-z-wave-devices-just-stopped-working/307198/11); [hub offline twice in 2 weeks](https://community.smartthings.com/t/hub-offline-twice-in-the-last-2-weeks/309063).
- **Love.** Easy start, big brand reach (UNVERIFIED).

## 6. Apple Home (HomeView hub)

- **What it is.** Apple's HomeKit/Home app, now with its own $299 wall or table hub called HomeView.
- **Maker and money.** Apple; hardware and ecosystem lock-in (inference, not a stated claim).
- **Hardware and price.** $299, tabletop or wall version, announced at the Oct 13 2026 "Welcome Home" event, on sale Nov 13 in the US, UK, Canada, Australia, New Zealand, India, Singapore (one source adds South Africa), not sold in the EU because Siri AI is unavailable there (Apple wording as quoted by search results, checked 2026-12-07) ([Techspot](https://techspot.com/news/114185-apple-finally-enters-smart-home-hub-market-299.html), [Digital Trends](https://digitaltrends.com/home/apples-299-homeview-is-finally-in-stores-with-a-smarter-siri-still-in-beta); search-result summaries, pages not fully read). Some sources say a 7-inch display with camera (sources disagree on details).
- **AI.** Siri AI, still labelled beta at launch (Digital Trends headline). Local versus cloud split: UNVERIFIED.
- **Base OS, signing, apps.** Closed Apple OS; apps = HomeKit and Matter accessories; details UNVERIFIED.
- **Offline / privacy.** Requires an Apple account; marketed on privacy; no independent check done (UNVERIFIED).
- **Licence.** Proprietary. **Complaints.** Siri delay history: reportedly delayed from 2025 to 2026 ([MacRumors](https://www.macrumors.com/2026/03/09/apple-smart-home-hub-september/)); $250M settlement over delayed Siri AI mentioned on MacRumors sidebar (headline only).

## 7. Google Home

- **What it is.** Google's app plus Nest speakers/displays, now with Gemini for Home.
- **Money.** Subscriptions and devices. Home Premium replaced Nest Aware (posted 2025-10-01): Standard $10/mo or $100/yr (Gemini Live, Ask Home, 30 days video, camera alerts); Advanced $20/mo or $200/yr (AI event descriptions, Home Brief, searchable video). Included with Google AI Pro/Ultra ([Google blog](https://blog.google/products-and-platforms/devices/google-nest/googe-home-premium-google-ai-pro-subscription/)). A $99 Google Home Speaker is reported (secondary sources only, UNVERIFIED).
- **Base OS, hardware, apps, licence.** Proprietary; details UNVERIFIED.
- **AI.** Gemini for Home is cloud-based (one unofficial post says cloud-hybrid; official split UNVERIFIED).
- **Offline.** Basic control reported free; AI and long video history need subscription and cloud. Google account required (inferred).
- **Complaints.** Not researched in depth (UNVERIFIED).

## 8. Frigate NVR

- **What it is.** Open-source camera recorder with real-time AI object detection, all processed on your own hardware ([frigate.video](https://frigate.video/)). We already ship it as a Market app.
- **Maker and money.** Frigate, Inc. (footer); sells Frigate+ at $50/yr: fine-tuned models (12 per year), AI label suggestions; trained models downloadable after you stop paying ([Frigate+](https://frigate.video/plus/)). Model licence terms: UNVERIFIED.
- **Base.** A Docker container; docs suggest an Intel CPU with AVX/AVX2 running Debian, used workstations are fine, Beelink N100 handles several 1080p cameras ([hardware docs](https://docs.frigate.video/frigate/hardware/)).
- **Hardware.** Accelerators: Hailo-8/8L, Google Coral (now "no longer recommended for new installs"), Intel OpenVINO (iGPU, Arc, NPU), NVIDIA via ONNX/CUDA 12 (driver 545+), Rockchip RK3562 to RK3588, Jetson, Apple Silicon, AMD ROCm (same docs). Good fit for old Intel PCs.
- **AI.** GenAI review summaries and object descriptions arrived in v0.17.0 (Feb 27 2026); v0.18.0 (Sep 12 2026): multiple GenAI providers, llama.cpp provider, a chat agent that answers questions about cameras, remote embeddings for semantic search ([releases](https://github.com/blakeblackshear/frigate/releases)).
- **Offline.** Fully local. **Security.** v0.18.4 (Dec 6) fixes GHSA-mfpr-ww27-42p4: unauthenticated admin account creation if the API port is reachable (same releases page). Lesson: never expose it raw.
- **Community.** 38.3k stars, 4k forks ([repo](https://github.com/blakeblackshear/frigate)). **Licence.** MIT code; name and logo trademarked. **Price.** Free (+ $50/yr optional).
- **Complain.** Not researched (UNVERIFIED); known FFmpeg 8 transcoding config change noted in v0.18.0 notes.

## 9. balenaOS and balenaCloud

- **What it is.** A container-based OS plus a cloud service to run and update fleets of small devices (Pi, Jetson, x86). Earlier teardown: `research-output/02-competitors/balenaos.md`.
- **Maker and money.** balena (company); sells balenaCloud: Free 10 devices; Prototype $159/mo (30 devices); Pilot $329 (60); Production $1,439 (110); extra devices $2-3 each; offline devices still count ([pricing](https://www.balena.io/pricing)).
- **Base.** Yocto custom OS, updates pulled as a container image into a spare slot; health check does not test your apps; LTS releases last 9 months on paid plans (earlier teardown).
- **Hardware.** Many boards incl. Pi 5, Jetson Orin/Thor, x86 (earlier teardown). **Apps.** Docker containers, no store.
- **AI.** None. **Offline.** Fleet features need balenaCloud; openBalena (self-hosted) is AGPL, single-user, CLI-only (earlier teardown). **Licence.** meta-balena Apache-2.0 (`COPYING.Apache-2.0`, 989 stars, [repo](https://github.com/balena-os/meta-balena)).
- **Latest.** meta-balena v9.3.3 (Dec 5; [releases](https://github.com/balena-os/meta-balena/releases)).
- **Love / complain.** Strong multi-board proof and developer workflow; complaints about cloud lock-in and cost not re-read this round (UNVERIFIED).

## 10. Torizon (Toradex)

- **What it is.** Toradex's open-source embedded Linux (Yocto) with OTA updates, for companies building industrial devices ([torizon.io](https://www.torizon.io/)).
- **Money.** Toradex sells modules; Torizon Cloud tiers: Maker free (5 devices), Developer $249/mo or $2,500/yr (50 devices, adds offline updates, remote access, API), Professional/Enterprise by quote incl. on-premise ([pricing](https://www.torizon.io/pricing)). Torizon OS itself free, unlimited devices.
- **Base.** Yocto, OSTree (docs menu, [developer site](https://developer.toradex.com/torizon/in-depth/what-is-torizon/)); immutable root; Secure Boot with SoC support from TI, NXP and others; recovery if an update fails. Rollback mechanism detail: UNVERIFIED.
- **Hardware.** Toradex modules fully integrated; images also for NXP, TI, Jetson, Raspberry Pi, x86 (site). **Apps.** Containers. **AI.** None found. **Licence.** MIT for the OS layers (meta-toradex-torizon, meta-torizon, manifest), GPL-3.0 for torizoncore-builder, Apache-2.0 for rac and tzn-mqtt ([github.com/torizon](https://github.com/torizon), read 2026-12-07). Which file governs the OS as a whole: UNVERIFIED (check the LICENSE file).
- **Pattern signal.** Offline (USB/SD) updates and CRA (EU Cyber Resilience Act) compliance messaging. **Users love/complain.** Not researched (UNVERIFIED).

## 11. Foundries.io (FoundriesFactory)

- **What it is.** A cloud DevOps platform plus the Linux microPlatform (LmP) for OEMs building secure IoT/edge products ([foundries.io](https://foundries.io/)).
- **Money.** Tiers via [pricing page](https://foundries.io/pricing) (direct fetch 404'd twice on 2026-12-07; only a garbled search snippet): Community free (10 devices, 20 builds/mo); a $1,500/mo tier with no commercial deployment; a $15,000/mo Production tier with 1,000 devices; Enterprise by request (private cloud, up to 100,000 devices). The earlier per-tier prices ($500, $2,500) conflict with this snippet and are UNVERIFIED; do not quote any Foundries tier price.
- **Base.** Yocto/OpenEmbedded with U-Boot, OP-TEE, Docker ([docs](https://docs.foundries.io/latest/)); TUF-compliant secure updates; PSA and PTT secure boot (site). OSTree/aktualizr: UNVERIFIED on pages read.
- **AI / apps / licence / community.** None found; Docker apps; licence UNVERIFIED; size UNVERIFIED.

---

## Patterns worth taking

1. **Voice that is local first, cloud optional, per language.** HA offers two local tiers (Speech-to-Phrase for weak hardware, Whisper for stronger) and says which languages are local ([Voice PE page](https://www.home-assistant.io/voice-pe/)). Copy the tiering idea.
2. **Expose only what AI may touch.** HA's LLM only controls entities you expose; admin-only tools are separate and not on voice satellites ([Ollama docs](https://www.home-assistant.io/integrations/ollama/)). Fits our "AI never actuates without human approval".
3. **MCP server with read-only switch** ([2026.12 post](https://www.home-assistant.io/blog/2026/12/02/release-202612/)). Our gateway already has `/mcp`; mirror the read-only option.
4. **Release-notes honesty.** The loudest HA complaint is silent breaking changes (links above). Take: a "what changes for you" box and a rollback promise in every update.
5. **Rename the paid cloud to what it does.** "Link", "off-site backups" instead of "cloud backups" (HA 2026.12). Plain wording matches our sovereignty message.
6. **Offline updates by USB/SD** as a paid-grade feature at Torizon ([pricing](https://www.torizon.io/pricing)); we should make it free for owners.
7. **Fine-tuned models you keep after you stop paying** (Frigate+). Fits "owner holds keys".
8. **Accelerator menu.** Frigate lists Hailo, OpenVINO, NVIDIA, Rockchip and says old Intel workstations work ([docs](https://docs.frigate.video/frigate/hardware/)); a clear "which chip does what" page helps our "any machine" claim.
9. **CRA (EU Cyber Resilience Act) and SBOM language** at Torizon (site). Useful for the signed-release story.
10. **Cheap hub plus preinstalled OS.** Green at $199 is the benchmark for a "plug in and go" box.

## Where OneMind is already stronger (checked in our repo)

Check basis: `docs/leap/STATUS.md` (last updated 2026-11-21, "not a full row truth audit"), `docs/DECISIONS.md`, and the `apps/` folder in the research worktree. Re-verify against current main before using in marketing.

- **A health-gated rollback (code merged; field proof not shown).** STATUS lists the OS image with RAUC and "health gate" and a QEMU test battery as merged (PR #10, 2026-11-12); STATUS is dated 2026-11-21 and says it is not a full truth audit, and no live-device rollback result was checked here. HAOS marks an update good before apps run; balena only checks the engine and VPN (our teardowns).
- **Owner-only approvals and an audit chain** in the gateway (PR #9 merged; passkey-signed approvals only partly merged, CORE-SEC-2 in-progress). No competitor here has a human-approval gate for AI actions; HA offers permissions on exposed entities, not an approval step (HA docs above).
- **App scan gate** with `scan.json` and agent principals (PRs #24, #25 merged). Caveat: STATUS marks W2-SEEDS and W2-HERMES "acceptance not met: 4 of 9 apps fail their scan", so the gate exists but is not proven clean. HA apps are not signed (teardown).
- **Signed TUF-verified updates with a restic snapshot first** (PR #15 merged). Owner-held keys is a locked design goal (sovereign decisions); HA's signing key lives in project CI.
- **General box, not only a home hub.** Our `apps/` folder already holds home-assistant, frigate, esphome, mosquitto, node-red, ollama, jellyfin, nextcloud and more, so we host these rivals instead of replacing them. Industrial adapters (modbus, opcua, bacnet, can) exist as apps.
- **Map, mesh, TAK and assistant under one roof** is a repo goal; shipped status varies (see STATUS rows). Not claimed as done here.

## Where they are ahead of us (honest)

- **Device breadth.** HA's "thousands of brands" and 92.8k-star community versus our none-claimed Zigbee/Matter work. In our STATUS/DECISIONS grep I found no Matter row; D-011 (DECISIONS.md line 100) defers the Zigbee/Thread dongle until TAK is unparked; later decisions (D-032, the MeshCore entry) show TAK work is now active, so that deferral may be stale, but no Zigbee/Matter row or app exists in STATUS. We lean on running HA as an app.
- **Years in real homes**, monthly releases, a huge forum, translated voice in many languages.
- **Cheap, finished hardware.** Green ($199), Hubitat ($60 to $225), Homey ($449), HomeView ($299). We have no sold hardware yet.
- **Shipped local voice** (wake word on a $69 speaker). Ours is not shipped as far as the repo shows (UNVERIFIED; check the assistant rows).
- **Giants have Siri and Gemini.** Apple and Google sell AI as subscriptions or beta on hardware people already own.
- **Fleet tooling** (balena, Torizon, Foundries) is more mature for managing thousands of devices.

## Threat ratings (0 = none, 5 = existential)

| Competitor | Rating | Why |
|---|---|---|
| Home Assistant OS | 4.5 | Same shape (A/B image, apps, local AI), huge community, Apache-2.0, cheap box. But it is a home hub, with a shallower health gate. |
| Frigate | 2.5 | Best-in-class camera AI and fast-moving; we ship it, so it is a partner. Watch if it grows into a full platform. |
| balenaOS | 2 | Proves one image across Pi/Jetson/x86 and fleet management; cloud-centric and costly. |
| openHAB | 1.5 | Mature, but smaller and slower-moving than HA; no AI. |
| SmartThings | 1.5 | Large installed base; cloud-dependent complaints help us. Facts thin (UNVERIFIED). |
| Apple Home | 1.5 | $299 hub with Siri AI, but locked to Apple accounts, not in the EU. |
| Google Home | 1.5 | Gemini behind $10-$20/mo; opposite of sovereign. |
| Hubitat | 1 | Loyal niche; closed hub, scaling complaints. |
| Homey | 1 | Polished, closed, hardware-bound. |
| Torizon | 1 | For companies on Toradex modules; useful patterns, different buyer. |
| Foundries.io | 1 | Enterprise IoT platform with high prices, different buyer. |

## What to watch next year

1. HA Labs voice and the Link rename: does it add paid AI and shift the project away from fully free? Also the HACS-as-Marketplace move and HA update breakage trust.
2. Whether HA adds Secure Boot, TPM, signed apps, or a deeper health gate (that would close our main gap).
3. HA hardware beyond Green and Yellow, or an NVIDIA/GPU local-LLM story.
4. Apple HomeView reception and Siri AI leaving beta; EU availability.
5. Google Gemini for Home pricing and offline behaviour; Samsung SmartThings AI (nothing found yet).
6. Frigate GenAI chat maturity, Frigate+ pricing, security issues on exposed API ports.
7. EU Cyber Resilience Act timelines pushing vendors to SBOM, signed updates and long support, which helps our story.
8. balena and Torizon pricing moves, especially self-hosted and offline options.

## Not verified in this pass (do before relying)

SmartThings hub prices and features; Google Home local-processing split; Hubitat, Homey and Foundries licences; HA telemetry and Yellow availability; Foundries pricing page (read via search summary); GitHub star counts for Hubitat/Homey/Torizon/Foundries.

Fact-check 2026-12-07: 30 claims re-checked, 13 corrected.
