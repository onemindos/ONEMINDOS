# Immutable, edge and Kubernetes operating systems: who they are and what they have

**Group:** edge-and-immutable · **Read on:** 2026-12-07 · **Status:** draft for Zeus
**Builds on:** `research-output/02-competitors/talos.md` and `kairos.md` (2026-11-11 code-level teardowns) and `MATRIX.md`. Talos and Kairos are updated here, not repeated: read those two files for the code-level detail.
**Rules used:** primary sources first; every fact has a URL; `UNVERIFIED` means I could not confirm it; patterns are copied, never code; licence stated for each.

## The answer first

1. **None of these is a direct competitor for Zeus's family/field "box".** They are tools for companies that run fleets of servers, cloud nodes, factory gateways or IoT devices. None ships a dashboard, app Market, offline map, personal AI assistant or phone app. (Checked on each project's own page; see profiles.)
2. **They are the strongest teachers on the one thing OneMind also has to get right: safe, signed, rolled-back updates.** Talos, Flatcar, Bottlerocket, Fedora CoreOS, Ubuntu Core and Kairos have each run this for years on real fleets.
3. **Biggest threat to us is Ubuntu Core 26** (3 of 5 points: Canonical sells it, ships 15 years of security upkeep, and is aiming at edge AI), then **Talos** and **Kairos** as the "Kubernetes box" an engineer could assemble instead of using us. Nobody here threatens a non-technical household buyer yet.
4. **Several have gone or are going commercial in ways that clash with "owner holds the keys, no outside account":** Talos fleet manager Omni is source-available under the Business Source License 1.1 (not open source): production use needs a commercial licence, home-lab and testing use is allowed, and it converts to MPL-2.0 on 2030-11-20 [Omni LICENSE](https://github.com/siderolabs/omni/blob/main/LICENSE) (read 2026-12-07); ZEDEDA's cloud is paid and by contract; SUSE and Red Hat updates need paid subscriptions. This is our opening.
5. **Dead end to learn from:** k3OS, the "OS that is just k3s", was archived (last release 2021, repo archived Dec 2023) [GitHub](https://github.com/rancher/k3os). A niche Kubernetes OS with no business behind it dies.

**Plain-words glossary (first use):** *Immutable OS* = the system files are read-only, so nothing can quietly change them. *A/B update* = two copies of the OS on disk; install the new one beside the old, boot it, and flip back if it fails. *Secure Boot* = the computer's firmware refuses to start software that is not signed. *TPM* = a small security chip that can hold disk keys and release them only to trusted software. *OTA* = over-the-air update. *Fleet management* = one screen to update and watch many machines. *Open core* = free base, paid extras.

## Who they are at a glance

| Name | Maker / owner | How they earn | Licence | GitHub stars (2026-12-07) | Latest release (checked) |
|---|---|---|---|---|---|
| Talos Linux | Sidero Labs (company) | Support plus paid fleet tool | MPL-2.0 (OS); Omni source-available | ~11,650 | v1.14.7, 2026-11-24 |
| Flatcar | Microsoft-backed (via Kinvolk); CNCF incubating | Support from Microsoft and partners (UNVERIFIED detail) | Apache-2.0 (build repo) | ~1,320 | Stable 4757.2.4, 2026-11-24 |
| Fedora CoreOS | Fedora Project (Red Hat sponsored) | Free; feeds Red Hat's paid products | UNVERIFIED (many component licences) | tracker ~284 | Stable `45.20261118.3.1` (newest build id, [builds.json](https://builds.coreos.fedoraproject.org/prod/streams/stable/builds/builds.json), read 2026-12-07); the earlier 43/44 figures were stale |
| Fedora IoT | Fedora Project | Free | UNVERIFIED | n/a | Fedora IoT 44 compose 20260427.0 (likely stale: FCOS is already on Fedora 45; UNVERIFIED for IoT) |
| Bottlerocket | Amazon (AWS) | Free; drives AWS usage | Apache-2.0 and MIT | ~9,711 | v1.70.0, 2026-11-18 |
| Kairos | Spectro Cloud (5 of 6 maintainers); CNCF Sandbox | Support and Palette product | Apache-2.0 | ~1,878 | v4.8.0, 2026-11-30 |
| SUSE Elemental / SLE Micro / SUSE Edge | SUSE | Paid subscriptions | Apache-2.0 (toolkit); SLE Micro subscription | toolkit ~351 | Elemental toolkit v2.3.4 (2026-06-18); SLE Micro 6.2 (Nov 2025); SUSE Edge 3.6 |
| k3OS | Rancher / SUSE | None (abandoned) | Apache-2.0 | ~3,471 | v0.21.5, 2021-10-09; repo archived |
| EVE-OS | ZEDEDA, governed by LF Edge | ZEDEDA cloud, contract pricing | Apache-2.0 | ~551 | 17.0.1-lts, 2026-11-06 (marked "Latest"); a newer 16.0.4-lts was tagged 2026-12-01 and 17.0.2-rc1 is a pre-release [releases](https://github.com/lf-edge/eve/releases) |
| Ubuntu Core | Canonical | Support plans (UNVERIFIED which plan or price) | Mostly GPL snaps/OS; tooling mixed (UNVERIFIED) | Core Desktop repo ~150 | Core 26, 2026-05-14 per [docs](https://documentation.ubuntu.com/core/uc26/); the Canonical blog says generally available 2026-05-19 |
| Red Hat Device Edge / MicroShift | Red Hat (IBM) | Subscription | Apache-2.0 (MicroShift upstream) | ~850 | 4.21.44, 2026-12-04 |
| Yocto-based product OSes | Linux Foundation project; each vendor ships its own | Vendors earn from support/hardware | UNVERIFIED (check each layer) | n/a | 6.0 "Wrynose" LTS (Yocto wiki says April 2026; CNX Software reported it 2026-05-14; exact day UNVERIFIED) |

Sources for the table: GitHub repos and release pages read on 2026-12-07 via the GitHub API ([Talos](https://github.com/siderolabs/talos), [Flatcar](https://github.com/flatcar/Flatcar), [Bottlerocket](https://github.com/bottlerocket-os/bottlerocket), [Kairos](https://github.com/kairos-io/kairos), [Elemental toolkit](https://github.com/rancher/elemental-toolkit), [k3OS](https://github.com/rancher/k3os), [EVE](https://github.com/lf-edge/eve), [MicroShift](https://github.com/openshift/microshift), [FCOS tracker](https://github.com/coreos/fedora-coreos-tracker)); [Flatcar releases](https://www.flatcar.org/releases); [Ubuntu Core 26 docs](https://documentation.ubuntu.com/core/uc26/); [Yocto 6.0](https://www.cnx-software.com/2026/05/14/yocto-project-6-0-wrynose-released-with-linux-6-18-lts/).

---

## Profiles

### 1. Talos Linux (updates since our 2026-11-11 teardown)

- **What it is.** A Linux that only runs Kubernetes: no shell, no SSH, no package manager; you manage it through one secure API. Detail: our [`talos.md`](talos.md) sibling file in `02-competitors/`.
- **Who makes it / money.** Sidero Labs. Pricing page today (read 2026-12-07): Omni Hobby free (10 nodes, 2 users); Omni Startup $25 per node per month (up to 50 nodes); **Enterprise Linux $25 per core per year, with minimum core commitments**, Omni included [pricing](https://www.siderolabs.com/pricing/). **This differs from our 2026-11-11 note ($1,000 per node per year, 10-node minimum); the page now quotes per core. Treat the older number as superseded; confirm with Sidero.**
- **Base / build / update / signing.** Built from source by Sidero, not a distro derivative; OS runs from a read-only in-memory image; A/B boot with signed boot images (UKI, Secure Boot); auto-revert only when the boot code reports an error; upgrades are never automatic (details and code citations in `talos.md`).
- **Hardware.** x86-64 and arm64; servers, clouds, hypervisors are official; single-board computers (including Pi 5) "community"; NVIDIA through extensions (`talos.md`). Min 2 GiB control plane, 1 GiB worker.
- **Apps.** Anything that runs on Kubernetes; "system extensions" for host add-ons. No app store.
- **AI.** Docs only (an `llms.txt` and a docs MCP server). Nothing runs on the box. The earlier note says the project refuses AI-written contributions; I could not find that policy in CONTRIBUTING.md on 2026-12-07, so treat it as UNVERIFIED.
- **Offline / sovereignty.** Works offline once installed; node keys belong to the cluster owner; Omni (hosted or self-hosted) needs a commercial licence for production (BSL 1.1); the free Hobby plan is 10 nodes and 2 users.
- **Security.** Smallest attack surface in this group (no shell); role-based mutual-TLS API; disk encryption with TPM; SELinux present but permissive (`talos.md`).
- **Community.** ~11,650 stars; 292 open items (GitHub count, includes pull requests; the earlier 251 was issues only and not re-counted) on 2026-12-07 [issues](https://github.com/siderolabs/talos/issues). Companion [Omni](https://github.com/siderolabs/omni) ~1,457 stars, latest v1.14.2 (2026-12-04).
- **Licence.** MPL-2.0 for Talos; Omni is under the Business Source License 1.1: non-production and home-lab use allowed, production use needs a commercial licence, converts to MPL-2.0 on 2030-11-20 [LICENSE](https://github.com/siderolabs/omni/blob/main/LICENSE).
- **Price.** See above.
- **Users love.** Reproducible, API-only, easy cluster rebuilds (`talos.md`). Strong star count.
- **Users complain about.** Most-requested open items are IPv6-only support ([#9372](https://github.com/siderolabs/talos/issues/9372), 33 reactions), external etcd ([#8688](https://github.com/siderolabs/talos/issues/8688), 38) and mesh-network segmentation ([#8364](https://github.com/siderolabs/talos/issues/8364)). Also the stuck-in-maintenance-mode upgrade noted in `talos.md`.
- **Latest release.** v1.14.7 on 2026-11-24 ([releases](https://github.com/siderolabs/talos/releases)); a v1.15 beta existed 2026-11-10 (from `talos.md`).

### 2. Flatcar Container Linux

- **What it is.** A minimal, read-only OS for running containers, a descendant of CoreOS Container Linux. Updates itself from a chosen release channel.
- **Who / money.** Created by Kinvolk, now part of Microsoft; accepted into the CNCF at incubating level (2024-08-02) [CNCF](https://www.cncf.io/projects/flatcar/), [Microsoft post](https://opensource.microsoft.com/blog/2024/10/29/flatcar-accepted-into-cncf-at-incubating-level/). Business model for support: UNVERIFIED. No Broadcom link found.
- **Base / build / update.** Own build system (Gentoo-derived "scripts" repo; UNVERIFIED wording, check [scripts repo](https://github.com/flatcar/scripts)); read-only `/usr`; A/B partitions; automatic updates per channel (Alpha, Beta, Stable, LTS) [releases](https://www.flatcar.org/releases). Signing / Secure Boot details: UNVERIFIED (not read).
- **Hardware.** Clouds, bare metal, VMs; ARM64 supported (UNVERIFIED detail). Raspberry Pi 4 images were still an open request ([#502](https://github.com/flatcar/Flatcar/issues/502)). Old-machine support: x86-64 only (UNVERIFIED).
- **Apps.** Docker/containerd and Kubernetes; "sysext" system extensions (UNVERIFIED detail). No app store.
- **AI.** None shipped (nothing on the releases or repo pages read). UNVERIFIED beyond that.
- **Offline / sovereignty.** Works offline; update server can be self-hosted (Nebraska; UNVERIFIED version of facts); no account needed to run.
- **Security.** Read-only root, minimal packages, signed updates (UNVERIFIED detail).
- **Community.** ~1,320 stars; 479 open items (includes pull requests) 2026-12-07.
- **Licence.** Apache-2.0 on the main repo; the image contains many components under their own licences.
- **Price.** Free. Paid support through partners (UNVERIFIED).
- **Users love.** Drop-in successor to CoreOS, steady channels (UNVERIFIED sentiment source; the releases page shows a regular cadence: Stable, Beta, Alpha and LTS all released 2026-10-29 or 2026-11-24).
- **Users complain about.** Documentation structure scored 2 out of 5 in a 2026 CNCF doc review [CNCF](https://contribute.cncf.io/techdocs/analyses/2026/flatcar/analysis). Open asks: kexec reboot for updates ([#347](https://github.com/flatcar/Flatcar/issues/347)), Pi 4 images ([#502](https://github.com/flatcar/Flatcar/issues/502)).
- **Latest.** Stable 4757.2.4 (kernel 6.12.118) and LTS 4081.3.12, Beta 4865.1.0, Alpha 4890.0.0 [releases](https://www.flatcar.org/releases).

### 3. Fedora CoreOS (FCOS) and 4. Fedora IoT

(The Fedora docs site returned an anti-bot "Access Denied" page to my fetch tool on 2026-12-07, so I used search results and the mailing list. Facts below are thinner than other profiles.)

- **What they are.** FCOS: an auto-updating minimal container host. Fedora IoT: the Fedora edition for small devices and gateways. Both use image-based updates (OSTree, moving to "bootc" bootable containers) [FCOS tracker roadmap #1726](https://github.com/coreos/fedora-coreos-tracker/issues/1726).
- **Who / money.** Fedora Project community, sponsored by Red Hat; it is the free upstream for Red Hat's paid edge products. No direct sales.
- **Base / update / rollback.** Update agent **Zincati** applies updates; manual rollback command makes the previous deployment default and reboots, but the updater may then move past the rolled-back version; with bootc, `/etc` changes do not carry back [FCOS auto-updates and rollbacks docs, via search 2026-12-07](https://docs.fedoraproject.org/sk/fedora-coreos/auto-updates/). Greenboot health checks are tested for Fedora IoT (QA test case seen in [Fedora IoT 44 RC results](https://www.fedoraproject.org/wiki/Test_Results:Fedora-IoT_44_RC_20260406.0_Summary)).
- **Hardware.** x86-64 and aarch64; Fedora IoT 44 offers aarch64 raw, OSTree ISO and a "Simplified Provisioner" ISO [download page via search](https://fedoraproject.org/iot/download/?beta). Pi support results: UNVERIFIED.
- **Apps.** Podman containers, package layering possible but awkward ("Improve package layering UX", [#681](https://github.com/coreos/fedora-coreos-tracker/issues/681), 27 reactions). No store.
- **AI.** None found. UNVERIFIED.
- **Offline / sovereignty.** No account; configuration via Ignition files at first boot; telemetry: UNVERIFIED.
- **Security.** SELinux enforcing by default (UNVERIFIED in this session; widely documented); Secure Boot: UNVERIFIED.
- **Community.** Tracker ~284 stars, 445 open issues. Fedora forum thread of a boot hang on FCOS 44 stable (Jun 2026) [forum](https://discussion.fedoraproject.org/t/coreos-gets-stuck-booting-forever-after-installation/195750).
- **Licence.** UNVERIFIED (a bundle of Fedora component licences).
- **Price.** Free.
- **Users love.** Predictable streams (stable, testing, next). UNVERIFIED sentiment.
- **Users complain about.** Top asks: a Proxmox image ([#736](https://github.com/coreos/fedora-coreos-tracker/issues/736), 28 reactions), better package layering, **no factory reset** ([#399](https://github.com/coreos/fedora-coreos-tracker/issues/399)). A Feb 2026 testing-stream bug affected Zincati below 0.0.31 (not stable) [mailing list](https://lists.fedoraproject.org/archives/list/the coreos-status mailing list (lists.fedoraproject.org)/2026/2/).
- **Latest.** FCOS stable `43.20260413.3.2` (Apr 2026); a user ran FCOS 44 stable `44.20260607.3.1` in June 2026; Fedora IoT 44 compose `20260427.0`.

### 5. Bottlerocket

- **What it is.** Amazon's container-only OS: no SSH and no shell by default; updates swap between two partition sets [README](https://github.com/bottlerocket-os/bottlerocket).
- **Who / money.** AWS; free, built to make EKS/ECS cheaper to run and sticky.
- **Base / build / update.** Built from source in Rust/Go with its own build tooling; A/B partitions switched by a partition table change; images secured with TUF (The Update Framework, a signed-metadata scheme that blocks rollback and freeze attacks); automatic rollback on failed boot; `signpost rollback-to-inactive` for manual rollback [README](https://github.com/bottlerocket-os/bottlerocket). Secure Boot: not covered on the page I read; UNVERIFIED.
- **Hardware.** x86-64 and aarch64. Variants cover AWS EKS, ECS and VMware; **bare-metal Kubernetes variants are no longer supported** [README, 2026-12-07]. NVIDIA drivers 580.X and 595.X on GPU instances.
- **Apps.** Containers only; control container (SSM) and optional admin container with SSH.
- **AI.** None on the box; GPU/Neuron support for AI cloud instances.
- **Offline / sovereignty.** Built around AWS services; heavy AWS lean (control container uses AWS SSM). Poor fit for no-cloud use.
- **Security.** Minimal, read-only root, SELinux (UNVERIFIED), signed updates.
- **Community.** ~9,711 stars; 197 open issues.
- **Licence.** Apache-2.0 and MIT.
- **Price.** Free; you pay AWS for the machines.
- **Users love.** Small attack surface, fast patching (UNVERIFIED sentiment).
- **Users complain about.** Top asks: SOCI lazy image loading ([#3017](https://github.com/bottlerocket-os/bottlerocket/issues/3017), 91 reactions), Firecracker microVMs ([#812](https://github.com/bottlerocket-os/bottlerocket/issues/812), 65), gVisor ([#811](https://github.com/bottlerocket-os/bottlerocket/issues/811), 59). Dropped bare metal.
- **Latest.** v1.70.0, 2026-11-18.

### 6. Kairos (updates)

- **What it is.** A "meta-distribution": you turn a base distro (Debian, Ubuntu, Fedora, others, or its own Hadron) into an immutable, Kubernetes-ready image from one Dockerfile (`kairos.md`).
- **Who / money.** Spectro Cloud staff are 5 of 6 maintainers; CNCF Sandbox project; Spectro sells the Palette fleet product; vendor support USD 2k to 10k a year (`kairos.md`).
- **Update / signing.** Active, passive and recovery images; does not overwrite a known-good passive; the new image can finalize itself too early, so a bad boot may be committed (`kairos.md`). Signature checking is opt-in on the GRUB path (`kairos.md`).
- **Hardware.** x86-64, arm64, Pi 3/4 (not Pi 5), Jetson Orin on Ubuntu 22.04, Thor, DGX Spark (`kairos.md`, 2026-11-11). I could not re-verify Pi 5 support for v4.8.0 (docs page fetch failed): UNVERIFIED.
- **Apps.** Kubernetes manifests; bundles; no app store. **AI:** LocalAI bundle only, no MCP (`kairos.md`).
- **Offline / sovereignty.** Works offline; QR-code install; TPM-attested disk key; no household accounts.
- **Community.** ~1,878 stars, 508 open items (includes pull requests), Hadron repo ~77 stars. Active: pushed 2026-12-07.
- **Licence.** Apache-2.0. **Price.** Free; paid support.
- **Users love / complain.** Flexible base choice. Complaints: open issues are mostly feature work, e.g. config model refactor [#3926](https://github.com/kairos-io/kairos/issues/3926); Pi 5 gap noted before.
- **Latest.** v4.8.0, 2026-11-30 [releases](https://github.com/kairos-io/kairos/releases).

### 7. SUSE Elemental / SLE Micro / SUSE Edge

- **What it is.** SLE Micro is SUSE's small immutable enterprise OS; **Elemental** adds a Kubernetes-operated install and update layer for Rancher; **SUSE Edge** bundles Micro, Elemental, k3s/RKE2 and Rancher Prime into one supported product [Elemental docs](https://elemental.docs.rancher.com/), [SLE Micro](https://www.suse.com/products/micro/).
- **Who / money.** SUSE, subscription model. Prices not published on the pages I read; UNVERIFIED.
- **Base / update.** SLE Micro transactional updates "signed and verified", rollbackable; Elemental installs OS as an OCI image with A/B install and upgrade [Elemental docs](https://elemental.docs.rancher.com/). Rancher Manager controls nodes through a "system agent" that receives plans. Secure Boot: SLE Micro page mentions TPM2 disk encryption and SELinux but not Secure Boot; UNVERIFIED.
- **Hardware.** x86-64 production; Elemental ARM works but only tested on Raspberry Pi 4 Model B (docs, version 1.9) ; SLE Micro also lists Arm64 and IBM Z. "Other hardware: not supported" [Elemental docs].
- **Apps / AI.** k3s or RKE2 clusters; no store; AI: none shipped (UNVERIFIED beyond page).
- **Offline / sovereignty.** Needs Rancher Manager and a SUSE subscription for the supported path; toolkit is open.
- **Community.** Toolkit ~351 stars (small). Elemental toolkit v2.3.4 (2026-06-18).
- **Licence.** Apache-2.0 (toolkit); SLE Micro under subscription.
- **Support calendar.** SUSE Edge 3.6 was released 27 May 2026; full support ends 27 Nov 2026, maintenance support to 27 May 2028, end of life 28 May 2028; the newest patch 3.6.3 lists Micro 6.2, Elemental 1.9.0, Rancher Prime 2.14.7, K3s/RKE2 1.35.9 [SUSE Edge 3.6 notes](https://documentation.suse.com/suse-edge/3.6/html/edge/release-notes.html), [3.5 notes](https://documentation.suse.com/suse-edge/3.5/html/edge/release-notes.html). Full support is only about 6 months per release (then about 18 months of maintenance): a lifecycle a home user could not follow.
- **Users love / complain.** UNVERIFIED (no forum evidence collected). Known: Multi-Linux Manager 5.0.6 did not support Micro 6.2 at the 3.5.0 release.
- **Latest.** SLE Micro 6.2 (Nov 2025); Elemental stack 1.9.x; SUSE Edge 3.6.

### 8. k3OS (status: dead)

- **What it was.** A Linux that is just k3s, upgraded by Kubernetes itself. **Status:** repo archived (read-only); last push 2023-12-08; last release v0.21.5-k3s2r1, 2021-10-09 [GitHub](https://github.com/rancher/k3os). Stars ~3,471.
- **Licence.** Apache-2.0. **Successors:** Elemental and Kairos (UNVERIFIED official statement; inferred from the products' own pages).
- **Lesson.** A pure "k3s box" OS needs a funded owner. Do not copy; do note that many hobbyists still looked for it (stars).

### 9. EVE-OS (LF Edge)

- **What it is.** An open OS for edge computers that runs apps as containers or full virtual machines, remotely controlled by a cloud controller [EVE repo](https://github.com/lf-edge/eve).
- **Who / money.** Built by ZEDEDA, donated to LF Edge. ZEDEDA sells the cloud service; its pricing page lists no prices, only demo and sales buttons (read 2026-12-07) [pricing](https://zededa.com/products/pricing). The "wallet-based contract" wording from an earlier search is UNVERIFIED. Self-reported: deployed in more than 100 countries. LF Edge offers a free sandbox.
- **Base / update.** Built with LinuxKit; containerd plus QEMU/KVM; bi-weekly releases with LTS; A/B update details: not on the repo page, UNVERIFIED. Measured boot with TPM mentioned.
- **Hardware.** x86-64 and arm64, needs hardware virtualization; runs from a $20 Orange Pi up to industrial PCs; ~4 GB RAM for a default test run; Pi 4/5 recommended for tinkering [EVE repo]. Ambarella N1 AI chips announced (2026) [Ambarella news](https://www.arcweb.com/node/164242).
- **Apps / AI.** Containers and VMs; Kubernetes "App Flows" launched Nov 2025 [Business Wire](https://businesswire.com/news/home/20251104954296/en/ZEDEDA-Launches-Edge-Kubernetes-App-Flows-the-Industrys-First-Full-Stack-Edge-Kubernetes-Solution-Built-for-AI-Driven-Intelligence-at-the-Edge); edge AI model deployment in the paid platform (vendor claim).
- **Offline / sovereignty.** Controller can be self-hosted (open-source controller named "Adam" in README; I could not confirm this on the page: UNVERIFIED). Production fleets use ZEDEDA's cloud.
- **Community.** ~551 stars, 72 open issues (a small, vendor-driven project).
- **Licence.** Apache-2.0. **Price.** OS free; cloud by contract.
- **Users love / complain.** UNVERIFIED (not enough public discussion found).
- **Latest.** 17.0.1-lts, 2026-11-06.

### 10. Ubuntu Core (cross-reference; Zeus counts Ubuntu as a competitor)

- **What it is.** Canonical's immutable, transaction-based Ubuntu for IoT and edge. Every part (kernel, base, apps) is a signed, sandboxed "snap" [docs](https://documentation.ubuntu.com/core/).
- **Who / money.** Canonical: support and fleet plans; price list UNVERIFIED. **Ubuntu Core 26** (built on Ubuntu 26.04 LTS) released 2026-05-14 with **up to 15 years of security maintenance** [Canonical blog](https://canonical.com/blog/canonical-launches-ubuntu-core-26). The page does not name the paid plan needed; UNVERIFIED.
- **Update / signing.** Automatic transactional snap updates with rollback; new delta format cuts most updates 50 to 90 percent (base update 16 MB to 1.5 MB); build system "Chisel" (7 percent smaller base); TPM-sealed disk keys stored in the LUKS2 header; OP-TEE support on ARM; Secure Boot plus TPM 2.0 required for built-in disk encryption [FDE docs](https://ubuntu.com/core/docs/full-disk-encryption), [Help Net Security](https://www.helpnetsecurity.com/2026/05/19/ubuntu-core-26-released/).
- **Hardware.** Deployment guides for Raspberry Pi, NVIDIA Jetson, Renesas RZ/G2L, MediaTek Genio, AMD Kria [docs]; Livepatch (reboot-less kernel fixes) now on ARM64 as well; AMD64 since Core 20. Nobody else in this group lists the full set of modern boards this clearly: this is the "modern hardware" point Zeus raised.
- **Apps.** Snap Store (public or Canonical-run private "dedicated store"); Ubuntu Frame kiosk gets multi-app support. Whether Core needs the public Snap Store is UNVERIFIED (docs link a dedicated store option).
- **AI.** "Low-latency AI workloads" is marketing language; no specific model shipped in the Core 26 post. NVIDIA drivers delivered as snap "components" (tested in Core 24). Separate Canonical "inference snaps" exist for Ubuntu generally: UNVERIFIED for Core.
- **Offline / sovereignty.** Default design points at the Snap Store; offline possible with a private store (UNVERIFIED). Canonical account needed for the store and fleet tools. Snap update server is closed source (widely reported; UNVERIFIED in this session).
- **Security.** Strict confinement, signed snaps, measured boot chain; compliance language for the EU Cyber Resilience Act and IEC 62443-4-1 [Core 26 docs](https://documentation.ubuntu.com/core/uc26/).
- **Community.** Core Desktop repo ~150 stars; broad Ubuntu community. **Licence.** UNVERIFIED mixed. **Price.** OS free; support paid.
- **Users love / complain.** Love: long support, clear hardware guides. Complain: snaps and a store you do not control are the usual critique (UNVERIFIED source). No forum link collected.
- **Latest.** Core 26, 2026-05-14.

### 11. Red Hat Device Edge / MicroShift

- **What it is.** Red Hat Device Edge bundles RHEL for Edge with **MicroShift**, a small OpenShift/Kubernetes that runs as one system service [MicroShift repo](https://github.com/openshift/microshift).
- **Who / money.** Red Hat (IBM). Subscription. Price not read: UNVERIFIED.
- **Base / update.** RHEL image mode / rpm-ostree (UNVERIFIED; the repo page does not mention bootc or greenboot). Needs RHEL with Extended Update Support; bare metal or RHEL 9-certified hypervisor for production.
- **Hardware.** x86-64 or aarch64, **2 CPU cores, 2 GB RAM, 2 GB free disk (OS included)**.
- **Apps / AI.** Kubernetes/OpenShift workloads; OpenShift AI integration: UNVERIFIED.
- **Offline / sovereignty.** Works disconnected with prepared images (UNVERIFIED); Red Hat subscription needed to get RHEL.
- **Community.** ~850 stars, 3 open issues (internal tracking elsewhere); very active commits: latest release `4.21.44-202612010846.p0` on 2026-12-04.
- **Licence.** Apache-2.0 upstream; RHEL is subscription-gated binaries.
- **Users love / complain.** UNVERIFIED.

### 12. Yocto-based product operating systems

- **What it is.** Not one OS but a kit for building a custom Linux for one product (routers, TVs, cars, industrial boxes). Vendors then add an update tool (RAUC, Mender, SWUpdate: UNVERIFIED which each uses). **Yocto 6.0 "Wrynose" is the current long-term release**, announced 2026-05-13, supported to April 2030; 5.0 "Scarthgap" supported to April 2028 [CNX Software](https://www.cnx-software.com/2026/05/14/yocto-project-6-0-wrynose-released-with-linux-6-18-lts/), [Yocto releases wiki](https://wiki.yoctoproject.org/wiki/Releases).
- **Fleet:** Mender added Yocto 6.0 support [Mender hub](https://hub.mender.io/t/mender-introduces-support-for-yocto-6-0-wrynose-lts/8293).
- **Why it matters.** This is how most device makers (and any vendor Zeus meets in robotics) build their own locked OS. It is the main alternative to OneMind's choice of starting from Debian. Compared with Debian: Yocto gives the smallest image and full control but every vendor must maintain security patches themselves, while Debian provides them (locked decision D-007, Debian 13 base; see `docs/DECISIONS.md`).
- **Licence.** UNVERIFIED (metadata licence not confirmed in this session; each layer differs).
- **Price.** Free. **Hardware.** Anything with a board support layer. **Users complain:** UNVERIFIED (learning curve is widely reported, not sourced here).

---

## Comparison table

| Competitor | Update model | Signing / Secure Boot | Fleet manager | Hardware reach | App model | Shipped AI | Works with no account | Licence | Price | Stars |
|---|---|---|---|---|---|---|---|---|---|---|
| Talos | A/B, API, never automatic | Signed UKI, TPM disk keys | Omni (source-available) | Servers/VMs; SBC community | Kubernetes | Docs only | Yes (Omni optional) | MPL-2.0 | Free; $25/core/yr support | ~11.7k |
| Flatcar | A/B, automatic by channel | UNVERIFIED | Nebraska (UNVERIFIED) | Cloud, bare metal; Pi 4 requested | Containers | None found | Yes | Apache-2.0 | Free | ~1.3k |
| FCOS / Fedora IoT | OSTree to bootc, Zincati, greenboot | UNVERIFIED | None first-party | x86-64, aarch64 | Podman | None found | Yes | UNVERIFIED | Free | ~0.3k (tracker) |
| Bottlerocket | A/B, TUF-signed | UNVERIFIED | AWS tools | EKS/ECS/VMware; bare metal dropped | Containers | None | Poor (AWS-centric) | Apache-2.0, MIT | Free + AWS | ~9.7k |
| Kairos | Active/passive/recovery | Opt-in; Trusted Boot (UKI) | Spectro Palette | x86, arm64, Jetson; no Pi 5 | Kubernetes bundles | LocalAI bundle | Yes | Apache-2.0 | Free; support $2k to $10k/yr | ~1.9k |
| SUSE Elemental/Micro/Edge | A/B OCI image via Rancher | UNVERIFIED | Rancher Manager | x86; Pi 4 tested | k3s/RKE2 | None found | Needs Rancher, subscription | Apache-2.0 / subscription | Subscription (UNVERIFIED) | ~0.35k |
| k3OS | k3s-driven upgrade | n/a | n/a | n/a | k3s | None | n/a | Apache-2.0 | n/a | ~3.5k, archived |
| EVE-OS | Remote, LTS releases | TPM measured boot | ZEDEDA cloud | x86, arm64, hw virtualization | Containers + VMs | Platform-level (vendor) | Controller self-host (UNVERIFIED) | Apache-2.0 | Contract | ~0.55k |
| Ubuntu Core 26 | Snap transactional, deltas | Secure Boot + TPM FDE | Canonical stores/plans | Pi, Jetson, Renesas, MediaTek, AMD Kria | Snaps | Generic claims | Private store needed | Mixed | Support paid | ~0.15k (desktop repo) |
| Device Edge / MicroShift | rpm-ostree style (UNVERIFIED) | UNVERIFIED | Red Hat tools | x86-64, aarch64; 2 GB RAM | OpenShift | UNVERIFIED | Subscription | Apache-2.0 upstream | Subscription | ~0.85k |
| Yocto products | Vendor-chosen | Vendor-chosen | Vendor-chosen | Any with BSP | Vendor-chosen | Vendor-chosen | Vendor-chosen | UNVERIFIED | Free | n/a |

---

## Patterns worth taking (specific; ideas only, no code)

1. **Signed metadata that stops rollback and freeze attacks (TUF).** Bottlerocket secures images with The Update Framework [README](https://github.com/bottlerocket-os/bottlerocket). Our repo has `os/update/tuf-repo.py` with anti-rollback version checks, so the design exists; confirm the client enforces it on the box (not verified here) (a hostile server cannot replay an old, vulnerable release). Next step: ask a reviewer for a one-page comparison.
2. **Update channels (Alpha, Beta, Stable, LTS) with dated releases.** Flatcar publishes all four with visible kernel versions [releases](https://www.flatcar.org/releases). Good for "doomsday-ready" owners who want a slow LTS channel.
3. **Delta updates.** Ubuntu Core 26 base update shrank from 16 MB to 1.5 MB [blog](https://canonical.com/blog/canonical-launches-ubuntu-core-26). Matters for radio/satellite/mesh links. Check if RAUC adaptive/casync updates cover it (UNVERIFIED for our config).
4. **Role-scoped API with no shell (Talos).** Already in `talos.md`; keep for the capability gateway.
5. **Content-addressed image recipes** (Talos schematic IDs from a hash) [`talos.md`], so any machine can state exactly what it runs.
6. **TPM-sealed disk keys written into the disk header** (Ubuntu Core 26) [Help Net Security](https://www.helpnetsecurity.com/2026/05/19/ubuntu-core-26-released/), the model for owner-held keys and our recovery kit.
7. **Honest "known broken" lists.** Fedora CoreOS posts stream problems on a public status list (e.g. testing-stream Zincati bug, Feb 2026) [list](https://lists.fedoraproject.org/archives/list/the coreos-status mailing list (lists.fedoraproject.org)/2026/2/). A public status page for OneMind updates builds trust.
8. **Factory reset** is the top FCOS gap ([#399](https://github.com/coreos/fedora-coreos-tracker/issues/399)). OneMind already plans fast wipe; keep it a headline feature.
9. **Boot-or-rollback health definition.** Talos and Kairos commit early per our teardowns (others unchecked); OneMind's stricter gate is a real edge (see `MATRIX.md` finding 1). Keep it and publish the test.
10. **Support-window clarity.** SUSE publishes full vs maintenance support dates per release [SUSE Edge 3.6 notes](https://documentation.suse.com/suse-edge/3.6/html/edge/release-notes.html). Publish ours.
11. **Compliance language for the EU Cyber Resilience Act** (Ubuntu Core 26 docs cite CRA and IEC 62443-4-1) [docs](https://documentation.ubuntu.com/core/uc26/). Plan our own mapping before a regulator or buyer asks.

## Where OneMind is already stronger (checked against our repo)

Source: `docs/leap/STATUS.md` (last generated 2026-11-21, so newer work may exist; states are fragment declarations, not audited), `CLAUDE.md`, and merged PR #10 (OS image build with Debian 13, RAUC and health gate).

| Claim | Evidence in our repo | Who lacks it |
|---|---|---|
| One product covering OS, dashboard, CLI, desktop, phone app | Repo layout `dashboard/`, `desktop/`, `mobile/`, `cmd/` (CLAUDE.md); PRs #7 and #8 merged | Downgraded: none ship a household dashboard or phone app, but several do have admin UIs (Omni, Rancher, Palette, ZEDEDA cloud, Ubuntu Frame kiosk). Repo has `dashboard/`; `desktop/` and `mobile/` not re-listed this session |
| App scan gate and a gateway where AI needs human approval | Gateway wave 2 (scan record, agent principals, `/mcp`) merged [W2-GW, PR #24]; owner-only approvals [PR #9] | All; Ubuntu Core and Talos only sign things |
| Fresh-signal health gate for A/B rollback | PR #10 (health gate); `MATRIX.md` finding 1 (lab) | Supported only for Talos and Kairos (our 2026-11-11 teardowns; code `os/gate/onemind-health-gate` does run fresh checks). NOT checked for Flatcar, Bottlerocket, FCOS, Ubuntu Core, EVE: UNVERIFIED |
| Works offline with no outside account, owner holds keys | Design intent in locked D-decisions, not proven end to end: STATUS.md (2026-11-21) lists local update socket in progress and LUKS2/WireGuard todo; Secure Boot ceremony pending. Treat as goal, not shipped | Omni (BSL, production licence), ZEDEDA cloud, SUSE/Red Hat subscriptions, Ubuntu store |
| Debian 13 base with native security patch stream | D-007 (CLAUDE.md) | Talos/Bottlerocket/Yocto must patch their own distro |

Not yet true (do not claim): a signed release (YubiKey ceremony pending), Pi 5 image (PLAN-E10 is `todo` in STATUS.md), local update socket (`CORE-UPDATE-2` in progress), LUKS2 data encryption and WireGuard pod traffic (`CORE-SEC-5` todo), leaf mode without k3s (`CORE-FABRIC-5` todo).

## Where they are ahead of us (honest)

- **Years of real fleets.** Flatcar, Talos, Bottlerocket and Ubuntu Core run millions of nodes; ours is alpha with one founder's devices.
- **Stars and community.** Talos ~11.7k and Bottlerocket ~9.7k stars versus our small public footprint; Kairos and CNCF projects have governance and adopters lists.
- **Signed release and Secure Boot shipped.** Ubuntu Core, Talos and Flatcar-class systems have working signing. Ours waits for the ceremony.
- **Support lifetimes.** Ubuntu Core 26 promises up to 15 years of security maintenance; Yocto LTS runs to April 2030. We have no published support window.
- **Hardware breadth with named vendors.** Ubuntu Core ships guides for Pi, Jetson, Renesas, MediaTek and AMD Kria. We list Pi 5 as todo.
- **Fleet tools.** Omni, Palette, Rancher and ZEDEDA manage thousands of devices; our Fabric is early.
- **Rebootless kernel fixes (Livepatch)** are in Ubuntu Core; we have nothing similar.
- **Package/cluster maturity.** Kubernetes-native tools (Talos, MicroShift) are certified; none of that is claimed for us.

## Threat rating, 0 (none) to 5 (severe) to the OneMind home/field box

| Competitor | Rating | One line |
|---|---|---|
| Ubuntu Core | **3** | Modern-hardware focus, 15-year support, edge AI and compliance push; weak on offline ownership and no human-friendly dashboard. |
| Talos | **2** | Best engineering and big community, but Kubernetes-only, no UI, community-only on small boards, paid fleet manager. |
| Kairos | **2** | Closest in spirit (Debian-capable, k3s, offline, Apache-2.0), but no product layer and weaker gate. |
| Flatcar | **1** | Solid, auto-updating server container host; no edge/AI/UI ambitions visible. |
| Fedora CoreOS / IoT | **1** | Free and capable but for admins; Fedora IoT could improve if bootc matures. |
| Bottlerocket | **1** | Cloud-AWS specific and dropped bare metal. |
| EVE-OS | **2** | Real edge-AI push (NVIDIA GTC 2026, Ambarella) but industrial and paid-cloud centred. |
| SUSE Edge stack | **1** | Enterprise subscription path; not for households. |
| Red Hat Device Edge | **1** | Subscription and enterprise scope; 2 GB RAM floor is nice. |
| k3OS | **0** | Archived. |
| Yocto product OSes | **2** | Any hardware vendor can ship a locked appliance OS faster than we reach their hardware; not a unified platform. |

## What to watch in 2027

- **Ubuntu Core 26 uptake and pricing** (does Canonical release a household/"AI box" kit; do Pro terms for Core become public?).
- **Talos Omni and edge tiers**: whether a free self-hosted Omni stays available for home use.
- **Kairos Hadron** (own base) and a Pi 5 image.
- **Fedora IoT moving fully to bootc** and a Pi-friendly, greenboot-checked edition.
- **EU Cyber Resilience Act timelines** (Ubuntu and Yocto vendors will publish compliance kits).
- **ZEDEDA + NVIDIA / Ambarella** edge AI roadmaps.
- **SUSE Edge 3.6 end of full support (2026-11-27) and the next release**.
- **Bottlerocket** scope after dropping bare metal.

## What I could not confirm (UNVERIFIED list)

Flatcar signing, Secure Boot, business model, exact licences; Fedora CoreOS and IoT licence, Secure Boot, telemetry, Pi support; Bottlerocket Secure Boot and SELinux; SUSE Edge prices and Secure Boot; Red Hat Device Edge price, update tool, disconnected use; Ubuntu Core price plan, store offline behaviour, licences; EVE-OS A/B detail and controller licence; user complaint links for SUSE, Red Hat, EVE, Ubuntu Core and Yocto. The Fedora docs site blocked my fetch (anti-bot page), so Fedora facts rest on search snippets read 2026-12-07.

Fact-check 2026-12-07: 27 claims re-checked, 16 corrected.
