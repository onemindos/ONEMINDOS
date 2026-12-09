<!-- SPDX-License-Identifier: Apache-2.0 -->
# Hardware enablement: how each camp reaches new and old machines, and what OneMind should do

**Written 2026-12-07.** Cross-cut over the 14 group files in `../groups/` (already fact-checked; cited here as `[group-file]`) plus three primary pages read today. Locked decisions are not reopened: D-007 (Debian 13 base; Debian kernel on x86_64/arm64, Raspberry Pi kernel on Pi 5; Jetson on NVIDIA L4T; Ubuntu a light CI hedge) and the 2026-12-05 founder call (gap in newest hardware is "met with the backports kernel"). `UNVERIFIED` = not confirmed from a primary source.

## The answer first

1. **"Ubuntu wins on modern hardware" is not about a better kernel. It is a system of four things:** (a) a newer kernel offered on an old LTS (HWE) or a vendor-tuned one (OEM), (b) a public list of certified machines, (c) hardware makers paying and testing for it, (d) one driver tool that picks NVIDIA for you. A Debian-based OS can copy (a) and (d) with free parts, and can build a small version of (b). It cannot buy (c) yet.
2. **Debian 13 is not far behind on the kernel.** Today Debian stable carries Linux 6.12.x, while `trixie-backports` already carries 7.3.4, and Ubuntu 26.04 ships 7.0 ([Debian tracker](https://tracker.debian.org/pkg/linux), read 2026-12-07; [Ubuntu lifecycle](https://ubuntu.com/kernel/lifecycle), read 2026-12-07). The gap is process (testing, a list, a switch), not code.
3. **Our repo has most of the raw parts already:** a non-free-firmware layer, a separate NVIDIA board, a Pi 5 board, a Jetson board. What is missing is the *promise* around them: a tested-on list, a newer-kernel switch that is safe with A/B rollback, and measured minimum specs.
4. **Old hardware is our open lane.** Ubuntu 26.04 raised its desktop RAM figure to 6 GB (up from 4 GB) [ubuntu-and-canonical]; Debian itself sets no hardware floor beyond what the kernel needs ([Debian 13 install manual](https://www.debian.org/releases/trixie/amd64/ch02s01.en.html), read 2026-12-07). Memory prices rose in 2026 [ai-native-boxes]. "Runs on the PC you already own" is a stronger story than a year ago, but only if we publish measured numbers.
5. **NVIDIA and Secure Boot are the pain in every camp** (Fedora, Universal Blue, Pop!_OS, Zorin, Omarchy all have open complaints). Our signed-boot plan (D-019) makes this worse for us unless we design the driver path first.

Terms (first use): **Kernel** = the core of the OS that talks to hardware. **HWE** = Hardware Enablement, Ubuntu's newer kernel on an older release. **OEM kernel** = a kernel tuned with a laptop/server maker for specific models. **Firmware** = small programs loaded into a chip (Wi-Fi, GPU) to make it work; often closed source. **Backports** = Debian's official place for newer package versions rebuilt for stable. **DKMS** = a tool that rebuilds out-of-tree drivers (such as NVIDIA's) for each new kernel. **UKI** = a single signed boot file holding kernel plus startup code. **BSP** = board support package, a chip maker's own software bundle for a board.

## Comparison table: how each camp reaches hardware

| Camp (projects) | New-hardware method | Old-hardware reach | NVIDIA | ARM / boards | Firmware policy | Published floor | Source |
|---|---|---|---|---|---|---|---|
| **Ubuntu LTS** (Desktop/Server 26.04) | GA kernel 7.0 plus HWE stream on older LTS (24.04 HWE moves to 7.0); desktop installs track HWE by default, servers opt in; separate OEM kernel track on certified models | Falling: desktop 6 GB RAM, 25 GB disk | CUDA in archive; `ubuntu-drivers` picks driver | arm64; Pi images (26.04 UNVERIFIED); Jetson certified | Closed firmware included by default | 6 GB / 25 GB desktop; 1.5 GB / 4 GB server | [lifecycle](https://ubuntu.com/kernel/lifecycle), [ubuntu-and-canonical] |
| **Ubuntu Core 26** | Same kernel work, delivered as kernel snaps per board | Minimum 512 MB RAM, 1 GB storage | Jetson via vendor pages | amd64, arm64, armhf, riscv64; Pi needs custom gadget/kernel snaps | Per-board gadget | 512 MB / 1 GB | [ubuntu-and-canonical] |
| **Ubuntu spins** (Pop!_OS, Mint, Zorin, elementary, Kubuntu, TUXEDO OS) | Inherit HWE (Mint 27 beta, elementary 8.1.1 on 6.17); Pop ships its own newer kernel (7.2) and NVIDIA 595; TUXEDO ships its own drivers on its own laptops | Mint 2 GB RAM, Zorin 2 GB (Lite edition back in 18.1) | Pop: separate NVIDIA ISO; Zorin and Pop both have open breakage threads after kernel updates | Pop: ARM64 ISOs incl. Thelio Astra; elementary 8.1 ARM64 | Closed firmware included | Pop 4 GB / 16 GB | [ubuntu-based-desktops] |
| **Debian** (our base) | Stable kernel 6.12.x with security fixes; newer kernel 7.3.x via `trixie-backports`, opt-in | No stated floor; i386 gone, amd64, arm64, armhf, ppc64el, riscv64, s390x | `nvidia-driver` in non-free; DKMS | Six architectures; Pi uses Raspberry Pi's own kernel | `non-free-firmware` component is official and in the installer since 12 | None set by Debian | [tracker](https://tracker.debian.org/pkg/linux), [install manual](https://www.debian.org/releases/trixie/amd64/ch02s01.en.html) |
| **Debian derivatives with hardware pull** (Proxmox VE 9.3, TrueNAS, Raspberry Pi OS, LMDE 7, MX 25, UGOS Pro) | Proxmox: Linux 7.0 default, 7.3 opt-in; TrueNAS own 6.18 kernel; Pi OS: Raspberry Pi kernel 6.18 | MX/antiX strongest on old PCs (antiX 32-bit); Pi OS Pi 3 to Pi 5 | TrueNAS 580 driver, Pascal/Maxwell/Volta dropped | Proxmox arm64 edition; Pi OS 32/64-bit | Mostly closed firmware allowed | Proxmox/TrueNAS minimums UNVERIFIED | [nas-and-virtualization], [ubuntu-based-desktops] |
| **Fedora and image-based** (Workstation, Atomic, Universal Blue, SteamOS, Vanilla OS, Endless) | Fedora ships new kernels within weeks of upstream (Fedora 45 GA 2026-11-03); Bazzite images add handheld and driver patches | Not a focus; minimums often UNVERIFIED | Universal Blue: separate NVIDIA image; Atomic needs a key enrolled with `mokutil` under Secure Boot | Fedora x86-64 + ARM; Endless Pi 4/5 branch Jan 2026 | Closed firmware via RPM Fusion/images | Mostly UNVERIFIED | [fedora-and-atomic] |
| **Arch family** (Arch, CachyOS, EndeavourOS, Manjaro, Garuda, Omarchy) | Rolling: kernel 7.3.x on release day (Arch ISO 2026.12.01 on 7.3.6; CachyOS 7.3.5) | CachyOS needs x86-64-v3 CPU for best builds; EndeavourOS 4 GB / 15 GB; Garuda 4 GB / 30 GB | Arch dropped Pascal and older in driver 590; CachyOS `chwd` picks drivers | Omarchy: DGX Spark, Snapdragon, Apple Silicon installer; Arch ARM is a separate project | Closed firmware included | CachyOS 3 GB min | [arch-and-omarchy] |
| **Enterprise** (RHEL, SLES, Oracle) | Certified-hardware lists with vendors (HCL); kernel frozen with backported drivers for 10+ years | Long, but vendor-limited | Vendor-supported drivers | Fleet ARM | Vendor-signed | Published | [enterprise-linux] |
| **Home NAS boxes** (Synology, QNAP, UGREEN, Unraid) | Own boxes only; UGREEN on Debian with an open BIOS that accepts other OSes; Unraid kernel 6.18.x | Synology: own boxes only; drive lock-in reversed after a backlash in DSM 7.3 | QNAP RTX/NPU boxes | Mostly x86 | Closed | No HCL on Unraid | [nas-and-virtualization] |
| **Robotics and AI boxes** (ROS 2, Jetson, DGX Spark, Olares) | Chip maker's BSP: Jetson Linux 39.2 + kernel 6.8 + Ubuntu 24.04 (Thor); ROS 2 Tier 1 is Ubuntu 26.04, Debian 13 only Tier 3 | None; dev kits only | The whole point | NVIDIA Jetson, AMD, Arm | Vendor-owned | n/a | [robotics-and-drones], [ai-native-boxes] |
| **Other** (Home Assistant OS, ChromeOS Flex, Talos/Kairos/Flatcar) | HAOS: curated board list (Green, Pi, x86 generic); Flex: certified models only; Talos: fixed support matrix | Flex only certified models | n/a | Boards by list | Closed allowed | Flex 16 GB storage | [smart-home-and-iot], [fedora-and-atomic], [edge-and-immutable] |

## Recurring patterns (and who shows them)

**P1. A kernel track separate from the OS release.** Newer hardware needs a newer kernel; nobody tells users to wait two years for a new OS.
- Ubuntu HWE rolls a new kernel onto an old LTS ([lifecycle](https://ubuntu.com/kernel/lifecycle)). Proxmox runs 7.0 by default with 7.3 opt-in [nas-and-virtualization]. Debian backports has 7.3.4 beside stable 6.12.x ([tracker](https://tracker.debian.org/pkg/linux)). Fedora and Arch simply roll.
- Lesson: the best version is *default stable, opt-in new*, with the choice visible in a menu. Ubuntu changes the default for desktops; servers stay on the old one.
- Caution: Debian's backports page says nothing about security support for backports (read 2026-12-07, [wiki](https://wiki.debian.org/Backports)); the kernel track's security promise must be checked at backports.debian.org before we advertise it. UNVERIFIED.

**P2. A certified or tested-on list is the trust signal, not the kernel.**
- Ubuntu certifies laptops, servers and boards with makers at ubuntu.com/certified (Dell, Lenovo, HP, NVIDIA; Jetson AGX Thor certified) [ubuntu-and-canonical]. ChromeOS Flex supports only certified models [fedora-and-atomic]. HAOS has a board list. Talos and Synology are the strict end: only listed hardware.
- Counter-example: Unraid, Arch and CachyOS publish no list and survive on community reports [nas-and-virtualization]. TrueNAS and Unraid users self-certify on forums.
- Lesson: a list sells to non-technical buyers; community reports are enough only for power users.

**P3. Hardware makers fund and ship the OS.** The camp with real hardware pull usually sells hardware.
- System76 (Pop!_OS, Thelio), TUXEDO (own drivers, own kernels), Valve (SteamOS on Deck and Steam Machine), Raspberry Pi Ltd (Pi OS and its kernel), Synology/QNAP/UGREEN, Canonical OEM deals, NVIDIA (L4T) [ubuntu-based-desktops, fedora-and-atomic, nas-and-virtualization].
- TUXEDO leaving Ubuntu for Debian Testing in 2026 (reasons: stale LTS software, Snap pressure) shows a hardware maker can use Debian as the base [Linuxiac 2026-07-07, via ubuntu-based-desktops]. That supports D-007 and is a partner lead.

**P4. NVIDIA is solved by shipping a separate image or a driver picker, and it still breaks.**
- Universal Blue and Pop!_OS publish separate NVIDIA images; Fedora Atomic needs a key enrolled for Secure Boot; CachyOS needs `chwd -a -f` after updates; Zorin and Pop have kernel-update threads [fedora-and-atomic, arch-and-omarchy, ubuntu-based-desktops].
- Drivers drop old GPUs on a schedule (Arch driver 590, TrueNAS 580 drop Pascal, Maxwell, Volta) [arch-and-omarchy, nas-and-virtualization]. Say which GPU generations we support.
- Our repo already follows the right pattern: a separate board with its own update channel so a GPU box never takes a driverless update (`os/boards/x86_64-efi-nvidia/README.md`).

**P5. Firmware: almost everyone ships closed firmware; the open-only option is a niche.**
- Ubuntu, Fedora, Arch, Pop and Mint include it. Debian made a `non-free-firmware` component official. Fully open stacks are PureOS and similar [ubuntu-based-desktops]; Proxmox/XCP-ng avoid some proprietary parts [nas-and-virtualization].
- Our repo: `FIRMWARE=yes` is default and `FIRMWARE=no` is a checked, fully open image with a build that fails if anything closed leaks in (`os/rootfs/Containerfile`, `os/rootfs/firmware/README.md`). That is a rare, sovereign-friendly feature; nobody in the groups ships it as a visible switch.

**P6. ARM and boards are served by a vendor kernel, not the mainline one.**
- Raspberry Pi OS uses Raspberry Pi's kernel (Debian-based, Pi 3 to Pi 5) [ubuntu-based-desktops]. Jetson uses NVIDIA's BSP, Ubuntu 24.04 rootfs [robotics-and-drones]. Endless added Pi 4/5 in Jan 2026 [fedora-and-atomic]. Pop ships ARM64 ISOs; deepin reaches ARM64, Loong64 and a RISC-V preview [ubuntu-based-desktops].
- Our repo matches D-007: Raspberry Pi's kernel on Pi 5. But `PLAN-E10` (Pi 5 image) and `PLAN-E11` (Jetson floor) are still `todo` in `docs/leap/STATUS.md`, and Jetson cannot be redistributed as an image because of NVIDIA's licence (`os/boards/jetson-orin/README.md`).

**P7. Minimum specs are published by the camps that sell to normal people, and they are creeping up.**
- Ubuntu desktop 6 GB (was 4), Pop 4 GB, Mint 2 GB, Zorin 2 GB, Garuda 4 GB, CachyOS 3 GB, deepin 8 GB listed [group files above]. Ubuntu Core 512 MB. Many projects publish nothing (Omarchy, Manjaro, Unraid, TrueNAS today).
- Lesson: a measured floor for our image is cheap marketing against Ubuntu. We have no such measurement yet (`docs/HARDWARE.md` lists the lab devices but not a tested-minimum table).

**P8. Rolling releases get new hardware first and break it first.**
- Omarchy issue tracker: kernel 7.3.6 hangs on Ryzen + RTX 4060 Ti; LUKS boot hang with a Thunderbolt dock; DisplayLink missing under Secure Boot lockdown [arch-and-omarchy]. Zorin 18.1 breaks GPU, Bluetooth, Wi-Fi drivers after updating [ubuntu-based-desktops].
- Lesson: for an appliance, "new kernel" must be opt-in and rollback-safe. Our A/B slots plus health-gated rollback are exactly the missing guard on this axis (Debian-based Proxmox, TrueNAS and Unraid roll back by hand or not at all [nas-and-virtualization]).

**P9. Appliance vendors restrict hardware, and users resent it.**
- Synology restricted third-party drives in 2025 and reversed after backlash in DSM 7.3 ([Tom's Hardware, via nas-and-virtualization]). UGREEN keeps an open BIOS so other OSes install. Lesson: certification should be a recommendation list, never a lock.

## What this means for OneMind

Status of our repo used below: `docs/leap/STATUS.md` (Pi 5 image `todo`, Jetson `todo`, GPU enablement CORE-DOGFOOD-5 `todo`, GPU passthrough UMB-MACH-9 `todo`, Pi storage lab UMB-STOR-10 `todo`; x86 mini PC metal run in review); D-007, D-011, D-013 (bootc test on a real Pi 5 before G1 2026-12-13), D-019, D-020.

### TAKE (copy the pattern as it is)

| # | What | From | Tied to our repo today | Concrete next step |
|---|---|---|---|---|
| T1 | **Default stable, opt-in newer kernel** | Proxmox 7.0/7.3, Ubuntu HWE | Founder call 2026-12-05 already says "backports kernel". Debian trixie-backports has 7.3.4 vs stable 6.12.x. Repo only mentions backports for one package (`os/versions.lock.yaml`), no kernel track yet | Add a second kernel option to the x86_64-efi board (own RAUC `compatible` suffix like the NVIDIA board, so a box only takes updates built for its track). Gate it on the existing boot-health check and A/B rollback. Confirm backports security cadence first |
| T2 | **A "tested on" list with real results** | Ubuntu certified list, HAOS board list | None. `docs/HARDWARE.md` lists lab machines only. Ubuntu report already says "we need our own tested on page" [ubuntu-and-canonical] | Create `docs/hardware/TESTED-ON.md` plus a dashboard page. One row per machine: CPU, RAM, GPU, Wi-Fi chip, kernel track, result (works / works with note / fails), date, who ran it. Start with the R530, the Dell AIO, Beelink, Pi 5 |
| T3 | **Firmware choice visible to the owner** | Debian non-free-firmware; our own `FIRMWARE=no` | Built and checked in `os/rootfs/Containerfile` | Surface it in the install wizard text ("closed firmware: on/off, what stops working") and in the SBOM. Docs only, no new build |
| T4 | **Separate GPU image or board with its own update channel** | Universal Blue, Pop!_OS NVIDIA ISO | `x86_64-efi-nvidia` board exists | Add a list of supported NVIDIA generations to its README (what Debian's driver version supports), and test Secure Boot with it (see risk R2) |
| T5 | **Published, measured minimum spec** | Ubuntu, Mint, Pop | Not measured. Perf budget exists for gateway memory (150 MiB idle) but not a whole-box floor | Run the image headless and with desktop on a 2 GB, 4 GB and 8 GB VM and one old real PC; publish "works / usable / comfortable" |

### ADAPT (copy the idea, change the method for our stack)

| # | What | Why change it | Next step |
|---|---|---|---|
| A1 | **Hardware database fed by the box itself** (like Ubuntu's certification, but sovereign) | Ubuntu's list is paid by makers. We have no makers yet, and "no outside account" rules out silent telemetry | Add an owner-triggered "hardware report" button: `onemind hw-report` produces a file (CPU, PCI/USB ids, firmware loaded, kernel track, health result) the owner can post or export. Aggregated list is maintained in the repo by hand at first. Opt-in only, to fit the sovereign rule |
| A2 | **Hardware partner path** (System76/TUXEDO/UGREEN style) | They ship their own OS; we want them to ship ours | Open two conversations after G1: TUXEDO (already moving to Debian Testing) and UGREEN (open BIOS, Debian-based UGOS). Offer the OEM program already in D-002 revenue plan; the ask is "ship and test our image on one model" |
| A3 | **Raspberry Pi kernel track** | Pi uses its own kernel; ours must stay inside RAUC + tryboot (`os/boards/rpi5`) | Finish PLAN-E10 and D-013's bootc test before G1; record Pi results in T2 |
| A4 | **Driver picker** (`ubuntu-drivers`, CachyOS `chwd`) | We use an A/B image, so drivers cannot be installed live | Make the picker choose among prebuilt boards/tracks at install time; no live DKMS builds on the box |
| A5 | **Jetson via NVIDIA's own BSP** | Licence prevents redistributing a modified image | Keep the "install on top of unmodified L4T" approach in `os/boards/jetson-orin`; ask Canonical/NVIDIA question Z-01 only when robotics is un-parked |

### AVOID

| # | What | Why |
|---|---|---|
| V1 | **Rolling the kernel by default** (Arch, Omarchy) | Their trackers show the cost: hangs on common GPU/dock combinations [arch-and-omarchy]. Appliance trust beats first-day support |
| V2 | **Hardware lock-in or paid-only certification** (Synology 2025 drive policy, ChromeOS Flex "certified only") | Clashes with "runs on almost any machine" and sovereignty. Our list advises, never blocks |
| V3 | **Promising the Ubuntu hardware level** | Ubuntu has thousands of certified machines and kernel 7.0 on day one [ubuntu-and-canonical]. Say "tested on N machines" with the real number |
| V4 | **Copying anyone's code**: Ubuntu's HWE meta-packages and `ubuntu-drivers`, Universal Blue scripts, `chwd` | Rule: copy patterns, not code. Debian already has `trixie-backports` and `nvidia-detect` as native tools; use them first (Debian native first rule) |
| V5 | **Building our own kernel** unless Debian has no way | Rule "Debian native first". Only Raspberry Pi's kernel is justified (vendor kernel, per D-007) |

## Answering the question: what should a Debian 13 OS do to match Ubuntu without giving up stability

| Ubuntu advantage | Debian-native answer | What we build around it | Priority |
|---|---|---|---|
| HWE kernel | `trixie-backports` kernel (7.3.x today) | A/B track with its own RAUC `compatible`, health-gated, owner chooses | 1 |
| Certified list | none in Debian | Tested-on list + owner hardware report | 1 |
| Firmware included | `non-free-firmware` component | Already built; make it a visible switch | 2 |
| NVIDIA picker | `nvidia-detect`, `nvidia-driver` in non-free | Prebuilt NVIDIA board; list of GPU generations | 2 |
| OEM partnerships | none | TUXEDO, UGREEN, Raspberry Pi conversations | 3 (after G1) |
| Livepatch (no-reboot kernel fixes) | none native in Debian | Not needed: A/B reboot is fast and rollback-safe | skip |

## The 5 biggest risks to us on this axis

1. **R1. Newest hardware silently fails on first boot and the buyer blames the OS.** Debian stable is on 6.12; recent CPUs, Wi-Fi 7 chips or laptop sensors may need 7.x. Without a tested-on list and a visible kernel switch, the first user finds out by failing. Mitigation: T1 + T2 before any public download.
2. **R2. Secure Boot (D-019) plus NVIDIA drivers is a known trap.** Fedora and Universal Blue users need a key enrolled for NVIDIA modules; Omarchy users lose DisplayLink under lockdown [fedora-and-atomic, arch-and-omarchy]. Our owner-key model could produce a box where signed boot works and the GPU does not. Mitigation: test signed UKI with the NVIDIA board on a real machine before the key ceremony, and decide whether driver modules are signed with the owner key (open question for Zeus, not decided).
3. **R3. The robotics and AI-chip world is Ubuntu-first.** ROS 2 Tier 1 is Ubuntu 26.04, Debian 13 only Tier 3; Jetson Thor ships Ubuntu 24.04 with Canonical long-term support [robotics-and-drones, ubuntu-and-canonical]. We depend on Canonical for Jetson, and cannot ship a Jetson image at all because of the licence. Mitigation: host these tools in containers; keep robotics parked as decided (2026-11-14).
4. **R4. Pi 5 and board support is still unfinished.** PLAN-E10 and PLAN-E11 are `todo`; the Pi 5 is "the weakest point in the research" per `docs/HARDWARE.md`; D-013's bootc test could reopen D-007. Competitors already ship Pi (Raspberry Pi OS, Endless 6.0.10, Omarchy on Pi 4). Mitigation: finish the Pi 5 soak and publish the results, pass or fail.
5. **R5. Omarchy and CachyOS set the polish bar for new laptops, with money.** Omarchy: about $24 million pledged, supports Snapdragon and Apple Silicon, can hire kernel engineers [arch-and-omarchy]. TUXEDO and System76 own laptop drivers. On a new laptop, a rolling distro will "just work" sooner than our stable track. We should not compete on laptops first; compete on the box, and say so.

## Open items for builders (UNVERIFIED today)

- Debian backports security support for the kernel (read backports.debian.org policy; the wiki page did not state it).
- Whether `linux-image-*-bpo` works with signed UKI build in `os/assemble` and with RAUC bundle `compatible` handling.
- Pi 5 kernel upstream status versus Raspberry Pi's kernel for Debian 13 (not read today).
- Minimum RAM of our own image (never measured).
- Ubuntu certified-list size today (page not fetched; Ubuntu report cites individual certifications only).
- Proxmox and TrueNAS published minimum specs.

## Sources read today (2026-12-07)

- Debian kernel package state: https://tracker.debian.org/pkg/linux (stable 6.12.117-1, stable-security 6.12.121-1, trixie-backports 7.3.4-1~bpo13+1, testing 7.3.6-1).
- Debian backports: https://wiki.debian.org/Backports (opt-in per package, low priority by default; no kernel statement or security statement on the page).
- Debian 13 hardware: https://www.debian.org/releases/trixie/amd64/ch02s01.en.html (no hardware floor beyond kernel and toolchain; six architectures).
- Ubuntu kernel lifecycle: https://ubuntu.com/kernel/lifecycle (HWE rolling, desktop tracks HWE by default, OEM track, support table: 7.0 on 26.04 standard security to May 2031).
- All group-file claims are quoted from `../groups/*.md` with their original sources and caveats; where those files say UNVERIFIED, so does this file.
- Repo facts: `docs/DECISIONS.md` D-007; `docs/leap/ROADMAP.md` (2026-12-05 call); `docs/leap/STATUS.md`; `os/rootfs/firmware/README.md`; `os/boards/x86_64-efi-nvidia/README.md`; `os/boards/jetson-orin/README.md`.
