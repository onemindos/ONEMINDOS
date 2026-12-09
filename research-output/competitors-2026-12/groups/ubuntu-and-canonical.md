<!-- SPDX-License-Identifier: Apache-2.0 -->
# Group: Ubuntu and Canonical

Read and written 2026-12-07. Every web page below was read on 2026-12-07 unless stated. UNVERIFIED = could not confirm from a primary source. Ties to: D-007 (Debian 13 base, Ubuntu a light CI hedge), D-009, research-output/02-competitors/MATRIX.md.

## The answer first

- **Canonical is the best-funded, most complete competitor we have met, and the only one that sells every layer we are building:** desktop, server, an image-based device OS (Ubuntu Core), an app store (Snap Store), fleet management (Landscape), bare-metal control (MAAS), Kubernetes, and now local AI (inference snaps). Revenue 2025 about USD 345M, profit about USD 22.8M [1] (one secondary source, Phoronix; the Companies House filing was not found, so UNVERIFIED at source).
- **But they are not a "box for a family" company.** Their money comes from companies paying per machine for security updates and support. Nothing they ship is one product that a non-technical owner installs, owns offline, and runs apps on with AI approvals. That gap is OneMind's position.
- **Closest threat: Ubuntu Core** (a read-only, snap-based device OS with 15 years of support, disk encryption, Jetson and Pi/x86 boards). It is the same idea as our A/B image, built by a company of several hundred people (headcount UNVERIFIED).
- **Biggest practical threat: Ubuntu 26.04 LTS itself.** Anyone who wants "a Linux box that runs everything on new hardware" will install it, and it is supported to April 2031 [2][3].
- **Unlock for us:** their weak spots are the Snap Store (Canonical-run, partly closed), slow snap apps, a rising RAM floor, an AI plan that is announced more than shipped, and "Pro" being a paid subscription tied to a Canonical account for the good parts.

Plain-word glossary (first use): **LTS** = Long Term Support release, patched for years. **ESM** = Expanded Security Maintenance, paid patches after normal support ends. **Livepatch** = fixing the running kernel without a reboot. **Snap** = Canonical's app package format that bundles its own libraries and is sandboxed. **HWE** = Hardware Enablement, a newer kernel offered on an older release. **Core** = Ubuntu Core, the device edition. **Inference snap** = a snap that bundles an AI model plus the program that runs it.

## What we compared against (the repo, checked today)

`docs/leap/STATUS.md` was last generated 2026-11-21, so it is stale; I only claim what code directories and its "done" rows show. In the repo: `os/rauc`, `os/secureboot`, `os/gate`, `os/recovery`, `os/identity`, `cmd/onemindd`, `cmd/onemind-meshd`, `cmd/onemind-box-recovery`, `core/` (gateway), `apps/`, `dashboard/`, `mobile/`, `desktop/`. STATUS rows marked done: RAUC image build (PR 10), TUF-verified updater (PR 15), restic backup with three keys and emergency kit (PR 32), gateway scan gate and agent principals (PR 24), mesh (PR 37). Rows still `todo` at that date: Pi 5 image PLAN-E10, Kanidm accounts UMB-ACCT-1, scan gate for plugins DEV-PLG-12. TAK is parked in STATUS PLAN-E14 but newer notes say a TAK bridge exists (#1260); treat as UNVERIFIED here.

---

## Profile 1. Ubuntu Desktop and Server (26.04 LTS, 25.10 interim)

- **What it is:** The world's most-used Debian-family Linux for desktops, servers and cloud. 26.04 LTS "Resolute Raccoon" released 2026-04-23 [3].
- **Who makes it, money:** Canonical Ltd (UK, private). Revenue about USD 345M in 2025, up from about USD 292M; profit about USD 22.8M (the earlier text said operating profit USD 26.9M; that figure and the 607 / 1,342 staff counts could not be re-confirmed, the Phoronix page returned 403, UNVERIFIED); gross margin 89% [1] (via Phoronix; the Companies House filing itself not read, so UNVERIFIED at source). Earns from Ubuntu Pro, support contracts, OEM/IoT/cloud partner deals, managed services.
- **Base OS and build:** Derived from Debian unstable snapshots; package-based (apt plus snaps), not image-based. Updates are in-place; no automatic A/B rollback on Desktop/Server (ZFS-on-root snapshots exist as an option; not checked, UNVERIFIED). 26.04 ships Linux 7.0, GNOME 50, Wayland only (no Xorg session), systemd 259, `sudo-rs` and Rust coreutils by default, dracut initramfs, TPM-backed full-disk encryption with optional PIN [2]. Secure Boot supported through signed shim and kernel (long-standing; not on the pages I read, UNVERIFIED for 26.04 specifics).
- **Hardware:** Desktop: 2 GHz dual-core, **6 GB RAM, 25 GB disk** (RAM up from 4 GB in 24.04; a recommendation, still runs on less but slowly) [4][5]. Server: from 1.5 GB RAM and 4 GB disk [4]. amd64 built for the v3 level on some clouds; RISC-V only for RVA23 hardware; IBM Z needs z15 [2]. ARM64 supported; Raspberry Pi images exist (UNVERIFIED for 26.04). NVIDIA: CUDA now in the Ubuntu archive (`apt install cuda-toolkit`); AMD ROCm 7.1.0 in Universe; Intel oneAPI parts in archive [2].
- **Apps and extensibility:** apt archive (tens of thousands of packages; exact count UNVERIFIED), Snap Store, Flatpak possible. Developer tools strong (Rust 1.93, PostgreSQL 18, containerd 2.2.2) [2][3].
- **AI:** Shipped: CUDA/ROCm/oneAPI toolchains, Lemonade local inference server as snap or deb [2], inference snaps (beta from 2025-10-23, probably stable by now, GA UNVERIFIED) [6]. Announced: "implicit" on-device speech features and opt-in agentic workflows, no dates [7].
- **Offline and sovereignty:** Installs and runs offline. No account needed for the OS. Telemetry: Ubuntu Insights replaces Ubuntu Report and is opt-in [2]. Keys: Canonical's archive and Secure Boot keys; the owner does not hold the OS signing keys. Snap Store is Canonical-run.
- **Security and privacy:** AppArmor, TPM FDE, memory-safe components growing, 5 years standard patches, 10 years with Pro [3][8]. Free upgrade between releases [3].
- **Customization and community:** Huge. Official flavours (Kubuntu, Xubuntu, Lubuntu, Budgie, Cinnamon, Studio, Edubuntu, Unity, Kylin) shipped the same day [3]. Forums: discourse.ubuntu.com.
- **Licence:** Mostly open source (per-package); trademarks restricted; Canonical's policy on redistributing modified images needs a trademark licence (UNVERIFIED; D-007 notes this as the "conditional on Canonical's permission" issue).
- **Price:** Free. 26.04.1 was scheduled for 2026-08-04 [3] but actually shipped 2026-08-27 (Phoronix via search, https://www.phoronix.com/news/Ubuntu-26.04.1-LTS-Released); the 24.04 to 26.04 upgrade offer opened later, reportedly delayed by rust-coreutils regressions (https://discourse.ubuntu.com/t/upgrades-from-ubuntu-24-04-lts-to-ubuntu-26-04-1-lts-now-enabled/88502). Corrected in fact-check.
- **What users love:** Works on new hardware first, driver coverage, huge help archive (broad consensus; no single primary source).
- **What users complain about:** 6 GB RAM bump "honesty bump" and requirements above Windows 11 [5][9]; Wayland-only; snap-ified apps (see Profile 5).
- **Latest release:** 26.04 LTS on 2026-04-23, supported to April 2031 [2][3]. 25.10 is the previous interim.

## Profile 2. Ubuntu Core (the device edition)

- **What it is:** A small, read-only, strictly confined, all-snaps OS for devices; the nearest thing Canonical has to our image. Latest: **Ubuntu Core 26**, released 2026-05-14 per Core docs, announced 2026-05-19, built on 26.04, up to 15 years of security maintenance (https://canonical.com/blog/canonical-launches-ubuntu-core-26, https://documentation.ubuntu.com/core/reference/release-notes/). Corrected in fact-check.
- **Who makes it, money:** Canonical; paid per-device or per-fleet by manufacturers; Ubuntu Pro "included for Core customers" [11]. Exact device pricing UNVERIFIED (sales-led).
- **Base OS and build:** Built from the same Ubuntu packages, delivered as snaps (kernel, gadget, base, apps), each updated independently over the air, "protected against corruption" [11]. Image-based. Rollback of snaps on failed update is a snapd feature (I did not confirm exact health-check rules in this pass, UNVERIFIED). Support up to **15 years** ("up to"; the long tail is via the Pro Legacy add-on, see Profile 3) [11].
- **Hardware:** Min **512 MB RAM, 1 GB storage**; amd64, arm64, armhf, riscv64 [10]. Certified/vendor install pages for NVIDIA Jetson, AMD, Arm, Intel IoT, MediaTek Genio, Qualcomm IoT, Renesas [11]. Raspberry Pi and non-UEFI boards need custom gadget/kernel snaps for encryption [10].
- **Apps and extensibility:** Only snaps; a private "Dedicated Snap Store" for fleets (UNVERIFIED on this pass). Developer experience: snapcraft, gadget snaps.
- **AI:** No Core-specific AI product found; inference snaps are the route (UNVERIFIED for Core).
- **Offline and sovereignty:** Can run offline with a custom store/proxy (UNVERIFIED); default updates come from Canonical's store.
- **Security and privacy:** **Full-disk encryption is available; it needs UEFI Secure Boot, TPM 2.0, IOMMU** (the docs page does not say "on by default"; that earlier wording is UNVERIFIED). Core 26 also seals keys in the LUKS2 header and adds OP-TEE support on Arm (blog above); external I2C/SPI TPMs unsupported [10]. Strict confinement.
- **Customization and community:** Small compared with Desktop; commercial customers (device makers). Forum: forum.snapcraft.io.
- **Licence:** snapd GPL-3.0 [12]; Core images free to download; commercial support is paid.
- **Price:** Free to use; support/fleet services paid (UNVERIFIED amounts).
- **What users love:** Long support window, secure-by-default design (vendor claims; no independent review read).
- **What users complain about:** Board-specific work for Pi and non-TPM boards [10]; learning curve of gadget/kernel snaps (community post cited by the docs search; UNVERIFIED).
- **Latest release:** Core 26 (2026-05-14 docs, announced 2026-05-19); Core 24 was the previous LTS. Core 26 notes say transactional updates and safer U-Boot env; the blog does not mention health-checked rollback, so that stays UNVERIFIED.

## Profile 3. Ubuntu Pro, ESM and Livepatch

- **What it is:** Paid subscription that stretches security patches to **10 years** for Main and Universe (15 with a Legacy add-on) plus Livepatch and compliance tooling [8].
- **Money:** The core revenue engine. Workstation **USD 25/yr**, Server with unlimited VMs **USD 500/yr**; 24/7 support figures on the same page: workstation USD 300, server infra USD 1,775, server full USD 3,400 per machine per year [13]; the page lists these as support add-ons and does not state whether they include the base fee (UNVERIFIED; do not quote as all-in). Weekday support is priced at 50% of 24/7.
- **Base/build:** Delivered as extra apt sources and kernel patches; attached with a Canonical token (account needed).
- **Hardware:** Same as Ubuntu; Livepatch now includes Arm [3]. FIPS 140, DISA-STIG, CIS, FedRAMP, CMMC listed [8].
- **Apps/AI:** Not applicable. Also covers Landscape and "chiselled" minimal containers [8].
- **Offline/sovereignty:** **Needs a Canonical-issued token to attach**; air-gapped mirrors exist (UNVERIFIED). Personal use free for **up to 5 physical machines**, 50 for official community members [8][13]. Compliance list also includes PCI-DSS and Cyber Essentials [8].
- **Security:** Strongest selling point.
- **Community:** Not applicable (commercial).
- **Licence:** Service terms, not open source. **Price:** above. **Love:** a clear 10-year story (my inference). **Complain:** per-machine pricing; consumer-facing nag in Desktop (UNVERIFIED, no source read).
- **Latest:** Always current; 26.04 covered.

## Profile 4. Snaps and the Snap Store

- **What it is:** Canonical's app format (snapd, GPL-3.0, about 2,065 GitHub stars [12]) and its store. Increasingly the default delivery path (Firefox, inference snaps).
- **Money:** Free for publishers; revenue from Core device stores and enterprise "dedicated stores" (UNVERIFIED).
- **Build:** Apps ship their dependencies and run in AppArmor/seccomp sandboxes; automatic updates with rollback to previous revision (snapd documented feature; this pass did not re-read the page).
- **AI:** Used as the delivery mechanism for local models [6][7].
- **Offline/sovereignty:** Sideload possible; default requires the Canonical-run store. Store backend is described as proprietary in an opinion piece [14] (primary confirmation UNVERIFIED). Only one store by default; third-party stores need a Canonical-approved proxy setup (UNVERIFIED).
- **Customization:** snapcraft; large catalogue (count UNVERIFIED).
- **Licence:** snapd GPL-3.0; the store service is not published.
- **What users love:** Auto-updates, sandboxing.
- **What users complain about:** Slow cold start and freezes of the Firefox snap [14][15]; Linux Mint disabled snaps by default over adoption issues (forum thread at forum.snapcraft.io/t/17913, read via search result only) [16]. Canonical says cold start improved about 60% to about 6 s [15].

## Profile 5. Landscape

- **What it is:** Web console to patch, monitor and audit fleets of Ubuntu machines. SaaS, self-hosted, or managed [17].
- **Money:** **No public price on the pricing page** (read 2026-12-07); contact sales for Managed, sign-up for SaaS, whether SaaS is bundled with Pro is UNVERIFIED [17].
- **Base:** Server service plus `landscape-client` (GPL-2.0, 58 stars [12]).
- **Other headings:** Hardware: any Ubuntu host. Apps: no store. AI: none found. Offline: self-hosted "works without internet access" and supports air-gapped installs per the pricing page [17]; licence requirement UNVERIFIED. Security: RBAC, audit, compliance reports. Community: small. Licence: server is proprietary/commercial (UNVERIFIED), client GPL-2.0. Love/complain: no usable forum evidence found (UNVERIFIED). Latest release: not checked (UNVERIFIED).

## Profile 6. MAAS (Metal as a Service)

- **What it is:** Turns racks of bare servers into a cloud-like pool; PXE boots, installs, commissions machines. **MAAS 3.8 is described as the first LTS with up to 15 years of maintenance** (blog dated 2026-11-22; the "up to 15 years" is via the Legacy add-on, not free) [18].
- **Money:** Open source, paid support through Ubuntu Pro. GitHub about 519 stars, licence reported as NOASSERTION by GitHub (it is AGPL-3.0 in Canonical's docs; verify, UNVERIFIED) [12].
- **Fit to OneMind:** Data-centre scale; irrelevant to a home box. Pattern worth noting only: zero-touch install of many machines.
- **Other headings:** Hardware: servers with BMCs. Apps: none. AI: none. Offline: fully on-prem. Community: modest. Price: free software. Love/complain: not researched (UNVERIFIED).

## Profile 7. MicroCloud and LXD

- **What it is:** LXD (AGPL-3.0, about 4,870 stars) runs system containers and VMs; MicroCloud turns 3 or more machines into a small cluster with MicroCeph storage and MicroOVN networking [12][19].
- **Latest:** MicroCloud 3.4.0 LTS bundling LXD 6.10.0 LTS, on Ubuntu 26.04, blog dated 2026-10-19 (re-read and confirmed 2026-12-07); Cluster Manager in beta and CSI driver not re-checked [19].
- **Money:** Free, support via Pro. GitHub: microcloud AGPL-3.0, about 551 stars [12].
- **Offline:** Fully on-prem, no account. Snap-delivered.
- **Fit:** Closest "small cluster" story to a family or field team box with several machines, and an open-source licence. Threat is modest because of the 3-machine minimum and expert audience.
- **Complain:** LXD moved from Linux Containers to Canonical and a licence change to AGPL drew criticism in 2023 (background knowledge, UNVERIFIED here).

## Profile 8. MicroK8s and Canonical Kubernetes

- **What it is:** Two ways to run Kubernetes: MicroK8s (single-snap, Apache-2.0, about 9,392 stars) and Canonical Kubernetes (the newer packaged distro) [12].
- **Latest:** Canonical Kubernetes **1.36 LTS** release notes page dated 2026-12-01 (earlier text said 2026-08-24; wrong), "second LTS release" confirmed [20]. The claim that MicroK8s 1.36 drops the Dashboard addon is not on that page: UNVERIFIED.
- **Money:** free software; support USD thousands per node under Pro/"Charmed" plans; aggregator lists a very wide range, UNVERIFIED [21].
- **Fit:** Direct alternative to our k3s. We chose k3s; do not reopen. Pattern: add-ons switched on with one command.
- **Other headings:** Hardware: runs on a Pi up to servers (UNVERIFIED specs). Offline: possible with a local snap/offline mirror (UNVERIFIED). Apps: Helm and add-ons. Complain: snap-based refresh surprises (community lore, UNVERIFIED).

## Profile 9. HWE kernel and OEM / certified hardware programme

- **What it is:** Ubuntu offers a newer kernel on old releases (HWE: 24.04's HWE stack moves 6.17 to 7.0 with the LTS [2]) and certifies laptops, servers, IoT boards with makers (Dell, Lenovo, HP, NVIDIA etc.) at ubuntu.com/certified.
- **Money:** OEM pre-install deals and certification fees paid by hardware makers (UNVERIFIED amounts).
- **Why it matters:** This is exactly the "modern hardware focus" Zeus worries about: new CPUs get working drivers in Ubuntu first, e.g. Panther Lake via Linux 7.0 [2].
- **Offline/sovereignty:** Certification list is public and free to read; Pro not needed.
- **Complain/love:** Fast new-hardware support is the main praise (no single source). Rising RAM floor is the main complaint [5][9].

## Profile 10. Ubuntu on NVIDIA Jetson and robotics (ROS ESM)

- **What it is:** NVIDIA's Jetson Linux is based on Ubuntu 24.04 (JetPack 7.0, kernel 6.8) [22]. Canonical pledged long-term support for Jetson Thor (Aug 2025), has an official Ubuntu 24.04 image, and the AGX Thor dev kit is certified [22][23].
- **ROS ESM:** Canonical sells paid security patches for ROS (found for ROS 1 Noetic, including content-sharing snaps) [24]. I found no source tying ROS ESM to Thor (UNVERIFIED).
- **Money:** Pro/Core fees; NVIDIA partnership.
- **Fit to OneMind:** D-007 already keeps Jetson on NVIDIA L4T Ubuntu 24.04, so Canonical is both competitor and supplier here. Do not reopen; this is a dependency risk to watch.
- **Price/licence:** Images free; ESM paid.

## Profile 11. Ubuntu AI offerings

- **What it is:** (a) Inference snaps: one command installs a quantized model with a runtime chosen for your chip, exposing a local API; beta announced 2025-10-23 on 24.04 (the Snap Store listing for the Inference Manager shows a latest/stable 1.0.0, so it has likely left beta, but no Canonical GA announcement was found, UNVERIFIED), first models DeepSeek R1 and Qwen 2.5 VL, optimised for Intel CPU/GPU/NPU and Ampere Arm, NVIDIA CUDA optional, with generic CPU fallback [6]. (b) 2026-08-11: Nemotron 3.5 Lightning offered at launch via `snap install nemotron-3-5-lightning` on supported NVIDIA platforms (read directly) [25]; Nemotron 3 Nano Omni followed the same route in April 2026 (search only). (c) Roadmap post by Canonical VP Engineering Jon Seager (It's FOSS, 2026-04-28; everything in it is roadmap, nothing shipped from it; user-facing agentic features "strictly opt-in"; implicit features are not described as opt-in): local-first, open-weight models, snap confinement, "implicit" AI (on-device speech), opt-in "explicit" agentic workflows, cloud only as fallback, **no dates** [7]. Press reported there is **no global AI kill switch** because AI arrives as removable snaps [26] (headline only read; body UNVERIFIED).
- **Shipped vs announced:** Shipped: CUDA/ROCm in archive, Lemonade, inference snaps with several model snaps (GA status UNVERIFIED). Announced: agentic assistant, voice, fleet-wide agent maintenance.
- **Model licences:** not stated by Canonical in the blog read [6]; each upstream licence applies (UNVERIFIED).
- **Offline:** Models run locally; installing needs the store the first time.
- **Gap:** No approval/ledger model for AI actions found; "AI never actuates without human approval" is our rule, not theirs.

---

## Comparison table

| Competitor | Base and updates | Hardware floor | Apps | AI shipped | Offline / account | Licence | Price | Latest |
|---|---|---|---|---|---|---|---|---|
| Ubuntu Desktop/Server 26.04 | Debian-derived; package-based, in-place | 6 GB RAM, 25 GB disk (desktop); 1.5 GB/4 GB server | apt + snaps | CUDA/ROCm, Lemonade, inference snaps (beta 2025, stable listing seen) | Yes / no account | Open source, trademark limits | Free | 2026-04-23 |
| Ubuntu Core 26 | Image of snaps, OTA | 512 MB, 1 GB | Snaps only | via snaps (UNVERIFIED) | Partly / store | snapd GPL-3.0 | Free + paid support | Core 26, 2026-05-14 |
| Ubuntu Pro | Add-on patches | same | n/a | n/a | Token needed | Commercial | USD 25 to 3,400 per machine/yr (support figures may be add-ons) | continuous |
| Snap Store | snapd | any | large | delivery for models | Canonical store | GPL-3.0 client, store closed (UNVERIFIED) | Free | continuous |
| Landscape | server + client | any | no | none | self-host possible | Commercial/GPL-2.0 client | quote | UNVERIFIED |
| MAAS 3.8 | server software | servers | no | none | on-prem | NOASSERTION on GitHub; AGPL-3.0 UNVERIFIED | Free + Pro | 2026-11-22 |
| MicroCloud/LXD | snaps | 3 machines | containers/VMs | none | on-prem | AGPL-3.0 | Free + Pro | 2026-10-19 |
| Canonical K8s / MicroK8s | snaps | modest | Helm/add-ons | none | possible | Apache-2.0 (MicroK8s) | Free + support | 1.36, 2026-12-01 |
| HWE/OEM certified | kernel stack | n/a | n/a | n/a | free list | n/a | OEM-paid | with LTS |
| Jetson / ROS ESM | NVIDIA L4T on Ubuntu 24.04 | Jetson | ROS | none | n/a | mixed | Free + ESM paid | 2025 to 2026 |
| AI (inference snaps) | snap | Intel/Ampere/NVIDIA | models | beta | local; store needed | UNVERIFIED | Free | 2026-08 |

## Patterns worth taking

1. **Inference snaps idea: one command picks the best model build for the chip, with a plain local API** [6]. Take as a Market "model kit" that auto-selects quantization per box (relates to Model Manager vision). Pattern only; do not copy code.
2. **Core's rule "encrypt by default when TPM + Secure Boot exist, tell the user plainly when not"** [10]. Our `os/secureboot` can show a clear "this box is / is not encrypted" line in the dashboard.
3. **Opt-in telemetry replaced by one consent screen (Ubuntu Insights)** [2]. Good wording model for our no-account, no-telemetry stance.
4. **Long, honest support windows (5/10/15 years)** [3][8][11]. Publish ours and what the signed update key promises.
5. **MicroCloud: three machines form a cluster with one guided command** [19]. Copy for "add a second box" in our fabric.
6. **MicroK8s add-on switches** [20]. Model for one-step Market kits.
7. **Certified-hardware list** [23]. We need our own "tested on" page with real device results.
8. **Firefox snap lesson** [15]: sandboxing cost startup time; measure cold start of every Market app and show it.

## Where OneMind is already stronger (only with repo evidence)

- **Owner-held keys and no account (partly backed):** backup keys and emergency kit are built (CORE-BACKUP-2 done, #32) and the YubiKey root-key ceremony is written (`os/update/CEREMONY.md`) but NOT yet run, so no release is signed by the owner's keys today; on-box accounts (Kanidm, UMB-ACCT-1) are `todo`. Say "designed and tooled", not "already stronger", until the ceremony is done. Ubuntu Pro and the Snap Store need Canonical in the loop [8][13]. Downgraded in fact-check.
- **Atomic A/B update with health-gated rollback** for the whole box: RAUC image, health gate (`os/gate/onemind-health-gate`) and TUF updater exist (PR 10 merged, OS-UPDATER #15 done); not yet proven on real hardware and the local update socket is still missing (CORE-UPDATE-2 in-progress). Fact-check: backed by code, wording softened. Ubuntu Desktop/Server update in place. Ubuntu Core has a similar idea but for device makers, not owners (rollback detail UNVERIFIED).
- **AI never actuates without human approval:** gateway approvals and audit ledger (PR 9, PR 24 done); Canonical's published plan is opt-in agentic, but no approval ledger was found [7].
- **App scan gate before an app runs:** gateway scan gate (PR 24 done), but STATUS records that 4 of 9 of our own apps fail their scan (W2-HERMES), and the plugin scan gate (DEV-PLG-12) is `todo`. Snap Store has review/confinement; comparison is partial. Downgraded in fact-check.
- **Lighter floor goal:** our target is old machines; Ubuntu now asks 6 GB RAM [4][5]. Needs a measured result on our image before we say "lighter" in public (UNVERIFIED for us).
- **Single product for the family/field team (in progress)**: dashboard, CLI, mesh (CORE-NET-P1 done) and desktop client exist; phone sign-in is `in-review` (#63) and as of STATUS 2026-11-21 several mesh enrolment rows are `todo`. A goal, not yet a shipped fact. Downgraded in fact-check.

## Where they are ahead of us (honest)

- **Money, people, time:** about USD 345M revenue and a team of roughly 600 to 1,300 people (staff count UNVERIFIED, see Profile 1) [1] versus a solo founder plus agents.
- **Hardware coverage and certification:** thousands of certified machines, OEM pre-installs, kernel 7.0 on day one [2][23]. Our Pi 5 image was `todo` at the last STATUS (PLAN-E10), though `os/boards/rpi5` exists in the repo; treat as not shipped.
- **Mature fleet tools** (Landscape, MAAS, Pro) and 10 to 15 year support promises we cannot make yet [8][11][18].
- **Signed, shipped, trusted releases:** ours is not signed yet (YubiKey ceremony pending per project notes).
- **Mindshare:** Ubuntu is the default people reach for; Canonical's AI is shipping local models through inference snaps today [6][25].
- **Kubernetes, clustering, LXD VMs** are production-grade with LTS [19][20].

## Threat ratings (0 = none, 5 = could take our users)

| Item | Rating | Why |
|---|---|---|
| Ubuntu Desktop/Server 26.04 | 4 | Default choice, supported to 2031, new-hardware first; users can add k3s and be "good enough" |
| Ubuntu Core | 4 | Same architecture as ours, 15-year support, FDE; lacks owner product and approvals |
| Ubuntu Pro | 2 | Only matters to businesses; shows the price a competitor can charge |
| Snap Store | 3 | Shapes what apps users expect; flaws are our opening |
| Landscape | 1 | Enterprise fleet console, not for homes |
| MAAS | 1 | Data-centre scale |
| MicroCloud/LXD | 2 | Good for a hobbyist cluster; expert-only |
| Canonical K8s / MicroK8s | 2 | Alternative to k3s; we already chose |
| HWE/OEM certified | 3 | Wins the "does it run my new laptop" fight |
| Jetson / ROS ESM | 3 | Supplier and competitor in one; robotics is parked for us |
| Ubuntu AI (inference snaps) | 3 | Fast mover; shipping models since 2025, could become a polished local-AI default |

## What to watch next year

1. Whether Canonical declares inference snaps generally available and whether Canonical ships its agentic assistant and with what approval design [6][7].
2. Whether RAM floors keep rising or Canonical sells a "light" edition [4][5].
3. Ubuntu Core 26 uptake, price, and whether Core gets a consumer-friendly installer (Core 26 shipped May 2026 [10]).
4. Snap Store licence/third-party store changes and the Firefox/Snap complaint trend [14][15].
5. Jetson Thor image maturity versus NVIDIA's own L4T, which affects D-007's Jetson line [22][23].
6. Canonical's financial results and any IPO talk (not verified; dev.to article seen in search only, UNVERIFIED).
7. Whether Canonical offers a written trademark/redistribution deal; D-007 reopens only for that or a bootc pass.

## Not confirmed in this pass (UNVERIFIED list)

Exact Core rollback rules; Core pricing; Landscape price and latest version; Snap Store backend licence and app count; ESM for ROS on Thor; MAAS licence; inference snap model licences and GA status; exact Ubuntu package count; Companies House filing read directly.

## Sources (all read 2026-12-07 unless noted)

1. Phoronix, Canonical 2025 revenue: https://www.phoronix.com/news/ubuntu-canonical-did-345m-2025
2. Ubuntu 26.04 release notes summary: https://documentation.ubuntu.com/release-notes/26.04/summary-for-lts-users/
3. Release announcement (date, support, flavours, upgrade): https://discourse.ubuntu.com/t/ubuntu-26-04-resolute-raccoon-lts-released/80833
4. Release notes (requirements via search result): https://documentation.ubuntu.com/release-notes/26.04/
5. OMG Ubuntu, system requirements: https://www.omgubuntu.co.uk/2026/04/ubuntu-2604-system-requriments
6. Canonical, inference snaps (2025-10-30): https://ubuntu.com/blog/genai-inference
7. It's FOSS, Ubuntu AI roadmap (2026-04-28): https://itsfoss.com/news/ubuntu-is-getting-ai/
8. Ubuntu Pro: https://ubuntu.com/pro
9. Heise, RAM above Windows 11: https://heise.de/-11248927
10. Ubuntu Core system requirements: https://documentation.ubuntu.com/core/reference/system-requirements/
11. Ubuntu Core: https://ubuntu.com/core
12. GitHub API stars/licences via api.github.com/repos/canonical/{snapd,lxd,microk8s,maas,microcloud,landscape-client}
13. Pro pricing: https://ubuntu.com/pricing/pro
14. HackerNoon on snap frustration: https://hackernoon.com/why-linux-users-are-frustrated-with-snap and Mozilla Connect thread https://connect.mozilla.org/t5/discussions/firefox-as-a-snap-package/td-p/4704
15. Canonical, Firefox snap performance: https://ubuntu.com/blog/improving-firefox-snap-performance-part-3
16. Snapcraft forum, Mint disables snaps: https://forum.snapcraft.io/t/linux-mint-20-disables-deb2snap-packages-and-snaps-growing-external-adoption-problem/17913
17. Landscape pricing page: https://ubuntu.com/landscape/pricing
18. MAAS 15-year LTS: https://canonical.com/blog/15-years-of-long-term-support-for-bare-metal-automation-with-maas
19. MicroCloud and LXD LTS 2026: https://canonical.com/blog/microcloud-and-lxd-lts-releases-2026
20. Canonical Kubernetes 1.36 notes: https://documentation.ubuntu.com/canonical-kubernetes/latest/releases/snap/1.36/
21. CostBench listing (third party, weak): https://www.costbench.com/software/container-platform/canonical-kubernetes/
22. NVIDIA JetPack 7.0: https://developer.nvidia.com/embedded/jetpack/downloads/archive-7.0
23. Canonical on Jetson Thor: https://ubuntu.com/blog/nvidia-jetson-thor-ubuntu-support and certification https://ubuntu.com/certified/202508-37859
24. Canonical ROSCon 2024: https://canonical.com/blog/roscon24
25. Nemotron 3.5 Lightning: https://canonical.com/blog/nvidia-nemotron-3-5-lightning
26. Phoronix, AI kill switch: https://www.phoronix.com/news/ubuntu-ai-kill-switch-opt-in (page blocked 403 when fetched; headline from search only)

Fact-check 2026-12-07: 25 claims re-checked, 16 corrected.
