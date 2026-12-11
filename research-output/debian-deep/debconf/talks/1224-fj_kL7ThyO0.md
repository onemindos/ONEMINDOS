<!-- SPDX-License-Identifier: Apache-2.0 -->
# Lernstick - A Debian derivative for Schools in Switzerland

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=fj_kL7ThyO0 |
| Event and speaker | Gaudenz Steinlin (introduced by the session chair; heard as "Gaudens Steinlin"), a Debian Developer working part-time on Lernstick. The archive link in the transcript header points to DebConf15 (2015). |
| Length | 25 minutes |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible; "LearnStick" in the captions is Lernstick) |
| Worth for OneMind | 3 — a small team running a real Debian derivative for non-technical users; several lessons map straight onto us (firmware, Secure Boot, small delta, live-system pain) |

## The answer first

Lernstick is a Debian-based USB-stick system for Swiss schools, built by two part-time people for users who cannot change a BIOS setting. It shows what a tiny team must do to ship a Debian derivative: stay close to Debian stable, add only what you must, preinstall firmware and drivers so it just boots, and get Secure Boot working because users will not turn it off.

The single most useful thing for OneMind: copy their rule of "keep the delta to Debian as small as possible", and their trick of changing small files with dpkg-divert in our own package instead of rebuilding big Debian packages.

## What the talk says

- [00:39] Two parts: what Lernstick is, and how it could be a better citizen in the Debian community.
- [01:12] Goals: a mobile, secure learning system that runs on very old donated computers (ten years or older), needs no servers, no user management and almost no admin skill, comes with all software already installed, and can go home with the student.
- [03:23] The focus is non-technical users: young students and teachers who are mostly not technical. They want a stable base plus fairly recent applications.
- [04:06] Funding and team: paid by a Swiss university of applied sciences, free support for schools in the cantons that fund it, others buy per-student yearly support. Two part-time people: founder Ronny Standtke (heard as "Ronny Stranke", UNCERTAIN) and the speaker, about one day a week. Infrastructure is just a package repository, an ISO download site and GitHub.
- [06:00] Two variants. The standard one (about 4.3 GB, fits a DVD) offers GNOME, KDE, Xfce and lighter desktops, is open to tinkering, has passwordless root, but runs no network services. The exam variant (about 2 GB) blocks internal drives and other devices and firewalls the network, so students can use their own laptops in exams.
- [07:38] Custom builds for paying customers include proprietary learning software. Their stance on non-free software is a compromise to get people onto a free system at all.
- [08:38] Technically: Debian stable plus Debian backports, their own backports, some third-party packages, and Lernstick-only packages. Built on Debian Live (a system that boots and runs from removable media). The newest version is based on jessie (heard as "Chessy", UNCERTAIN; "Debian 8" is our note), GNOME by default. With little time, they reuse existing packages rather than repackage.
- [09:59] Shipped as an ISO with a highly compressed SquashFS (a read-only compressed file system image). Many users still burn a DVD, then make USB sticks from it. Architecture is i386 so it runs on very old PCs; amd64 will follow when the last old machines go. They try to keep the delta to Debian small.
- [11:24] Own tools: dlcopy (Debian Live copy) installs the system to sticks, repairs or upgrades them, and can turn a stick back into an ISO. A stick has the fixed system partition, a "data" partition for changes, and an optional Windows-readable exchange partition.
- [12:46] Lernstick Welcome is a first-boot wizard: download non-free extras (Google Earth is the example), set up the classroom screen-sharing system, and other settings.
- [13:16] xmlboot is a graphical boot menu written for gfxboot (a graphics boot screen system for syslinux). It picks language, desktop, and whether the data partition is used, ignored or read-only. Keyboard only, which confuses users who reach for the mouse.
- [14:28] Lernstick Guest: on a PC with Lernstick installed, a student plugs in their stick and their home folder from the stick is mounted and logged in, no reboot. The exam firewall is iptables plus tinyproxy, deny by default with an allow list. jbackpack is a simple backup GUI (for rdiff-backup, our reading of a misheard word, UNCERTAIN).
- [15:41] Why a derivative, not a Debian blend: non-free graphics drivers and firmware preinstalled (better 3D, and some hardware does not work otherwise); small tweaks for non-technical users that are too specific for Debian (such as showing only KDE apps in KDE and GNOME apps in GNOME); and live-system fixes, some upstreamed to Debian Live.
- [17:59] Secure Boot: they had their shim (the small first-stage loader Microsoft signs) signed by Microsoft. Not because it adds security as they use it, but because users cannot change firmware settings on Windows 8 era PCs. He offers his experience to Debian but is wary of the politics.
- [19:08] Improvements: talk to Debian Edu (no contact yet), upload more of their packages to Debian (some Java ones need cleanup first). Some packages, like their extra live-config scripts (live-config is the last part of Debian Live to run, after init has started, and does the live-system customisation), may be too Lernstick-specific.
- [21:13] Some packages are hacks: they use file diversions (dpkg-divert, which lets one package replace another package's file) to change small files like LibreOffice's desktop entry. No rebuild of LibreOffice, and the change survives LibreOffice updates. Not something for Debian itself.
- [21:59] They consider uploading their backports to the official backports archive, but he is the only Debian Developer on the team, backports are expected to be maintained for the whole stable lifetime, and maintainers should be contacted first.
- [23:31] How Debian can help: more desktop backports. Ideas: replace xmlboot with a mouse-capable program in the initrd; port live-boot from polling loops to dracut or another event-driven model; replace SquashFS plus overlay with something snapshot-based, though nothing he knows compresses as well as SquashFS.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Write down and enforce "keep the delta to Debian small" as a measured rule (list every package we add or patch) | Take | Image build, SBOM | Two part-timers could only survive by staying close to Debian; same for us. Our "Debian native first" rule already says this; make the delta list part of each image's SBOM (our note) |
| Use dpkg-divert in our own config .deb to change single Debian files (desktop entries, default configs) instead of rebuilding packages | Take | Own .deb packages, desktop | Change survives Debian updates and avoids long rebuilds (our note: check we do not already patch files in the image build by hand) |
| Preinstall the non-free firmware old and odd PCs need, so the box just boots | Take | Hardware support | Matches their lesson for old donated hardware; Debian 13 has a non-free-firmware section (our note). We already plan non-free firmware where needed. |
| Make Secure Boot "just work" without asking users to touch firmware settings | Adapt | Boot and trust | Their reason was user skill, same as our users. We use owner keys via a YubiKey ceremony; a Microsoft-signed shim path for first boot may still be needed on PCs that refuse custom keys (our note) |
| Treat SquashFS plus overlay "live" designs as a known pain point | Not for us | Image, read-only root | Their wish list asks for something snapshot-based; our read-only root plus RAUC A/B already gives snapshot-like safety (our note) |
| A first-boot wizard that pulls optional non-free extras on request | Adapt | Setup, Market | Keeps the base image free (DFSG) while letting owners add what they need; fits our kits idea (our note) |
| An exam-style locked mode with deny-by-default network rules | Watch | Kiosk mode | Similar to our kiosk; nftables is the modern Debian choice over iptables (our note) |

## Debian packages, tools and commands named

- Debian Live (live-build, live-boot, live-config) — tools to build and boot a system from removable media — Debian.
- SquashFS — compressed read-only file system — in Debian (talk implies).
- Debian backports (backports.debian.org) — newer packages rebuilt for stable — Debian.
- dpkg-divert (file diversions) — lets a package take over another package's file — Debian (talk describes the feature).
- shim — Microsoft-signed first-stage boot loader for Secure Boot — talk does not say whether in Debian.
- gfxboot and syslinux — graphical boot menu and boot loader — not stated.
- dracut — event-driven early boot builder — not stated.
- iptables and tinyproxy — firewall and small web proxy — not stated.
- jbackpack and rdiff-backup (UNCERTAIN) — backup GUI and backup tool — not stated.
- Debian Edu — Debian's school blend — Debian.
- dlcopy, Lernstick Welcome, xmlboot, Lernstick Guest, lernstick-config — Lernstick's own tools — not in Debian at the time.

## Open questions and things to verify

- Talk is from 2015 (jessie era). Lernstick has since moved on (our note: later versions are amd64 and newer Debian releases); check the current project before borrowing anything concrete.
- Whether any Lernstick tools were later uploaded to Debian is not said.
- Founder name and the backup tool name are reconstructed from the captions (UNCERTAIN).
- For OneMind: will our owner-key Secure Boot need a fallback for PCs whose firmware will not accept custom keys? The talk only covers the Microsoft-signed path (our note).
- Does our image build currently edit Debian files in place rather than via diversions? Not checked here.

## One line from the talk

"We're trying to keep the delta to Debian as small as possible."
