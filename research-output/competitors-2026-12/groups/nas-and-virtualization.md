<!-- SPDX-License-Identifier: Apache-2.0 -->
# Competitor group: NAS and virtualization platforms

**Read on:** 2026-12-07. **Group:** TrueNAS, Unraid, Proxmox VE and Backup Server, Synology DSM, QNAP QTS/QuTS, UGREEN UGOS Pro, XCP-ng, Harvester.
**Builds on:** `research-output/02-competitors/` (older teardowns of TrueNAS, Unraid, Proxmox, Synology dated 2026-11-11, plus `MATRIX.md`). This file updates them; it does not repeat their deep dives. Cited as "earlier file".
**Locked decisions respected:** D-007 (Debian 13 base). No conflict found.

> ### The answer first
> 1. **Nobody in this group is the same product as OneMind.** They are storage and virtual-machine (VM, a pretend computer inside a real one) tools for an administrator. None has a gateway where AI needs human approval, a phone twin, an offline map or mesh/TAK.
> 2. **The real overlap is "the box in the closet".** TrueNAS, Unraid, UGREEN, Synology and QNAP all sell or run the home server box that OneMind wants to be. Their buyers are the people we want.
> 3. **Two of them are on our exact base.** Proxmox VE 9 is Debian 13 "Trixie"; UGOS Pro is Debian-based (version not confirmed). TrueNAS is Debian-based too. Debian as an appliance base is proven.
> 4. **Their weak spot is updates.** No one here ships signed, automatic A/B updates with a health-gated rollback as a home feature. TrueNAS and Unraid roll back by hand; Proxmox has no rollback; Synology never downgrades (earlier file). This is our clearest, provable edge.
> 5. **Their strong spot is hardware and maturity.** Proxmox ships Linux 7.0/7.3 kernels on day one; UGREEN and QNAP sell AI-ready hardware; Unraid and TrueNAS have huge communities. We cannot match that for years.
> 6. **Highest threats: TrueNAS (3.5) and Proxmox (3.5).** Both are free, Debian-based, trusted, and each just added what OneMind sells (containers, GPU, S3, central management).

Terms (first use): **NAS** = network storage box. **ZFS** = a file system that checks data integrity and takes snapshots. **Hypervisor** = software that runs VMs. **LXC** = light Linux containers. **NPU** = AI chip. **TOPS** = AI speed unit. **HCL** = hardware compatibility list. **A/B update** = two OS copies, so a bad update can be undone.

---

## 1. TrueNAS (Community Edition, formerly SCALE)

**What it is.** The best-known free NAS operating system, Debian-based, built around ZFS, with apps (Docker), VMs and LXC containers.
**Maker and money.** iXsystems sells TrueNAS-branded hardware, enterprise support and services; the software is free. Roadmap names new hardware (R60, H-Series) and paid "TrueNAS Connect Plus (Q1 launch) / Business (Q2 launch)" tiers ([2026 plans](https://www.truenas.com/blog/truenas-plans-for-2026), read 2026-12-07).
**Base OS and build.** Debian-derived, one image, no `apt` for users; update goes into a new ZFS boot environment (a bootable older copy) with manual rollback; update client checks checksums, not signatures; no host Secure Boot (all from earlier file, `truenas-scale.md`, 2026-11-11, not re-verified today). Debian version of 27-RC.1 is not stated on the [27 notes](https://www.truenas.com/docs/scale/27/gettingstarted/versionnotes/): UNVERIFIED (earlier file says next major moves to Debian 13).
**Hardware.** Kernel 6.18.52, OpenZFS 2.4.4, NVIDIA driver 580.173.02 (Turing and newer only; Pascal, Maxwell, Volta dropped) ([27 notes](https://www.truenas.com/docs/scale/27/gettingstarted/versionnotes/)). x86 only, no Raspberry Pi/Jetson (earlier file). Published minimum/recommended RAM: UNVERIFIED today (hardware guide page did not load); older file has it. Sells own rack systems.
**Apps.** Docker Compose-based app catalogue (moved off k3s in 2024, earlier file); apps have their own release cycle. App count: UNVERIFIED.
**AI.** None shipped in the OS (27 notes have no AI section). Marketing pushes the R60 for AI workloads (400GbE, RDMA) as hardware, announced. GPU passthrough to containers is new in 27-RC.1.
**Offline/sovereignty.** Runs offline; no account needed for the OS. TrueNAS Connect is an optional cloud/remote service. Telemetry: UNVERIFIED. Owner holds data; no owner-held update keys.
**Security/privacy.** Local accounts, 2FA, ransomware detection listed as a TrueNAS 26 (now 27) beta item ([2026 plans](https://www.truenas.com/blog/truenas-plans-for-2026)); REST API removed in 27 ([27 notes](https://www.truenas.com/docs/scale/27/gettingstarted/versionnotes/)). 25.10.5 and .6 were mostly CVE fixes ([25.10.6](https://www.truenas.com/blog/truenas-25-10-6-truckload-security-vulnerabilities/)).
**Community.** Large forum; about 12 core accounts and about 1,445 middleware commits a year (earlier file). 
**Licence.** Middleware repo is LGPL-3.0, plus a separate `LICENSE.IX` file ([repo](https://github.com/truenas/middleware), read 2026-12-07); the Linux/Debian parts keep their own GPL licences. Repo stars 2.6k. **Price.** Free; hardware and support paid.
**Love.** Data integrity (ZFS), free, serious features, strong forum.
**Complain.** Upgrades breaking boots: [crash at boot after upgrade](https://forums.truenas.com/t/crashes-at-boot-right-after-upgrade/67116), [won't boot up](https://forums.truenas.com/t/truenas-wont-boot-up/66410); VM-in-Proxmox boot failures after 25.10.x ([example](https://forums.truenas.com/t/25-10-4-kernel-6-12-91-fails-to-boot-in-proxmox-vm-virtio-scsi-disk-not-detected/66439)); 27 removes VMs made on the old Instances screen in 25.04.0/25.04.1 (not auto-migrated; disks stay on the pool).
**Latest.** CORRECTED: the [download page](https://www.truenas.com/download-truenas-community-edition/) (read 2026-12-07) lists **25.10.8** as the non-RC build (release date UNVERIFIED; 25.10.6 was 2026-08-12 per the [forum](https://forums.truenas.com/t/truenas-25-10-6-is-now-available/67423/1), 25.10.7 and .8 came after). 27-RC.1 (a test build, not for production) was released 2026-10-06 per the [27 notes](https://www.truenas.com/docs/scale/27/gettingstarted/versionnotes/); it is the former "TrueNAS 26", renamed to 27. Stable "expected December" is a Phoronix claim (UNVERIFIED, page not readable); no stable 27.0 found as of 2026-12-07.

## 2. Unraid

**What it is.** Paid home server OS that lets you mix different-size disks in one pool, with Docker apps and VMs. Very popular with hobbyists.
**Maker and money.** Lime Technology; sells licences. Headcount UNVERIFIED; "over 500k users" is a secondary claim, UNVERIFIED (not re-found on a primary page 2026-12-07).
**Base OS and build.** Slackware-derived (inferred, earlier file); loaded into RAM from a USB stick, with internal boot added in 7.3. 7.3.0 (2026-05-12) moves licence keys to TPM where possible and warns you not to roll back to 7.2.6 or earlier after enabling internal boot or TPM licensing ([release notes](https://docs.unraid.net/unraid-os/release-notes/7.3.0/)). Update: file swap, one previous version kept, manual downgrade; no signature found (earlier file).
**Hardware.** x86-64; no published HCL; kernel 6.18.29-Unraid; Strix Point iGPU supported in Docker ([7.3.0](https://docs.unraid.net/unraid-os/release-notes/7.3.0/)). Old machines work well (reputation, UNVERIFIED as a spec). ARM: UNVERIFIED.
**Apps.** Docker templates plus a large community app store ("Community Apps"); plugins; VMs via QEMU 10.2 / libvirt 12.2. Counts UNVERIFIED.
**AI.** None shipped by Unraid; users run Ollama etc. in containers. Not confirmed from a primary source.
**Offline/sovereignty.** Needs a paid key, tied to the boot device; whether an internet check is needed at boot is not stated on the [buy page](https://account.unraid.net/buy) or 7.3.0 notes: UNVERIFIED. Account for buying/key management. Telemetry UNVERIFIED.
**Security.** 7.3.0 patched two kernel privilege-escalation bugs and hardened the web UI ([notes](https://docs.unraid.net/unraid-os/release-notes/7.3.0/)). 7.2.8 (2026-07-29, kernel 6.12) was a security-focused patch for the older 7.2 line ([blog](https://unraid.net/blog/unraid-7-2-8)); newer lines exist, see Latest.
**Community.** Large forum and plugin scene; star count UNVERIFIED.
**Licence.** Proprietary OS; web UI and API GPL-2.0 (earlier file).
**Price (read 2026-12-07 at [buy page](https://account.unraid.net/buy)).** Starter $49 (6 disks, 1 year of updates); Unleashed $109 (unlimited, 1 year); Lifetime $249 (unlimited, lifetime). Licence perpetual.
**Love.** Mixed disks, easy Docker, huge app library, one-time price.
**Complain.** Paid and closed; the move from lifetime-for-all to yearly updates (price history UNVERIFIED here); licence/boot-device coupling and the new "no rollback after TPM" rule. Forum thread links: UNVERIFIED (not found in this pass).
**Latest.** CORRECTED ([Unraid blog](https://unraid.net/blog), read 2026-12-07): **7.4.1 and 7.3.6 both on 2026-11-20**; 7.4.0 stable on 2026-11-10 (kernel 6.18.60); 7.3.0 was 2026-05-12. The old "7.4.0-beta.1" and "latest 7.2.8" statements were wrong or stale.

## 3. Proxmox VE (with Proxmox Backup Server)

**What it is.** Free, open-source platform to run VMs and LXC containers on one server or a cluster, with a web UI. Backup Server is its companion for deduplicated backups.
**Maker and money.** Proxmox Server Solutions GmbH (Austria); sells support subscriptions, not features.
**Base OS and build.** Debian 13.8 "Trixie" plus its own packages and kernel; ordinary `apt` upgrades; no second OS copy and no automatic rollback (earlier file: only "boot the previous kernel"); Secure Boot on x86 since 8.1 (earlier file). Source: [Proxmox VE roadmap](https://pve.proxmox.com/wiki/Roadmap) (read directly 2026-12-07: 9.3, 2026-11-25, Debian 13.8, kernel 7.0 default, 7.3 opt-in, QEMU 11.1, LXC 7.0, ZFS 2.4 all confirmed).
**Hardware.** 9.3 (2026-11-25): QEMU 11.1, LXC 7.0, ZFS 2.4, Linux 7.0 default and 7.3 opt-in kernel. Arm64 edition in 9.2 era (earlier file). Published minimum specs: UNVERIFIED today (older file has them). Excellent old and new hardware coverage; NVIDIA vGPU/passthrough supported by the community, specifics UNVERIFIED.
**Apps.** Not an app store: you create VMs and LXC containers; community helper scripts (third party). OCI images as app source (earlier file). Count n/a.
**AI.** None shipped. Users pass GPUs to a VM and run their own stack.
**Offline/sovereignty.** Fully works offline; no account to run; the paid enterprise repository needs a subscription key. Telemetry UNVERIFIED. Owner holds everything; no vendor lock.
**Security.** Roles, 2FA, firewall, Secure Boot. Version 8 reached end of life in August 2026 ([forum notice](https://forum.proxmox.com/threads/proxmox-virtual-environment-9-3-released.187800/post-876760)).
**Community.** Very large forum; "1.5M hosts" is a self-reported figure from the earlier file, UNVERIFIED today (the overview page gives no count). Stars UNVERIFIED today.
**Licence.** AGPL-3.0-or-later for VE (confirmed in the pve-manager [copyright file](https://git.proxmox.com/?p=pve-manager.git;a=blob_plain;f=debian/copyright)) and Datacenter Manager (press release above); Backup Server licence not re-read (heise says AGPL).
**Price (read 2026-12-07 at the [pricing page](https://www.proxmox.com/en/products/proxmox-virtual-environment/pricing)).** Per CPU socket per year: Community EUR 120, Basic 370, Standard 550, Premium 1,100, net of VAT. Everything is usable free without a subscription.
**Love.** Free and complete; huge community; works on anything; one tool for VMs and containers.
**Complain.** [Major issues after upgrade 8 to 9](https://forum.proxmox.com/posts/871087/); the "no-subscription" nag; passthrough breaking after kernel changes ([TrueNAS VM won't start after 9.x upgrade](https://forum.proxmox.com/threads/after-upgrading-from-9-0-and-9-1-vm-truenas-wont-start.178684/)).
**Latest.** VE 9.3 (2026-11-25); PBS 4.2 (2026-04-29, Debian 13.4, Linux 7.0; [PBS roadmap](https://pbs.proxmox.com/wiki/index.php/Roadmap)); CORRECTED from "4.1"; Datacenter Manager 1.0 (2025-12-04, AGPLv3, confirmed on the [Proxmox press release](https://www.proxmox.com/en/about/company-details/press-releases/proxmox-datacenter-manager-1-0)); later versions not checked.

## 4. Synology DSM

**What it is.** The market-leading polished home/small-business NAS OS, sold only on Synology hardware.
**Maker and money.** Synology Inc. (Taiwan); money comes from hardware, plus cloud services (C2) and licences for some packages.
**Base OS and build.** Closed Linux distribution, per-platform kernels, GPL source published per version; vendor-staged updates, postpone up to 28 days, never downgrade; package signing removed in DSM 7 (all earlier file).
**Hardware.** Runs only on Synology boxes. Drive policy: 2025 Plus/Value/J models first restricted third-party drives; DSM 7.3 (released 2025-10-08) restored third-party drives, with M.2 pools still needing listed drives ([Synology notice](https://www.synology.com/en-us/DSM73), [Tom's Hardware](https://www.tomshardware.com/pc-components/nas/synology-walks-back-controversial-compatibility-policy-for-2025-nas-units-third-party-hdd-and-ssd-support-returns-with-diskstation-manager-7-3-update)). Minimum specs n/a. GPU/NVIDIA: UNVERIFIED.
**Apps.** Package Center with first-party suites (Photos, Drive, Surveillance, Active Backup) and some third party; Container Manager (Docker). Count UNVERIFIED.
**AI.** "Synology AI Console" is shipped: cloud AI providers with local data masking; Synology's press release says 430,000+ systems since August 2025 (vendor claim, via [search result of its DSM 7.3 press release](https://www.synology.com/en-us/company/news/article/dsm73/), not on the DSM73 page itself). CORRECTED: the [DSM73 page](https://www.synology.com/en-us/DSM73) says AI Console 1.2.0 supports OpenAI-compatible APIs and local on-device LLMs, so "local models: not found" was wrong.
**Offline/sovereignty.** Works offline; account (QuickConnect/Synology Account) needed for remote and some features; telemetry UNVERIFIED; vendor holds the OS keys.
**Security.** Hardened but closed; ransomware targets exist (UNVERIFIED here). Auto-update default.
**Community.** Big forum and Reddit; no code to extend.
**Licence.** Proprietary plus GPL source offer. **Price.** Hardware-bound.
**Love.** Polish, reliability, photo/drive/backup apps that "just work".
**Complain.** Drive lock-in reversed only after a backlash ([Tom's Hardware](https://www.tomshardware.com/pc-components/nas/synology-walks-back-controversial-compatibility-policy-for-2025-nas-units-third-party-hdd-and-ssd-support-returns-with-diskstation-manager-7-3-update)); weak hardware for the price (reviewer view; UNVERIFIED as a fact); no downgrade.
**Latest.** DSM 7.3, 2025-10-08; later 7.3.x builds not checked (UNVERIFIED).

## 5. QNAP QTS / QuTS hero

**What it is.** Feature-heavy NAS OS on QNAP hardware; QTS uses a standard file system, QuTS hero uses ZFS.
**Maker and money.** QNAP Systems (Taiwan); hardware plus licences and a growing "edge AI server" line.
**Base OS and build.** Closed Linux; build and signing details UNVERIFIED.
**Hardware.** QNAP boxes only; AI servers have NVIDIA RTX GPUs or Intel NPUs. QAI-h1290FX pitched for private LLMs, with native GPU access in containers and VM passthrough ([QNAP news](https://www.qnap.com/en/news/2026/qnap-unveils-qai-h1290fx-a-breakthrough-edge-ai-storage-server-for-private-llm-and-generative-ai-workloads)). TVS-AIh1688ATX markets 36 TOPS ([QNAP](https://www.qnap.com/en/news/2025/qnap-launches-tvs-aih1688atx-ai-nas-with-36-tops-for-ai-and-virtualization)).
**Apps.** App Center, Container Station, Virtualization Station; count UNVERIFIED.
**AI.** Announced more than shipped: QuTS hero h6.1.0 public beta (October 2026) adds "AI Service Center" (runs models on CPU, iGPU, NPU or discrete GPU, plus cloud services) and a "QuAgent" chat assistant that can check status, handle files and set schedules ([release note](https://www.qnap.com/th-th/release-notes/quts_hero/h6.1.0.3656/20261023), dated 2026-10-24). CORRECTED: the 16 GB GPU need applies only to Qsirch semantic search. Public beta, not final.
**Offline/sovereignty.** Works offline; myQNAP account for cloud features; telemetry UNVERIFIED.
**Security.** Frequent advisories: June 2026 [QSA-26-10](https://www.qnap.com/zh-hk/security-advisory/qsa-26-10) (one flaw reachable without login, per [Notebookcheck](https://notebookcheck.net/qnap-fixes-14-nas-security-flaws-and-recommends-updating-qts-and-quts.1330831.0.html)); fake Qfinder Pro sites warning. History of ransomware attacks (UNVERIFIED in this pass).
**Community.** Medium; closed. **Licence.** Proprietary plus GPL source offer (UNVERIFIED). **Price.** Hardware-bound.
**Love.** Hardware choice, ports (10/25GbE, PCIe), ZFS option, edge-AI boxes.
**Complain.** Security record and patch churn (advisories above); cluttered UI (opinion, UNVERIFIED with source).
**Latest.** QuTS hero h6.0 official 2026-05-29 (UNVERIFIED, not re-read); h6.1.0 public beta 2026-10-24.

## 6. UGREEN UGOS Pro

**What it is.** The fast-growing consumer NAS brand, with its own Debian-based OS, strong hardware per dollar and a simple phone app.
**Maker and money.** UGREEN (consumer electronics, China); money from hardware.
**Base OS and build.** Debian-based; the [Debian wiki](https://wiki.debian.org/InstallingDebianOn/Ugreen) says only "based on Debian"; the Debian 12 version is UNVERIFIED. Update/signing/rollback: UNVERIFIED.
**Hardware.** Intel/AMD x86 boxes; iDX6011 Pro (Core Ultra, about 96 TOPS combined CPU+GPU+NPU) USD 999 to 1,559 (UNVERIFIED: [NASCompares](https://nascompares.com/review/ugreen-idx6011-pro-ai-nas-review-real-retail-local-ai-nas/) returned 403 on 2026-12-07; figures are from a search snippet); DXP4800GT (AMD) revealed at Computex 2026. Open BIOS: you can install TrueNAS or Unraid; the Debian wiki confirms UGREEN officially allows other OSes without voiding the warranty (tested: DXP2800, DXP4800, DXP8800 Plus); the "no support" part is UNVERIFIED ([guides](https://nascompares.com/guide/truenas-on-a-ugreen-nas-installation-guide/)).
**Apps.** Docker, VMs, small first-party app set (Photos with AI sorting); reviewers call the app library limited ([Cult of Mac](https://www.cultofmac.com/reviews/ugreen-dxp4800-pro-nas-review)).
**AI.** Shipped but modest: photo/video recognition and semantic image search, on-device. NASCompares says the AI layer "still feels developing". General local LLM chat: UNVERIFIED.
**Offline/sovereignty.** UNVERIFIED (account/relay model for remote access not checked).
**Security.** 2FA listed; native volume encryption reported missing ([Techreviewer](https://en.techreviewer.de/ugreen-nasync-idx6011-pro-test/)).
**Community.** Growing; forum size UNVERIFIED. **Licence.** Proprietary on Debian; GPL source publication UNVERIFIED. **Price.** Hardware-bound.
**Love.** Specs per dollar, easy setup, freedom to install another OS.
**Complain.** Immature software, thin app store, no encryption, boot-order quirks when installing other OSes ([TrueNAS forum](https://forums.truenas.com/t/trouble-booting-truenas-on-ugreen-dxp2800-stuck-on-bios/60079)).
**Latest.** UGOS Pro version/date UNVERIFIED.

## 7. XCP-ng (Xen Orchestra)

**What it is.** Free open-source hypervisor (Xen-based), the community answer to Citrix XenServer, managed by Xen Orchestra.
**Maker and money.** Vates (France) sponsors the project and sells Xen Orchestra support and appliances; the 2024 launch said products were consolidated into one offer with no per-socket or per-core pricing ([release blog](https://xcp-ng.org/blog/2024/10/07/xcp-ng-8-3/)). Current tier prices: UNVERIFIED.
**Base OS and build.** CentOS 7 control domain with backported security fixes, Xen 4.17.5, Linux 4.19 ([8.3 page](https://docs.xcp-ng.org/releases/release-8-3)). Image/package: RPM-based; rollback model UNVERIFIED. Guest UEFI Secure Boot supported; host Secure Boot not addressed.
**Hardware.** HCL based on XenServer's, minus hardware needing proprietary parts; server-class focus; ARM/NVIDIA UNVERIFIED.
**Apps.** None; you run VMs. **AI.** None.
**Offline/sovereignty.** Works offline; no account for the hypervisor.
**Security.** Xen isolation is a real strength; an old base (CentOS 7, kernel 4.19) is a visible weakness.
**Community.** Active forum; stars UNVERIFIED. **Licence.** GPL-2.0 ([xcp-ng/xcp repo](https://github.com/xcp-ng/xcp), read 2026-12-07; 1.6k stars). **Price.** Free; support paid.
**Love.** Open, VMware alternative, Xen Orchestra UI.
**Complain.** Dated base OS; small hardware coverage. Forum links: UNVERIFIED.
**Latest.** 8.3 LTS (released 2024-10-07, LTS from 2025-06-16; docs updated 2026-10-11) ([LTS post](https://xcp-ng.org/blog/2025/06/16/xcp-ng-8-3-is-now-lts/)).

## 8. Harvester (SUSE Virtualization)

**What it is.** Open-source "VMs on Kubernetes" platform for clusters, from SUSE/Rancher.
**Maker and money.** SUSE; sells support with Rancher.
**Base OS and build.** SLE Micro 6.1 (image-based, immutable) since 1.7 ([SUSE](https://www.suse.com/c/suse-virtualization-harvester-v1-7-0-release)); pausable node upgrades. Signing/rollback details UNVERIFIED.
**Hardware.** Data-centre class (cluster of nodes); minimums UNVERIFIED. NVIDIA MIG vGPU on A100/H100/H200.
**Apps.** Runs VMs and a Kubernetes layer; no app store. **AI.** None; GPU slicing only.
**Offline/sovereignty.** Air-gapped installs possible (UNVERIFIED here); no outside account for community use.
**Security.** Immutable OS; managed through Rancher 2.13 for v1.7 ([support matrix](https://www.suse.com/de-de/suse-harvester/support-matrix/all-supported-versions/harvester-v1-7-x)).
**Community.** Small compared with Proxmox; stars UNVERIFIED. **Licence.** Apache-2.0 ([repo](https://github.com/harvester/harvester), read 2026-12-07; 5.3k stars). **Price.** Free; support paid (amounts UNVERIFIED).
**Love / Complain.** Not collected from primary threads: UNVERIFIED.
**Latest.** CORRECTED ([GitHub releases](https://github.com/harvester/harvester/releases), read 2026-12-07): **v1.9.1 stable (2026-11-10)**; v1.10.0 release candidates (rc4 on 2026-11-28) are not for upgrade. The 1.7 / SLE Micro 6.1 base above describes an older line; the base of 1.9 was not checked (UNVERIFIED).

---

## 9. Comparison table

| Product | Base | Updates and rollback | Hardware | Apps | AI shipped | Offline and account | Licence | Price | Threat |
|---|---|---|---|---|---|---|---|---|---|
| TrueNAS CE 25.10 / 27-RC | Debian | ZFS boot environments, manual | x86, own kernel 6.18 | Docker catalogue | None | Offline, no account | GPL/LGPL-3.0 | Free | 3.5 |
| Unraid 7.4.1 | Slackware-derived | File swap, manual; no rollback after TPM | x86 | Docker + big community store | None | Paid key; internet check unknown | Proprietary | $49/$109/$249 | 3 |
| Proxmox VE 9.3 | Debian 13.8 | `apt`, no rollback | Any x86, arm64 | VMs/LXC, no store | None | Offline, no account | AGPL-3.0 | Free; EUR 120-1,100/socket | 3.5 |
| Synology DSM 7.3 | Closed Linux | Staged, no downgrade | Own boxes | Package Center | AI Console (cloud + local LLM option) | Offline; account for remote | Proprietary | Hardware | 3 |
| QNAP QuTS hero h6 | Closed Linux | UNVERIFIED | Own boxes, GPU/NPU | App Center | Beta | Offline; account for cloud | Proprietary | Hardware | 2.5 |
| UGREEN UGOS Pro | Debian-based | UNVERIFIED | Own boxes, open BIOS | Docker, small | Photo AI | UNVERIFIED | Proprietary | Hardware | 3 |
| XCP-ng 8.3 | CentOS 7 | UNVERIFIED | Server HCL | None | None | Offline | GPL-2.0 | Free | 1 |
| Harvester 1.9.1 | SLE Micro (1.7 line: 6.1; 1.9 UNVERIFIED) | Pausable node upgrades | Cluster servers | None | None | UNVERIFIED | Apache-2.0 | Free | 1 |

## 10. Patterns worth taking (patterns only, never code)

1. **Per-socket support, all features free (Proxmox).** [Pricing page](https://www.proxmox.com/en/products/proxmox-virtual-environment/pricing). Fits a sovereign story: nobody is locked out; money comes from stable updates and help.
2. **Central manager across boxes (Proxmox Datacenter Manager).** [heise](https://heise.de/-11104601). For a family or team with several boxes: one screen for all.
3. **Backup as a first-class product (Proxmox Backup Server, Synology Active Backup).** Dedup, verify, restore tests. We have restic; copy the "prove the restore works" screen.
4. **Pausable, staged upgrades (Harvester, Synology).** [SUSE](https://www.suse.com/c/suse-virtualization-harvester-v1-7-0-release); Synology postponement (earlier file). Offer "hold this update for 28 days" next to automatic health-gated updates.
5. **Open BIOS and "install anything" (UGREEN).** [Debian wiki](https://wiki.debian.org/InstallingDebianOn/Ugreen). Our image must install cleanly on third-party boxes; publish a compatibility list that includes UGREEN and QNAP x86 boxes.
6. **A hardware-ready kernel track (Proxmox 7.0 default, 7.3 opt-in).** [9.3 release](https://proxmox.com/en/about/company-details/press-releases/proxmox-virtual-environment-9-3). This answers the Ubuntu-style "modern hardware" gap: an opt-in newer kernel on Debian. Debian native first: check Debian backports before building our own.
7. **TPM-bound licence/identity (Unraid 7.3).** [notes](https://docs.unraid.net/unraid-os/release-notes/7.3.0/). Lesson to take: tie the box identity to the TPM. Lesson to avoid: it removed their rollback path.
8. **Wizard-first onboarding (Unraid 7.3, UGREEN).** Recovery kit and key creation should sit in the same first-run wizard.
9. **Local data masking before any cloud AI (Synology AI Console).** [DSM 7.3](https://www.synology.com/en-us/DSM73). Our gateway can show exactly what leaves the box, with human approval.
10. **GPU into containers, plus slicing (TrueNAS 27, QNAP, Harvester MIG).** Plan a "GPU for apps" setting with clear NVIDIA-generation limits (TrueNAS drops Pascal/Maxwell/Volta).

## 11. Where OneMind is already stronger (checked against the repo)

Status source: `docs/leap/STATUS.md` (last generated 2026-11-21; states are fragment declarations, not audited), and the merged foundation list in it. Anything not in that list is not claimed here.

| Claim | Repo evidence | Against whom |
|---|---|---|
| Debian 13 A/B image with RAUC and a health gate, QEMU boot battery (DOWNGRADED: "signed" removed; release signing and the key ceremony are still pending, `os/secureboot/RELEASE-SIGNING.md`) | PR #10 `build/core-v0` merged 2026-11-12 (STATUS "Already merged"); `os/rauc`, `os/rootfs` exist in the repo | None found with a home-feature automatic health-gated rollback among the products checked; not proven for Harvester or QNAP (UNVERIFIED) |
| Updater with TUF-verified metadata and a restic snapshot before update | PR #15 `feat/onemindd-updater` merged; OS-UPDATER row done | TrueNAS (checksum only), Unraid (no signature), Proxmox (apt) |
| Gateway where agents need owner approval, audit chain, scan gate for apps | PRs #9 and #24 merged; W2-GW done | Everyone: no competitor above was found with an approval gateway for AI (DOWNGRADED: QNAP QuAgent and Synology AI Console were only read from release notes, so "none" is not proven) |
| App pipeline with scan record and gate | PR #25 W2-PIPE done | Unraid/Synology/QNAP stores (no comparable scan gate found, UNVERIFIED) |

Note: STATUS row CORE-UPDATE-6 (health-gated app updates with snapshot and revert) is still `todo`; the health gate claimed above is for the OS image only. The STATUS file is from 2026-11-21 and later merges are not reflected here.

Not claimed because not proved in this pass: Secure Boot on the box, the ceremony-signed release (still pending per project notes), phone/offline map being shipped. Treat those as plans.

## 12. Where they are ahead of us (honest)

- **Maturity and trust.** Proxmox: about 20 years (UNVERIFIED age) and self-reported 1.5M hosts (UNVERIFIED); Synology/QNAP: millions of boxes; Unraid and TrueNAS: big forums with years of fixes.
- **Storage depth.** ZFS (TrueNAS, QNAP hero), Unraid's mixed-disk pool, Synology's backup suite. OneMind has restic, not a full storage layer.
- **Virtualization.** Proxmox clusters, live migration, SAN support (9.3). Not our goal, but users compare.
- **Hardware.** Day-one kernels (Proxmox 7.0/7.3), NPU/GPU boxes (QNAP, UGREEN). This is the "Ubuntu-style" modern-hardware ground.
- **Shipped AI hardware.** QNAP and UGREEN sell AI boxes now; their software is shaky, but the boxes exist.
- **Polish for non-technical buyers.** Synology DSM and UGOS Pro apps already work for families.
- **Support channels.** Paid tickets, resellers, retail shelves.

## 13. Threat ratings (0 = none, 5 = serious)

| Product | Rating | One line |
|---|---|---|
| TrueNAS | 3.5 | Free, Debian, trusted, adding containers, GPU and S3; if iX adds approvals and AI it overlaps us. |
| Proxmox VE/PBS | 3.5 | Same Debian 13 base, free, best hardware cadence, becoming the default "serious home lab"; but no family experience. |
| Unraid | 3 | Hobbyist home-server leader with big app store; closed and paid, weak rollback. |
| Synology | 3 | Best consumer polish and a shipped AI console; closed, hardware-bound. |
| UGREEN | 3 | Fast-growing cheap hardware on Debian that accepts other OSes; also a place where we could ship. |
| QNAP | 2.5 | Aggressive AI hardware, but security record and beta AI. |
| XCP-ng | 1 | Server hypervisor with old base; different buyer. |
| Harvester | 1 | Cluster product for companies; different buyer. |

## 14. What to watch next year

1. **TrueNAS 27 stable (expected December 2026, per Phoronix) and its first "AI" feature.** Also whether its Debian base is 13.
2. **Proxmox 9.x roadmap:** any single-box simplified edition, any rollback feature, container-native app flow. Proxmox 9.3 shows OCI app direction (earlier file).
3. **UGREEN UGOS Pro updates:** encryption, app store, AI models, GPL source; and whether UGREEN opens a developer program.
4. **QNAP h6.1 final:** does "AI Service Center" and "QuAgent" ship, and with which model licences.
5. **Synology AI Console local-model support (1.2.0 claims it; check what hardware and models).**
6. **Unraid 7.4.x (now stable) and TPM licensing:** how internet checks and rollback rules settle.
7. **Hardware makers certifying third-party OSes:** a UGREEN/QNAP x86 certification path is a fast route to our first hardware partner.
8. **Kernel cadence:** Proxmox's 7.3 opt-in kernel versus Debian 13 stock kernel; our hardware-support story depends on how we offer newer kernels.

## 15. Unverified list (to check next)

TrueNAS Debian base for 27, hardware minimums, 25.10.8 date; Unraid internet-check at boot and complaint threads; Synology hardware specs, NVIDIA support, latest 7.3.x; QNAP licence, base OS, price; UGREEN update/signing model, offline behaviour, GPL source, latest UGOS version; XCP-ng tier prices; Harvester minimum hardware and 1.9 base OS; GitHub stars for all (not collected).

Fact-check 2026-12-07: 27 claims re-checked, 21 corrected.
