<!-- SPDX-License-Identifier: Apache-2.0 -->
# The competitive map: who we are up against and what they have

**Written:** 2026-12-07. **For:** Zeus (founder). **Built from:** the 14 fact-checked group files in [`groups/`](groups/) and the 7 cross-cut files in [`cross-cuts/`](cross-cuts/), all read 2026-12-07. It updates the older 13-product matrix in [`../02-competitors/MATRIX.md`](../02-competitors/MATRIX.md) (2026-11-11) and goes much wider: about 150 products in 14 camps. Every product is also in [`competitors.json`](competitors.json).
**Ties to the build:** D-001 (Apache-2.0 open core), D-007 (Debian 13 base), D-019 (Secure Boot plus owner "sovereign mode"), D-024 (MeshCore), D-027/D-028 (AI asks first), D-031 (YubiKey ceremony), D-032 (TAK native), D-044 (own mesh engine); gate G1 (2026-12-13); Step 5 (key ceremony).
**How to check a fact:** each row names the group file it came from. That file holds the primary URL and the date it was read. A few key URLs are repeated here. **UNVERIFIED** means no primary source confirmed it, so do not quote it outside the team. Prices change; recheck before using one.
**Our own state** comes from the repo: `docs/leap/STATUS.md` (dated 2026-11-21, so about two weeks old and not a full audit), `docs/DECISIONS.md`, and the code the group authors opened. The founder notes list what is not built yet.

**Words used below (defined once):**
- **A/B image:** two copies of the OS on disk. The update goes into the spare copy, and if it fails the box boots the old one.
- **Health gate:** a check after the update that the box really works before the new copy is kept.
- **Package-based:** the system updates itself piece by piece in place (apt, pacman), so there is no whole copy to fall back to.
- **HWE kernel:** Ubuntu's newer kernel (the core that talks to hardware) offered on an older release.
- **MCP:** a standard door that lets an outside AI agent use a product's tools.
- **Local AI:** the model runs on your own machine, with no cloud.
- **TAK:** the free tactical map field teams use. **CoT** is its dot-on-the-map message.
- **LoRa mesh:** cheap long-range radios that pass short texts along to each other.
- **Owner-held keys:** the owner, not the maker, holds the master signing keys the box trusts.

---

## 1. The answer first: who we are really up against (12 lines)

1. **Nobody ships the whole OneMind stack.** We found no product among about 150 that has all five: a full OS, offline AI, an offline map, mesh/radio/TAK, and a human yes before the AI acts (cross-cuts/offline-sovereignty-resilience.md).
2. **But a strong free rival owns every single slice**, and a determined team could glue together about 80% of OneMind from them today.
3. **#1 threat: Home Assistant OS (4.5/5).** It has a USD 199 box, an Apache-2.0 licence, 92.8k stars, A/B updates, local voice, a local model and an MCP door. Its own notes say its AI tools "change things, without asking first".
4. **#2: Ubuntu and Canonical (4).** Ubuntu gets new hardware working first. Ubuntu Core 26 uses the same read-only image idea as us, with 15-year support. Its local-AI packages are shipping. What it lacks is a product made for families or owners.
5. **#3: umbrelOS (4).** It is the most polished home box, built on Debian 13 with A/B updates, an MCP door and reproducible builds in beta. Its weak points: the health check is shallow, there is no per-action approval, and its licence forbids commercial use.
6. **#4: Omarchy (4).** It has about USD 24M pledged, famous creators, 48.2k stars, AI agents and local models. Its weak points: it is a rolling Arch system, there is no AI gate, and it has no offline or sovereignty story.
7. **#5 in the field: Project NOMAD (4) and OpenTAKServer (4).** NOMAD gives offline Wikipedia, maps and AI with one command (45k stars). OpenTAKServer runs a full TAK server on a Pi. Neither is an OS, and neither has a login or rollback.
8. **Close behind:** Olares (k3s, a Market, a GPU AI stack, a USD 4,699 box), Ollama (it makes local AI free for everyone), and Apple and Google (they already own the family's phones).
9. **The industry is coming to our design.** Red Hat, SUSE, Fedora, Ubuntu Core, Talos, umbrelOS and ZimaOS all ship signed, roll-back-able images. That makes these features the entry ticket, not what sets us apart.
10. **What is truly ours: the governed whole.** That means a health-gated rollback, the AI asking first, keys the owner holds, and working with no account and no internet, all in one box. Several of these are design or code, not shipped.
11. **Our biggest danger is not a rival. It is that we have no signed release, no public users and no finished field slice yet.** Every trust claim is still a promise.
12. **The Ubuntu "modern hardware" edge can be answered with free Debian parts:** a newer kernel from Debian backports, a public tested-on list, and a firmware switch. What we cannot answer yet is hardware makers paying to support us.

---

## 2. The landscape on one page: 14 camps

| Camp | Count profiled | Who is in it (main names) | What this camp is best at | Their blind spot we use |
|---|---|---|---|---|
| **A. Ubuntu and Canonical** | 11 | Ubuntu 26.04, Ubuntu Core 26, Pro, Snaps, Landscape, MAAS, MicroCloud, MicroK8s, HWE/OEM, Jetson/ROS ESM, inference snaps | New hardware first, long paid support, the default Linux | Account-tied Pro, the Canonical store, desktops update in place |
| **B. Desktops built on Ubuntu or Debian** | 11 | Pop!_OS, Mint/LMDE, Zorin, elementary, KDE neon, TUXEDO, Kubuntu, MX/antiX, deepin, PureOS, Raspberry Pi OS | Friendly desktops, switchers, Pi reach | No A/B, almost no AI (only deepin, which has no approval step) |
| **C. Arch and Omarchy** | 7 | Omarchy, CachyOS, Arch, EndeavourOS, Manjaro, Garuda, Omakub/ML4W/HyDE | Fresh software, style, money and creators (Omarchy) | Rolling updates break things, and no AI gate |
| **D. Fedora and image-based desktops** | 11 | Fedora, Silverblue/Kinoite, Universal Blue, bootc, Aeon, Vanilla OS, Endless, GNOME OS, NixOS, SteamOS, ChromeOS Flex | Image tech upstream, reproducible config | No product layer, NVIDIA plus Secure Boot pain |
| **E. Home-server OS** | 12 | umbrelOS, CasaOS, ZimaOS, Olares, YunoHost, FreedomBox, StartOS, Cosmos, Runtipi, Cloudron, HexOS, OpenMediaVault | One-click apps, polish, hardware bundles | Shallow health checks, weak signing, agents get admin rights with no approval |
| **F. NAS and virtualization** | 8 | TrueNAS, Unraid, Proxmox VE/PBS, Synology, QNAP, UGREEN, XCP-ng, Harvester | Storage you trust, VMs, huge communities | Manual or no rollback, AI cloud-tied or in beta |
| **G. Smart home and IoT** | 11 | Home Assistant OS, openHAB, Hubitat, Homey, SmartThings, Apple Home, Google Home, Frigate, balena, Torizon, Foundries.io | Devices, voice, local automations | Home-only scope, AI acts without per-action approval |
| **H. Edge and immutable** | 10 | Talos, Flatcar, Fedora CoreOS/IoT, Bottlerocket, Kairos, SUSE Elemental, k3OS (dead), EVE-OS, Red Hat Device Edge, Yocto products | Smallest attack surface, fleet updates | No UI for people, cloud or subscription managers |
| **I. AI-native boxes and runners** | 12 | Ollama, DGX Spark, Jetson, Open WebUI, LocalAI, OpenClaw/ClawBox, Tiiny, Framework/AMD Halo, LM Studio, AnythingLLM, Jan, Puter | Running models | No OS safety, no rollback, malicious-skill incidents |
| **J. Big platforms** | 5 | Microsoft, Apple, Google, Amazon, Samsung | Polish, phones, cloud AI, retail | Account forced, cloud-first, owner holds no keys |
| **K. Enterprise Linux and fleet tools** | 11 | RHEL image mode, SUSE SLES 16.1, Oracle, Rocky/Alma, Debian (our supplier), Tailscale/Headscale, Mender, RAUC/hawkBit, Memfault, Fleet, FOSSA | Trust, certifications, 10 to 16 years of support | Price, subscriptions, sold to companies, not families |
| **L. Privacy and mobile** | 11 | Qubes, Tails, Whonix, Kali, Parrot, GrapheneOS, CalyxOS, /e/OS, postmarketOS, Android/XR, HarmonyOS | Proven security, phone sovereignty | One job each, and no home box |
| **M. Robotics and drones** (parked) | 14 | ROS 2, NVIDIA Isaac, Viam, Formant, Foxglove, InOrbit, PX4, ArduPilot, Auterion, DJI, Skydio, Autoware, Unitree, Boston Dynamics | Robot software standards | Ubuntu-first and cloud accounts. Parked for us until we have a robot (founder, 2026-11-14) |
| **N. Off-grid and tactical** | 18 | NOMAD, OpenTAKServer/TAK Server, TAK clients, Meshtastic, MeshCore, PrepperDisk, Kiwix, Reticulum, IIAB, CloudTAK, Beartooth, goTenna, inReach, Starlink, FreeTAKServer, DigiPi, Sahana Eden | Truly offline, no account, field-proven | None is an OS; they are glued together by hand, with no login and no rollback |

Total in `competitors.json`: **152 entries**. Products that appear in two groups are listed once, and the second file is named in `source_file`.

**Pattern in the picture:** the camps split along two lines. The first is **safe updates**: image-based (H, D, E-top, K) versus package-based (A desktop, B, C, F). The second is **who holds the keys**: the maker (J, A, E, G) versus the owner (N, Arch, StartOS, Talos). The empty corner is "image-based, owner holds the keys, made for a family, AI asks first". OneMind aims there and so far no one else does.

---

## 3. The master table: the 57 that matter most

Prices in USD unless marked. Threat ratings come from the group files (0 = ignore, 5 = could take our users). "Learn" is a pattern only; we never copy code.

| Name | Camp | Base OS | What they sell | Licence | Price | AI today | Offline / no account | Hardware reach | Threat | One thing to learn |
|---|---|---|---|---|---|---|---|---|---|---|
| Home Assistant OS | G | Buildroot + RAUC A/B | Green box, Link cloud service | Apache-2.0 | Free; Green 199; Link 6.50/mo or 65/yr | Local voice, Ollama, MCP (acts without asking; read-only mode exists) | Yes; cloud optional | Pi, x86, Green; curated board list | 4.5 | Free OS, honest box, optional service the box never needs |
| Ubuntu Desktop/Server 26.04 | A | Debian-derived, in place, Linux 7.0 | Pro, support, OEM deals | Open per package; trademark rules | Free; Pro from 25/yr (workstation) | CUDA in archive, inference snaps | Yes; no account (Pro needs token) | Widest new hardware; 6 GB RAM desktop | 4 | HWE kernel track + certified list |
| Ubuntu Core 26 | A | Read-only all-snaps image, OTA | Device and fleet deals | snapd GPL-3.0 | Free; support price UNVERIFIED | Via snaps (generic) | Partly; Snap Store | 512 MB; Pi, Jetson, Kria, Renesas | 4 | Published 15-year window; delta updates |
| umbrelOS | E | Debian 13, A/B (Rugix) | Umbrel Home/Pro hardware | PolyForm Noncommercial 1.0.0 | Free personal; box price UNVERIFIED | MCP door, Smart Search | Mostly | Own boxes + DIY installs | 4 | Reproducible build + signed manifest (2.1 beta) |
| Omarchy | C | Arch rolling + scripts; Limine snapshots | Nothing (foundation, ~24M pledged) | MIT | Free | Agents, local models, model sharing | Install offline; repos online | x86, Snapdragon, Apple M1–M3, DGX Spark | 4 | Local-model picker filtered to your hardware |
| Project NOMAD | N | Docker apps on Debian/Ubuntu | Nothing (Crosstalk Solutions) | Apache-2.0 | Free | Local AI | Yes, built for it | x86 only | 4 | One command: library + maps + AI |
| OpenTAKServer (+ TAK Server) | N | Python on Ubuntu/Pi; official Java | Tip jar; government product centre | GPL-3.0 | Free | None | Yes | Pi, x86 | 4 | One-line TAK server on a Pi |
| Olares / Olares One | E/I | Installer on Ubuntu/Debian, k3s, no A/B | Olares One box, cloud services | AGPL-3.0 + custom Olares License file | Free; box 4,699–4,999 | Model console, GPU pooling, Agent Skills | Olares ID required | 8 GB / 150 GB floor; GPU box | 4 | One shared local model endpoint for all apps |
| Ollama | I | App on any OS | Free app + paid cloud | MIT | Free | It is the runner | Yes after download | Any PC | 4 | One-command model install |
| Apple (macOS/iOS/Home) | J | macOS/iOS, sealed | Hardware, iCloud | Proprietary | iCloud 0.99–9.99/mo; HomeView 299 | On-device + Private Cloud Compute | Mostly; Apple Account | Apple only | 4 | "Verify us yourself" image transparency |
| Google (Android, ChromeOS, Home) | J | Linux, A/B | Ads, Home Premium, AI Pro | AOSP Apache + closed | Home 10/20 per mo; AI Pro 19.99 | Gemini | Partly; account | Certified devices; Flex on old PCs | 4 | Plain "updates until" date (10 years) |
| Android / Android XR | L | Linux A/B, verified boot | Free to phone makers | Apache + proprietary | Free | Gemini, AICore | Account pushed | Every phone maker | 4 | Our phone app lives by its sideload rules |
| Microsoft Windows 11 | J | NT, in place | Licences, M365 | Proprietary | M365 10–13/mo | Copilot cloud, Copilot+ NPU | After setup; account pushed | TPM 2.0 cut-off | 3 | Recall fix: opt-in, encrypted, biometric, deletable |
| Amazon (Alexa+, Ring, eero) | J | Fire OS/Linux | Devices, Prime, Alexa+ | Proprietary | Alexa+ free with Prime, else 19.99/mo | Alexa+ cloud | Barely | Amazon devices | 3 | Backlash shows the "get out" market |
| Pop!_OS + COSMIC | B | Ubuntu 26.04, Linux 7.2 | System76 hardware | COSMIC GPL-3.0 | Free | None | Yes | x86 + ARM ISOs; separate NVIDIA ISO | 3 | Plain per-hardware ISO variants |
| deepin | B | Debian-derived, partly read-only | Uniontech UOS (China) | dde-shell GPL-3.0 | Free | Assistant, computer control, MCP (no approval found) | UNVERIFIED | 8 GB / 64 GB; ARM, Loong, RISC-V | 3 | Read-only core with a documented off switch |
| Fedora Atomic | D | rpm-ostree to bootc | Nothing (Red Hat sponsor) | FOSS | Free | None | Yes | x86-64, ARM | 3 | Sealed boot chain (test images) |
| Universal Blue (Bazzite, Bluefin, Aurora) | D | Fedora bootc, Sigstore-signed | Nothing | Apache-2.0 | Free | Local model runner in image | Yes | Handhelds, NVIDIA/AMD/Intel | 3 | Owner-forkable image template |
| NixOS | D | Declarative generations | Nothing (foundation) | MIT / LGPL-2.1 | Free | None | Yes | x86-64, ARM | 3 | Config as code with rollback generations |
| SteamOS 3 | D | Arch, read-only A/B | Valve hardware, games | UNVERIFIED | Free; Steam Machine 1,049/1,349 | None | Store needs account | Deck, handhelds, PCs from 3.8 | 3 | Hardware plus OS done as one product |
| ChromeOS Flex | D/J | Chromium OS A/B | Enterprise licences | Mixed | Free; management paid | Gemini (Chromebook Plus, 2026 state UNVERIFIED) | Account expected | Certified old PCs | 3 | "Revive your old PC" message |
| StartOS | E | Debian 13 image, multi-arch | Server One, router, support | MIT | Free; support 200/yr | MCP (full admin, UNVERIFIED) | Yes | x86, ARM, RISC-V, Pi | 3 | Owner picks which registries and keys to trust |
| ZimaOS | E | Buildroot + RAUC A/B | Zima hardware, licence | No licence file | Free; 29 lifetime | Photo search | Yes, no account | x86 only | 2.5 | Cheap one-time licence, idle model unload |
| TrueNAS CE | F | Debian-derived, ZFS boot envs | iXsystems hardware, support | LGPL-3.0/GPL-3.0 | Free | None | Yes | x86 only | 3.5 | GPU-to-apps setting with listed GPU generations |
| Proxmox VE + PBS | F | Debian 13.8, apt | Support per socket | AGPL-3.0 | Free; EUR 120–1,100/socket/yr | None | Yes | x86, arm64; kernel 7.0, 7.3 opt-in | 3.5 | Default stable, opt-in newer kernel |
| Unraid | F | Slackware-derived, RAM-loaded | Licence keys | Proprietary | 49 / 109 / 249 | None | Paid key | x86 | 3 | One-time key by disk count wins goodwill |
| Synology DSM | F | Closed Linux | Hardware, cloud services | Proprietary | Hardware | AI Console (cloud + local LLM option) | Account for remote | Own boxes | 3 | Mask private data before any cloud AI |
| UGREEN UGOS Pro | F | Debian-based (version UNVERIFIED) | Hardware | Proprietary | Hardware (UNVERIFIED) | Photo AI | UNVERIFIED | Own boxes, open BIOS | 3 | Open BIOS: a partner lead for our image |
| QNAP | F | Closed Linux | Hardware | Proprietary (UNVERIFIED) | Hardware | AI Service Center (beta) | Account for cloud | Own boxes, GPU/NPU | 2.5 | NPU/iGPU support beside GPU |
| Frigate NVR | G | Docker app | Frigate+ models | MIT | Free; Frigate+ 50/yr | Detection, GenAI chat, semantic search | Fully local | Many accelerators | 2.5 | Accelerator compatibility page |
| balena (OS + cloud) | G/M | Yocto, A/B with fallback | Fleet cloud per device | Apache-2.0 OS; AGPL openBalena | 0–1,439/mo | None | Devices yes; fleet cloud | 70+ boards | 2–3 | One image across Pi, Jetson, x86 |
| Talos Linux | H | Own build, in-RAM, A/B, no shell | Support, Omni manager | MPL-2.0; Omni BSL 1.1 | Free; 25/core/yr | None | Yes | Servers, VMs | 2 | Owner-generated Secure Boot keys, with loss warnings |
| Kairos | H | Meta-distro, active/passive/recovery | Spectro Cloud support | Apache-2.0 | Free; support 2k–10k/yr | LocalAI bundle | Yes | x86, arm64, Jetson | 2 | Recovery partition beside A/B |
| Red Hat RHEL image mode / RHEL AI | K | RPM + bootc; sealed images GA | Subscriptions | Open parts, binaries by subscription | Not published | Local MCP server (read-oriented), RHEL AI | Subscription login | x86, arm64, Power, Z | 3 | Sealed images: files proven untouched on every read |
| SUSE SLES 16.1 / Rancher | K | Immutable transactional | Subscriptions | Rancher Apache-2.0 | Not published | MCP tech preview | Subscription | x86, Arm, Power, Z | 3 | Read-only by default with a documented read-write mode |
| NVIDIA DGX Spark | I | DGX OS 7 (Ubuntu 24.04) | Hardware | Proprietary on Ubuntu | 4,699 | Full local model stack | Mostly | GB10, 128 GB | 3 | Box clustering for bigger models |
| NVIDIA Jetson / JetPack | I | Ubuntu 24.04 L4T | Boards | Mixed/proprietary | UNVERIFIED | Yes | Mostly | Jetson only | 2 | Vendor kernel per board (we install on top of L4T) |
| Open WebUI | I | Docker | Enterprise licences | Custom branding licence | Free | Chat UI | Yes (telemetry on by default) | Any | 3 | Polished chat front end; licence blocks re-badging |
| LocalAI | I | Container | Nothing | MIT | Free | 80+ backends | Yes | Widest incl. Jetson | 3 | Backends pulled on demand |
| OpenClaw / ClawBox | I | Ubuntu app / box | Boxes, plans | MIT | ClawBox EUR 549 (UNVERIFIED) | Agents | Partly | Small boxes | 3 | Pin and test agent releases |
| Meshtastic | N | LoRa firmware | Nothing (LLC holds trademark) | GPL-3.0 | Free; radios ~20–100 (UNVERIFIED) | None | Yes | Cheap radios | 3 | Huge node base: integrate, do not compete |
| MeshCore | N | LoRa firmware | Nothing | MIT | Free | None | Yes | Cheap radios | 3 | Radio nodes by role (repeater, companion, room) |
| PrepperDisk | N | Pi box | Hardware with content | Not stated | 169–297 | None | Yes | Pi | 3 | Content kit by purpose and size, power story |
| GrapheneOS | L | AOSP A/B, own boot key | Nothing | MIT/Apache mix (UNVERIFIED) | Free | None | No Google account | Pixels only | 3 | Owner-checkable attestation (Auditor) |
| Qubes OS | L | Xen + templates | Nothing | GPLv2 mostly (UNVERIFIED) | Free | None | Yes | x86, 16 GB recommended | 3 | Compartments by trust level; bulletins + canary |
| NVIDIA Isaac | M | JetPack / Ubuntu 24.04 | Hardware | Mixed NVIDIA licences | Thor kit ~5,499 | GR00T N1.7 | Mostly; login | NVIDIA only | 3 | (Parked) host robot stacks in containers |
| Viam | M | Any Linux | Usage billing | AGPL-3.0 core | Usage | Assistant, cloud MCP | Account | Pi, Jetson, ESP32 | 3 | Stage AI changes, then approve |
| Auterion | M | AuterionOS (PX4) | Skynode, defence | Proprietary on BSD PX4 | Quote | Swarm AI | Activation | Skynode | 3 | (Parked) known-good version bundles |
| Raspberry Pi OS | B | Debian 13, Pi kernel 6.18 | Boards | BSD-3 pi-gen + mixed | Free | None | Yes | Pi 3 to Pi 5 | 2.5 | Same hardware we target; biggest Pi community |
| TUXEDO OS | B | Ubuntu 24.04, moving to Debian Testing + Btrfs | Laptops | UNVERIFIED | Free | None | Yes | Own laptops | 2.5 | Snapshot before every change; partner lead |
| Linux Mint / LMDE | B | Ubuntu 24.04; LMDE on Debian 13 | Donations (UNVERIFIED) | GPL | Free | None | Yes | 2 GB floor | 2 | Optional newer-kernel track; goodwill |
| Zorin OS | B | Ubuntu 24.04 | Pro licence | Mixed | Core free; Pro 47.99 once | None | Yes | 2 GB | 2 | Familiar-layout switcher for newcomers |
| Vanilla OS | D | Debian, ABRoot A/B | Nothing | GPL-3.0 (ABRoot) | Free | None | Yes | x86, ARM64 (v3) | 2 | Closest base to ours; backup tied to rollback |
| Endless OS | D | Debian 12, OSTree | Foundation | FOSS | Free | None | Built for offline | PCs, Pi 4/5 | 2 | Offline-first mission done for years |
| HexOS | E | Stock TrueNAS CE | Lifetime licence | Proprietary Deck (UNVERIFIED) | ~199–299 (UNVERIFIED) | Local AI wizard sizes models to GPU | Cloud sign-in | x86 | 2 | 7-day app update hold + restore points |
| CasaOS | E | Package on any Linux | Funnel to Zima | Apache-2.0 | Free | None | Yes | Any Linux | 1.5 | 37.8k stars, then stalled since 2024-12-19 |
| Samsung (One UI, SmartThings) | J | Android + Tizen | Devices | Proprietary | In device | Bixby + Gemini + Perplexity | Mostly; account | Samsung devices | 2 | "Pick your AI agent" side by side |
| CachyOS | C | Arch, optimized rebuilds | Donations, sponsors | GPL-3.0 (settings) | Free | None (AI SDK installable) | Online installer | x86-64-v3 best | 2 | Boot-menu recovery image, no USB needed |

Sources per row: the group file for that camp (camp letters map to files: A ubuntu-and-canonical, B ubuntu-based-desktops, C arch-and-omarchy, D fedora-and-atomic, E home-server-os, F nas-and-virtualization, G smart-home-and-iot, H edge-and-immutable, I ai-native-boxes, J big-platforms, K enterprise-linux, L privacy-and-mobile, M robotics-and-drones, N offgrid-and-tactical). Key primary pages re-read 2026-12-07: Home Assistant 2026.12 notes https://www.home-assistant.io/blog/2026/12/02/release-202612/ ; Green https://www.home-assistant.io/green/ ; Nabu Casa https://www.nabucasa.com/pricing/ ; umbrelOS https://github.com/getumbrel/umbrel ; Omarchy https://omarchy.org ; NOMAD https://raw.githubusercontent.com/Crosstalk-Solutions/project-nomad/main/README.md ; Ubuntu Pro https://ubuntu.com/pricing/pro ; Unraid https://account.unraid.net/buy ; Proxmox https://www.proxmox.com/en/products/proxmox-virtual-environment/pricing ; DGX Spark price https://forums.developer.nvidia.com/t/2-23-2026-price-change-announcement/361713 .

---

## 4. The Ubuntu question

**Short answer:** Ubuntu wins on modern hardware because of a *system*, not a better kernel. A Debian 13 OS can copy most of that system with free Debian parts. The one piece it cannot buy yet is hardware makers paying to certify it. A/B rollback then turns a risky new kernel into a safe one, and that is something Ubuntu desktops do not have.

**Why Ubuntu-based systems win today** (cross-cuts/hardware-enablement.md, groups/ubuntu-and-canonical.md):

| Ubuntu advantage | What it means | Evidence |
|---|---|---|
| HWE and OEM kernels | Newer kernel on an old LTS; 26.04 ships Linux 7.0 on day one | https://ubuntu.com/kernel/lifecycle (read 2026-12-07) |
| Certified hardware list | Dell, Lenovo, HP, NVIDIA machines tested and listed; Jetson AGX Thor certified | groups/ubuntu-and-canonical.md |
| Makers pay for it | OEM deals; System76, Kubuntu Focus and others build on it | groups/ubuntu-based-desktops.md |
| One driver picker and CUDA in the archive | NVIDIA "just installs" | groups/ubuntu-and-canonical.md |
| AI and robotics assume it | ROS 2 Tier 1 is Ubuntu 26.04 (Debian 13 is Tier 3); Jetson, DGX OS and Olares all run on Ubuntu | groups/robotics-and-drones.md, groups/ai-native-boxes.md |
| Long paid support | 5 years free, 10 with Pro, 15 with Legacy; Core up to 15 years | https://ubuntu.com/pricing/pro |

**Where Ubuntu is weaker than it looks:**
- **Desktop and server update in place, with no A/B rollback** (groups/ubuntu-and-canonical.md). A bad new kernel means a broken machine. Rolling distros show the cost: Omarchy's tracker has kernel 7.3.6 hangs on Ryzen + RTX 4060 Ti, and Zorin 18.1 broke GPU and Wi-Fi drivers after updating (cross-cuts/hardware-enablement.md).
- **The floor is rising:** the desktop needs 6 GB RAM (up from 4 GB). Debian sets no floor beyond the kernel's own (https://www.debian.org/releases/trixie/amd64/ch02s01.en.html).
- **Trust erosion:** TUXEDO OS is leaving Ubuntu for Debian Testing. It cites stale LTS software, pressure to use Snaps and Canonical's AI roadmap (https://linuxiac.com/tuxedo-os-leaves-ubuntu-behind-for-a-debian-testing-base/, 2026-07-07). This is a hardware maker choosing a Debian base, which supports D-007.
- **Account and store:** Pro needs a Canonical token, and Core points at the Canonical-run Snap Store.

**How a Debian 13 OS answers it** (each line is Debian-native first, per the founder rule of 2026-12-06):

| Ubuntu has | Debian-native answer | What OneMind builds around it | Repo today | Priority |
|---|---|---|---|---|
| HWE kernel | `trixie-backports` kernel: 7.3.4 next to stable 6.12.x (https://tracker.debian.org/pkg/linux, read 2026-12-07) | Opt-in kernel track as its own A/B board flavour, health-gated, chosen by the owner | No kernel track; founder call 2026-12-05 says "backports kernel". Security cadence for backports is UNVERIFIED, so check it first | 1 |
| Certified list | none in Debian | Public tested-on list + an opt-in owner "hardware report" | `docs/HARDWARE.md` lists lab machines only | 1 |
| Firmware included | official `non-free-firmware` component | Already built: `FIRMWARE=yes` default, plus a checked fully-open `FIRMWARE=no` image (rare in any camp) | `os/rootfs/Containerfile` | 2 |
| NVIDIA picker | `nvidia-detect`, `nvidia-driver` | Separate NVIDIA board with its own update channel; publish the supported GPU generations | `os/boards/x86_64-efi-nvidia` exists | 2 |
| Long support | Debian security to 2028-08-10, LTS to 2030-06-30, Freexian ELTS to 2035-06-30 (https://www.freexian.com/lts/extended/docs/debian-13-support/) | Publish our own "updates until" clock, no account needed | No support policy written | 2 |
| OEM deals | none | TUXEDO (moving to Debian) and UGREEN (Debian-based, open BIOS) conversations after G1 | None | 3 |
| Livepatch | none in Debian | Skip: an A/B reboot is fast and can roll back | n/a | skip |

**The honest limit:** Ubuntu has thousands of certified machines. Our copy should say "tested on N machines" with the real number, and lead on **old hardware and appliances**, not new laptops. Omarchy, Pop!_OS and TUXEDO will win "my brand-new laptop works on day one".

---

## 5. The 15 strongest patterns to take, ranked

Ranked by how much each one closes a gap that a buyer would notice, divided by its cost. "Today" = repo state on 2026-12-07.

| # | Pattern | Source competitor (file) | What we have today | Next step |
|---|---|---|---|---|
| 1 | **Owner chooses which registries and signing keys to trust** | StartOS (home-server-os) | D-019 sovereign mode designed; the owner cannot replace update keys (sovereignty audit item S1) | Build the "owner trust root" (owner adds their own TUF root and RAUC keyring) as the first PR after the key ceremony |
| 2 | **Public tested-on list + measured minimum spec** | Ubuntu certified list, HAOS board list, Mint/Pop minimums (hardware-enablement) | Lab list only; no measured floor | `docs/hardware/TESTED-ON.md` seeded with R530, Dell AIO, Beelink, Pi 5; run 2/4/8 GB VMs and publish "works / usable / comfortable" |
| 3 | **Default stable, opt-in newer kernel, A/B-safe** | Ubuntu HWE, Proxmox 7.0/7.3, Mint HWE (hardware-enablement) | No kernel track | Second kernel track on x86_64-efi with its own RAUC compatible, gated by the health check |
| 4 | **Offline app bundle + catalog you can browse offline** | StartOS 0.4.3-rc.5 (home-server-os) | App images pulled from Docker Hub/GHCR (audit S5); CORE-UPDATE-7 todo | Offline bundle + on-box image mirror; "pull the cable" lab test, results published |
| 5 | **One local OpenAI-style model endpoint + one-command model install that fits the hardware** | Olares, LocalAI, Ollama, Canonical inference snaps, Omarchy 4.6 (ai-strategy) | Router #166 referenced, not found merged; Ollama Market app exists | Ollama (MIT) as the runner behind a gateway `/v1` proxy; `onemind model add` with a fit check; check Debian packages first |
| 6 | **Read-only agent mode + one "what AI can use" screen** | Home Assistant MCP read-only, umbrelOS per-agent access, deepin one entry point (ai-strategy) | `/mcp`, agent principals, approvals exist; read-only class not found | "Look only" token class; screen listing agent, tools, last use, revoke |
| 7 | **Published support clock ("updates until")** | Chromebook 10 years, Ubuntu Core 15, postmarketOS EOL dates (updates-security-trust) | No policy | One page tied to Debian dates; founder decision (see section 11) |
| 8 | **Reproducible build + signed, timestamped release manifest** | umbrelOS 2.1 beta, Vanilla OS 3, NixOS (updates-security-trust) | Pinned Debian snapshots (`versions.lock.yaml`); no two-builder diff | Rebuild on two builders and diff; publish the result even if it fails; manifest after the ceremony |
| 9 | **Free OS, honest box, optional paid service the box never needs** | Home Assistant Green 199 + Link 65/yr (business-models-pricing) | Relay CORE-NET-7 todo; no box for sale | "Reference Box" spec priced against Green, PrepperDisk, Olares; relay spec states "box works fully without it" |
| 10 | **Content kits by purpose and size** | Kiwix bundles, PrepperDisk, NOMAD (offgrid-and-tactical) | Kiwix and offline-maps apps exist; Market kits not built | One signed pilot "Prepared" kit: region map + Kiwix medical + small open model, sizes shown up front |
| 11 | **Safety backup before every app update, no backup = no update** | Cloudron, YunoHost, HexOS 7-day hold (home-server-os) | restic pre-snapshot before OS updates (PR #15); CORE-UPDATE-6 todo | Extend to Market app updates with a restore point per app |
| 12 | **Two-lane store: curated plus open community lane** | umbrelOS community stores, HA + HACS (apps-plugins-developers) | 83 app folders, 4 of 9 seed apps fail our own scan; plugin system todo | Fix scan failures; short list of ~30 passing apps; open lane only after digest pinning |
| 13 | **One-line TAK server on a Pi; dots in iTAK with no account** | OpenTAKServer (offgrid-and-tactical) | `internal/cot` exists; bridge #1260 needs real work | Thinnest proof: a OneMind dot in iTAK/ATAK over the owner's box, then widen |
| 14 | **Boot-menu recovery and trial boot** | CachyOS recovery image, Kairos recovery partition (arch-and-omarchy, edge-and-immutable) | `os/recovery/` exists; rescue console CORE-UPDATE-8 in review | Finish and prove on real hardware; add "half-booted slot is never committed" test |
| 15 | **UPS-aware graceful shutdown using Debian's `nut`** | StartOS rc.5 (home-server-os) | Not found in repo | Wire the `nut` package, show battery in the dashboard: cheap and on-message for blackouts |

Also worth taking later: GrapheneOS-style owner-checkable box attestation; "cheap rules first, model second" (HA Assist); Recall's four memory rules; Omarchy's "try before install"; Qubes bulletins and a canary statement.

---

## 6. Where OneMind is genuinely ahead (only what the repo backs)

| Lead | Repo evidence | Against whom | Say it in one sentence |
|---|---|---|---|
| Health-gated A/B rollback in the base image | PR #10; `os/gate/onemind-health-gate` commits or rejects a trial slot; QEMU battery passes. Not yet proven on real hardware | Ahead of package-based and installer systems (Ubuntu desktop, Omarchy, Proxmox, Olares, NOMAD, CasaOS); deeper check than umbrelOS ("umbreld started") and HAOS (mark-good at Supervisor start) | "An update is kept only after the box proves it still works; otherwise it goes back by itself." |
| Two-key update check (TUF + RAUC keyring) | PR #15; `os/update/tuf-repo.py`, `os/update/KEYS.md` | Ahead of MD5/checksum updaters (Olares teardown, TrueNAS, CasaOS script) | "Every update is checked twice: is it the newest, and is it exactly ours." |
| AI write actions queue for a human yes, with an audit chain and a taint rule | PR #9, #24; `core/onemind_core/taint.py`. Passkey approval card CORE-DASH-3 todo, so this is a gateway-level lead | HA ("without asking first"), umbrelOS, StartOS, Omarchy, deepin: none found with per-action approval | "The AI can suggest anything, but it changes nothing until you say yes, and every yes is on record." |
| App scan gate before install | PR #24/#25. Caveat: 4 of 9 seed apps fail it | Umbrel community stores ("no review"), HACS ("not audited") | "Apps are scanned before they can run." (Say "pinned and signed" only after the ceremony.) |
| Fully open-firmware image as a visible switch | `os/rootfs/Containerfile`, `FIRMWARE=no` build fails if closed firmware leaks in | No camp ships this as a switch | "Choose an image with no closed firmware at all, and the build proves it." |
| Own mesh with no vendor servers | PR #37 (Headscale + DERP), D-044. Note: the mesh daemon embeds Tailscale's open tsnet library | Omarchy model sharing and many home boxes rely on Tailscale's company servers | "Your devices find each other through your own box, not a company's servers." |
| Owner-keyed backups with a printed emergency kit | CORE-BACKUP-2 done (restic, PR #32) | Apple/Google account-bound cloud backups | "Your backups are locked with your keys, and the kit to restore them is on paper in your hands." |
| Apache-2.0 core | D-001 | umbrelOS PolyForm NC, Talos Omni BSL 1.1, Cosmos Commons Clause, Cloudron subscription licence, Olares custom licence file | "Open licence, and it stays open." |

**Do not claim yet** (design or unfinished): a signed release, owner-held update keys, the offline map, TAK interop, fully offline install, local accounts (Kanidm), and "runs on almost any machine" (no tested list yet). The words "AI never actuates without approval" must say *approvals can be given in advance, scoped, expiring and revocable* (D-027). Otherwise a reviewer will say it equals Home Assistant's admin grant (cross-cuts/ai-strategy.md).

---

## 7. Where we are behind, ranked by danger

| # | Gap | Who is ahead | Why it is dangerous | First move |
|---|---|---|---|---|
| 1 | **No signed release; one person holds the root** | Everyone who ships; Talos, StartOS, RHEL sealed images | Every trust claim is paper. A lost key with no tested recovery means no future updates. Online signing keys sit in GitHub Environments | YubiKey rehearsal on a spare key, lost-key procedure, then the ceremony (D-031) |
| 2 | **No public users, no docs site, no community, no creator** | HA (huge forum), Omarchy (creators, 200k+ ISO downloads), NOMAD (45k stars in ~17 months) | Stalled projects get punished fast (CasaOS, CalyxOS) | One community room, a fixed public changelog cadence, one creator after the first signed release |
| 3 | **First-run and daily use unfinished** | HA Green "power + network", umbrelOS, Unraid wizards | A rough first ten minutes loses a household for good | Recovery kit chain (#1191, #1193, #1194, #1319), export/import #1287, two starter Spaces |
| 4 | **"Doomsday-ready" fails on a truly offline install** | NOMAD, Kiwix, PrepperDisk (truly offline after setup) | Images come from Docker Hub/GHCR (153 refs), Ollama example pulls a model, DNS check defaults to 1.1.1.1 (audit S5, S10, S11) | Offline bundle + mirror + models in the bundle + a cable-pulled CI test |
| 5 | **Field half unfinished** | OpenTAKServer (1.8.4, 2026-12-02), Meshtastic, MeshCore | A TAK-first team picks OTS on a Pi and never looks at us | Dot in iTAK; second MeshCore radio (#860) and a two-radio proof |
| 6 | **Modern-hardware promise unproven** | Ubuntu, Pop!_OS, Omarchy, Raspberry Pi OS | New machines may fail on kernel 6.12; Pi 5 image (PLAN-E10) todo; NVIDIA + Secure Boot trap | Kernel track + tested-on list before any public download; test signed boot with the NVIDIA board |
| 7 | **Small catalogue; our own gate blocks our apps** | Umbrel (hundreds), HA, Unraid community store | Buyers compare counts | Close `apps/_intake/UNBLOCK.md` failures; honest labels |
| 8 | **Local-AI table stakes missing** | Ollama, Canonical snaps, Olares, umbrelOS Smart Search | Router, model manager, on-box semantic search not built | Pattern 5, then Model Manager (#371/#240) |
| 9 | **No written support length, no external audit, no reproducible build** | Ubuntu Core 15 years, RHEL, GrapheneOS/Qubes track record | Buyers who care about trust ask first | Patterns 7 and 8; external review of the approval path after release |
| 10 | **No money machinery** | HA, Start9, Proxmox, Unraid | No pro/open ADR yet (D-001 asks for one before any paid feature) | Write the ADR; first offer = box + support + optional relay |

---

## 8. The empty space nobody occupies

**The space:** *one sovereign, governed box for a family or field team.* It runs on hardware they own. It boots with no account and keeps working with the internet gone. Updates cannot brick it. The AI can do nothing without a person's yes. The owner holds the keys and can take everything with them. And it carries its own map, library, mesh radio and TAK link.

Who holds a piece of it (cross-cuts/offline-sovereignty-resilience.md):

| Clause | Closest holder | Missing for them |
|---|---|---|
| Health-gated A/B updates | HAOS, umbrelOS, ZimaOS, Talos, Ubuntu Core | Owner keys, field kit, AI gate |
| Owner-held keys + signed updates | StartOS (partly), Talos, RHEL sealed images | Family product, AI gate |
| Offline library + map + AI | NOMAD, PrepperDisk, IIAB | Login, image, rollback |
| Mesh + TAK | OpenTAKServer + Meshtastic/MeshCore users, glued by hand | Everything else |
| Per-action AI approval | Nobody found | n/a |

**How defensible:** **as a combination, yes; as any single feature, no.** Each piece is free and public. The moat is the integrated, tested and gated whole, plus a record of keeping promises. Rough effort for a rival (a judgement, not a sourced fact): a deep approval gateway takes months to a year and needs a security-minded culture. Mesh + TAK interop takes months, and real radios and field time are the bottleneck. Trust and support take years. Today the moat is partly built and partly paper, and it becomes real only once the gate and the key story are **proven in public and reviewed from outside**.

---

## 9. Who could copy us fastest, and what they lack

| Rank | Who | What they already have | What they lack (our opening) |
|---|---|---|---|
| 1 | **Canonical** | Ubuntu Core image, inference snaps, Landscape fleet tool, 15-year support, OEM list; agentic tools "announced" for maybe 26.10 (UNVERIFIED) | Will keep the Canonical account and store; no family product; no owner keys; no per-action approval found |
| 2 | **Home Assistant** | Box, 92.8k-star community, A/B, local voice + LLM, MCP with read-only mode | General app platform and Market on k3s, per-action approval, Secure Boot (none found), signing key sits in CI, mesh/TAK |
| 3 | **Omarchy** | Money (~24M pledged), creators, agents, Secure Boot since 4.6, ARM reach | Image/A/B updates, AI gate, offline story, home-box scope; depends on Tailscale |
| 4 | **Project NOMAD** | Offline content + AI, 45k stars, Apache-2.0 (can copy us too) | Login, OS image, rollback, ARM/Pi; "a few releases" could close part of it |
| 5 | **umbrelOS** | Polish, Debian 13 A/B, MCP, reproducible builds coming | Per-action approval, deep health gate, open licence for sellers, field kit |
| 6 | **Olares** | k3s Market, GPU AI stack, box | Image and rollback, account-free activation, low hardware floor |

---

## 10. Three positioning statements

- **Household:** "OneMind is the box your family already owns. It runs your photos, files, home and a private AI with no account and no monthly fee. It never lets the AI change anything until you tap yes, and an update can never leave it broken."
- **Field team and preparedness:** "When the internet and the grid go down, OneMind keeps your team on one map. It carries offline maps, a library, local AI, mesh radio and TAK on hardware you control, signed with keys only you hold."
- **Tinkerer and developer:** "A read-only Debian 13 box with A/B rollback, k3s, a scanned Market and an MCP door where every agent action needs a human yes. Open Apache-2.0 core, your keys, your hardware, your config."

Use the field-team line's "signed with keys only you hold" only after the ceremony and the owner trust root land. Until then, say "designed so only you hold the keys".

---

## 11. Watch list: what would change the picture

| Watch | Why it matters | Where |
|---|---|---|
| Home Assistant adds per-action approval or a general app platform | Removes our clearest AI difference for households | groups/smart-home-and-iot.md |
| Canonical ships opt-in agentic tools (26.10 or 27.04) with an approval model | A big vendor takes the "AI asks first" story | groups/ubuntu-and-canonical.md |
| NOMAD adds an image, a login or A/B updates | Closes the field gap to the gate alone | groups/offgrid-and-tactical.md |
| Omarchy adds an AI gate, a home-box edition or an image model | Money plus creators in our lane | groups/arch-and-omarchy.md |
| umbrelOS 2.1 reproducible builds go stable; per-agent tokens confirmed | Raises the trust bar for home boxes | groups/home-server-os.md |
| OpenTAKServer picks MeshCore (issue #459); TAK Server ready-made image | Decides the radio default; a TAK-native rival appears | groups/offgrid-and-tactical.md |
| Android developer verification goes global in 2027 | Our sideloaded phone app may need a store path | https://developer.android.com/developer-verification |
| ChromeOS merges into Android; Flex fate | If Flex ends, the old-PC market opens | groups/big-platforms.md |
| Secure Boot certificate change (Microsoft 2011 cert expired 2026-06-27) | Can break TPM unlock on first boot | https://www.redhat.com/en/blog/expiration-secure-boot-signing-certificates-2026 |
| Red Hat sealed images reach Rocky/Alma | A free sealed-image rival | groups/enterprise-linux.md |
| Memory and hardware prices (DGX Spark 3,999 to 4,699 in 2026) | Strengthens "runs on what you own" | groups/ai-native-boxes.md |
| TUXEDO's Debian move ships | Partner lead; proves Debian for hardware makers | groups/ubuntu-based-desktops.md |

---

## 12. Open questions for the founder (with a recommendation each)

| # | Question | Recommendation |
|---|---|---|
| 1 | When do we run the YubiKey rehearsal and ceremony (Step 5)? | **As soon as possible, before any public claim.** Patterns 1 and 8, every paid option and every trust line wait on it. Rehearse a lost-key case first. |
| 2 | Lead market for launch: household, field team, or tinkerer? | **Lead with the household box that keeps working with the internet gone**, and make one field proof (a dot in iTAK, two MeshCore radios) the headline demo. Do not fight Omarchy on laptops. |
| 3 | Should we publish a support clock tied to Debian 13 dates (security to 2028-08-10, LTS to 2030-06-30), with no account needed for fixes? | **Yes.** It answers Ubuntu's 10 to 15 years honestly. Any paid long-life tier is optional on top. |
| 4 | Do we approve an opt-in newer-kernel track from Debian backports? | **Yes, as an A/B board flavour**, after confirming backports security cadence. It is the Debian answer to Ubuntu HWE. |
| 5 | Are OS updates always owner-approved, or automatic inside an owner-set window? | **Owner approval by default; owner may set a window.** This also covers the risk of signing keys in GitHub. |
| 6 | Is a NOMAD-style offline content kit a first-class OneMind kit? | **Yes, one signed pilot kit** (map region + Kiwix medical + small open model). This touches D-041 kits; it does not reopen it. |
| 7 | Do we talk to hardware partners (TUXEDO, UGREEN) after G1? | **Yes, one ask each:** "test and ship our image on one model". This uses D-001's OEM line. |
| 8 | Do we write the pro/open ADR now? | **Yes, before any paid feature.** Proposed first paid items: a preinstalled box, a yearly support plan, and an optional relay. Add "no nag screens, updates never stop if you stop paying". |
| 9 | Are NVIDIA driver modules signed with the owner's key under Secure Boot? | **Test signed boot with the NVIDIA board on a real machine before the ceremony**, then decide. |
| 10 | How do we word the AI promise given D-027 pre-approvals? | **"The AI changes nothing without a person's yes; you can give that yes in advance, scoped, time-limited and revocable."** |
| 11 | Community home and creator? | **One room (Matrix or Discord), a fixed monthly changelog, one creator relationship** after the first signed release. Names are not researched (gap). |

**Decision conflicts flagged (not reopened):** none contradict a locked decision. Three notes. D-013's Pi 5 bootc test could still feed back into D-007 (hardware-enablement). The smart-home file flags D-011's Zigbee/Matter deferral as possibly stale, while D-024 already moved LoRa forward. D-044 "no Tailscale" means no Tailscale *servers*, because the daemon uses the open tsnet library (enterprise-linux).

**Gaps in this map:** No measured patch speed for anyone. Several prices are UNVERIFIED (Umbrel, HexOS, UGREEN, Foundries, Ubuntu Core). Creator names are not researched. The Olares MD5 claim comes from the 2026-11-10 teardown and was not re-checked. STATUS.md is two weeks old. Recheck all of these before any of them goes outside the team.

---

## Known gaps and corrections (2026-12-07)

A completeness check was run after this map was written. Full detail and URLs are in [`CRITIC.md`](CRITIC.md).
- **Ubuntu 26.10 has shipped** (2026-10-15, Linux 7.3, a preview of local dictation, no agent features in the release notes: https://documentation.ubuntu.com/release-notes/26.10/). Sections 4, 9 and 11 treat it as future. Ubuntu's newest kernel now matches our backports option (7.3.4).
- **Corrections:** the Olares sale price of USD 4,699 ended 2026-12-02 (quote a range and recheck). CasaOS has had no *release* since 2024-12-19, but commits continue. Cite Microsoft (not Red Hat) for the 2026-06-27 Secure Boot date. Omarchy's repo is now `omacom/omarchy`, and StartOS's is `Start9Labs/start-technologies`. 16 of 22 re-checked claims were exact.
- **Our repo is ahead of this map in places:** UPS shutdown with `nut` is built (pattern 15 is wrong), and a `rpi5` board, Kanidm provisioning, offline map packs, the TAK bridge and the approval card all exist in code. Treat them as "built, not proven", never "shipped". STATUS.md (2026-11-21) is stale.
- **Overstated in section 6:** the printed recovery kit (the kit chain still needs work); "no camp ships open firmware" (PureOS, Trisquel and Guix do; our edge is the switch plus the build proof); "nobody has per-action approval" (Viam, Formant and Foxglove do in robotics; say "no home or desktop OS we checked").
- **Contradictions:** Olares threat is 3.5 vs 4, Olares price 4,699 vs 4,999, and Ubuntu Core threat 3 vs 4.
- **About 28 players not profiled:** most important are EmComm Tools (Ubuntu emergency-radio OS), Nextcloud (agent that acts), Coolify, Nitrux (immutable Debian), Armbian/DietPi (ARM reach), the national OSes (Astra, Kylin, Pardus, EU OS), Jolla Mind2, Zettlab, the Pi AI HAT+ 2, Bitchat and Persistent Systems MPU5 (OS + mesh + TAK in one radio).
