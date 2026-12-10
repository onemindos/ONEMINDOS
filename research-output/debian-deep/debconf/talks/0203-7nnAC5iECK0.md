<!-- SPDX-License-Identifier: Apache-2.0 -->
# Beyond Yocto: Exploring Debian for Embedded Linux Development

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=7nnAC5iECK0 |
| Event and speaker | DebConf24 (from the archive link in the transcript header). Speaker: a system software engineer at Texas Instruments, first name heard as Karthik or Kartik (spelling UNCERTAIN); surname not stated in the talk. |
| Length | 38 minutes (about 28 minutes of talk, 10 of questions) |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — confirms our choice of Debian and our build method, but teaches almost nothing new; the one useful part is the licence-manifest gap. |

## The answer first

This is a beginner-level comparison of Yocto (a toolkit that compiles a whole custom Linux from source) and Debian (ready-made packages) for small devices, given by a chip maker's engineer.
It confirms what we already decided: Debian with a scripted image builder is faster, cheaper and easier for a small team than Yocto.
The single useful lesson is a warning: Debian's licence files are not complete or uniform, so a per-image licence list cannot be trusted blindly.
The most useful thing to do: check how our licence tracking handles packages whose copyright file is not machine-readable or says "unknown".

## What the talk says

- [00:44] The speaker works at Texas Instruments (TI) on its Sitara and Jacinto chip families, on Yocto, on Debian enablement and on demo applications. He says TI follows an upstream-first approach (send changes to the original projects first).
- [02:00] A Linux distribution is a set of choices: kernel, compiler tools, init system (the first program that starts everything else), graphics, package manager, package sources and default apps.
- [02:46] For embedded Linux (Linux inside a device) the common choices are Yocto, Debian and its derivatives, Buildroot and OpenWrt. He sets the last two aside: Buildroot aims at very minimal systems and OpenWrt at networking gear.
- [03:47] Yocto is not a distribution but a distribution builder. It holds "recipes" (small files saying where to fetch source code and how to compile it). Its tool BitBake reads the recipes, compiles everything on the build machine and produces an image to flash. Almost all chip and board vendors support it.
- [04:53] Yocto is built from "layers": a core (OpenEmbedded-Core), extra package layers, a vendor layer for board support (the vendor's kernel, U-Boot bootloader and firmware; TI's is meta-ti), and your own layer on top. Output packages are in the IPK format, installed with opkg (a lighter cousin of dpkg).
- [07:38] Debian is a binary distribution: packages are already compiled. He quotes more than 63,000 packages, five years of long-term support and a reputation for stability and security updates.
- [08:17] The "unclean" way to make a Debian device image: download someone's root filesystem, enter it, remove and add packages by hand, clean up, ship. Risk: you forget to clean something, such as SSH keys or proxy settings, and ship it.
- [09:59] The clean way: an image builder. debootstrap, mmdebstrap and bdebstrap build a base system from a short configuration file listing packages, custom settings and extra package repositories. Open tools built on this idea: TI's ti-bdebstrap, the BeagleBoard image builder, and Armbian (many community boards).
- [11:41] Comparison for developers. Yocto has a steep learning curve and you must work out which layers depend on which. Debian is mostly editing a package list. Yocto ships a cross-compile kit (build on a PC for the board); on Debian you use a chroot or compile on the board itself, which is slow.
- [14:04] Build time and cost. TI's default Yocto image takes four to five hours on a 64-core server, and eight to ten hours on an ordinary laptop. Their Debian image takes under half an hour, because nothing is compiled.
- [15:39] Where Yocto wins: you can patch any component at build time for speed (his example is Mesa, the graphics library), and you can strip the image far below what Debian's essential packages allow. In Debian you would have to rebuild the package and host it in your own repository.
- [17:27] Kernel and bootloader: in Yocto they come from the vendor layer as part of the build. For Debian, TI builds a kernel .deb and serves it from its own repository; U-Boot is built outside the image. For Armbian and the BeagleBoard builder he says the kernel is built separately from the image (wording garbled, UNCERTAIN). [18:12] Support: as heard, Yocto releases yearly, only releases on a four-year boundary are long-term ones, and the others get about six months (garbled, UNCERTAIN; these are his figures).
- [18:50] Customers: TI has shipped Yocto-based kits for about a decade. Large automotive and industrial customers cope. Small teams and hobbyists struggle and fill TI's support forum. So TI has shipped Debian-based kits for about a year, built with ti-bdebstrap, with scripts to rebuild TI's own packages. [21:35] Supporting everyone with a custom tool is hard, so TI plans to move to community projects such as Armbian or Isar (a tool that builds Debian-based images using Yocto's build machinery).
- [22:16] When to pick which. Debian: prototyping, community boards, small products, updates through apt, long support. He spent about a month getting Qt 6 working on Yocto; on Debian it was one install command. Yocto: tight size or performance limits, custom hardware, several image variants (for example a real-time kernel and a vendor kernel), large teams, and [24:54] tighter control over updates, since a customer running an apt upgrade can break your application.
- [25:24] The licence problem. Before release TI needs a "software manifest": every installed package with its licence, so customers can drop, say, GPLv3 parts or hold back proprietary ones. Debian's DEP-5 (the machine-readable format for a package's copyright file) helps, but not all packages use it, and some list a licence as unknown. Then someone must read the source. He wants all packages to comply, floats sending a notice to maintainers of non-compliant packages (unsure it is feasible), and personally plans to try writing a manifest generator.
- [28:58] Questions. Yocto can output .deb files but that path is little used and poorly supported. [30:47] TI's Debian work covers only its 64-bit ARM (K3) platforms. [31:42] TI contributes heavily to Yocto, but its Debian team is small and still evaluating. [33:31] Adding a package to a Yocto system means writing a recipe and building it; installing the resulting IPK by hand does not fetch its dependencies, so you must copy and install each one yourself. [36:37] TI offers no over-the-air update support in Yocto; it ships a new kit every quarter.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep building images from a package list with an mmdebstrap-style tool; do not move to Yocto | Take (we already do this) | Image build | The talk's numbers (half an hour against four to ten hours) and the small-team argument match our situation exactly. |
| Never build a release image by hand-editing a downloaded root filesystem | Take (we already do this) | Image build, release | Hand-cleaned images leak keys and settings. Our scripted, pinned build avoids this by design. |
| Test our licence tracking against packages with a non-DEP-5 copyright file or an "unknown" licence, and make the report list them instead of passing silently | Adapt | SBOM, licence tracking, release gate | This is the talk's one real warning. A licence list made only from machine-readable files has holes. (our note: tools such as licensecheck and scancode-toolkit can fill gaps from source; verify what Debian 13 ships.) |
| Keep our rule that customers never run a free apt upgrade on the box; updates come only as whole tested images through RAUC | Take (we already do this) | Updates | The speaker names uncontrolled apt upgrades as a way products break. A/B images remove that risk. (our note) |
| Package vendor kernels and board firmware as our own .deb files served from our own repository, as TI does | Adapt | arm64 boards (Raspberry Pi 5, Jetson), real-time kernel variant | TI carries its board-specific kernel this way for Debian. (our note: this could also give us image variants from one package list, but the talk itself says several variants are easier in Yocto, so prove it on one board first.) |
| Look at Armbian's board support when we add more arm64 boards | Watch | arm64 hardware support | The talk says it supports many community boards. (our note: check licences and how it sources kernels before copying any pattern.) |
| Isar (Debian images built with Yocto tooling) | Not for us | Image build | The talk only names it as an option TI is exploring. (our note: it adds the Yocto learning curve we are avoiding; our builder already does the job.) |
| TI's ti-bdebstrap and its package repository | Not for us | Hardware | We do not ship on TI boards. Revisit only if a TI-based board enters our hardware list. |

## Debian packages, tools and commands named

- debootstrap — builds a base Debian system into a folder — named as a standard Debian tool.
- mmdebstrap — a faster, more flexible base-system builder — named as a standard tool; no version given.
- bdebstrap — a wrapper that drives mmdebstrap from a configuration file — named as an open-source tool; the talk does not say whether it is in Debian.
- ti-bdebstrap — TI's framework on top of bdebstrap for its boards — TI's own project, not in Debian.
- apt — Debian's package installer and updater — part of Debian.
- dpkg — the low-level Debian package tool — part of Debian.
- DEP-5 — the machine-readable copyright file format — a Debian standard, not followed by all packages according to the talk.
- Armbian — a Debian-based system and image builder for community boards — a separate project.
- BeagleBoard image builder — image builder for BeagleBoard boards — a separate project.
- Isar — builds Debian-based images with Yocto's build tool — a separate project.
- Yocto Project, BitBake, OpenEmbedded-Core, meta-openembedded — the source-based build system and its parts — not Debian.
- meta-ti, meta-arago, meta-browser, meta-qt5, meta-clang — Yocto layers named as examples — not Debian.
- opkg and IPK — Yocto's usual package manager and package format — not Debian's format.
- Buildroot, OpenWrt — other embedded build systems, mentioned and set aside.
- U-Boot — the bootloader common on ARM boards — built outside the Debian image in TI's flow.
- Mesa, Qt 6 — graphics library and app toolkit used as examples — Qt 6 described as installable from Debian with apt.
- chroot — running commands inside another system's folder — standard tool.

## Open questions and things to verify

- The speaker's name is garbled in three different ways in the transcript. UNCERTAIN; check the DebConf24 schedule before citing him.
- "Ambien" is clearly Armbian, "BDepstrap" is bdebstrap, "Depth 5" is DEP-5, "wiki image" is most likely Yocto's wic image format. The last one is UNCERTAIN.
- The package count (63,000), the build times and the Yocto support periods are the speaker's own figures, not checked here.
- He says Debian's long-term support is five years. (our note: that total includes the separate LTS effort after normal security support ends; confirm what period we can promise for Debian 13.)
- How many packages in our own image lack a DEP-5 copyright file or carry an unknown licence? The talk gives no number. We should measure it on our package list.
- The promised manifest generator was only a personal plan in the talk. Unknown whether it exists now.
- TI's planned move to Armbian or Isar was undecided at the time. Unknown what was chosen.
- The talk says nothing about Secure Boot, disk encryption, signed updates or reproducible builds. It gives no guidance for those parts of our OS.
- The claim that Debian needs no update system beyond apt does not fit a read-only A/B design like ours. (our note)

## One line from the talk

"Debian builds usually take less than half an hour for us."
