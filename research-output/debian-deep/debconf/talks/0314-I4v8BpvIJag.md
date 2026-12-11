<!-- SPDX-License-Identifier: Apache-2.0 -->
# A Guided Tour to Debian Installer Development

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=I4v8BpvIJag |
| Event and speaker | DebConf23 (from the talk's archive link). Speaker: Alper, introduced by the session host; he works on Debian for Chromebooks, enabled the graphical installer on arm64, and is a Debian Maintainer. |
| Length | 47 minutes |
| Area | inst |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a clear map of how Debian's own installer is built; we ship our own image-writing installer, so this is background, plus a few ideas (debconf questions, CI-built test ISOs) |

## The answer first

The talk is a walk through the source code of debian-installer ("d-i"): how to fetch it, build a small test ISO, boot it in QEMU, and how the installer is really a tiny separate Linux system made of special small packages called udebs.

For OneMind, which writes a ready-made image instead of installing package by package, d-i itself is not what we ship. The useful lesson is the method: build a small test installer image on every change in CI and boot it in a virtual machine, and use debconf (Debian's standard question-and-answer system) for any questions our own packages must ask, so answers can be given in advance with no person at the keyboard.

## What the talk says

- [00:21] Alper introduces himself: Debian on Chromebooks, the graphical installer on arm64, and replacing UEFI firmware on ARM Chromebooks.
- [01:28] "Debian installer" here means the current official installer, with a graphical front end and a text one (newt). The text one cannot show some languages because it lacks the fonts. The project dates to around 2000, with a first beta around 2003.
- [02:43] The other way people install Debian is from live images with Calamares (a graphical installer that copies the live system to disk). It looks nicer, but he doubts it covers everything d-i does; nobody has compared them thoroughly.
- [04:13] d-i features shown: high-contrast mode, a plain "question and number" text mode (useful for speech or Braille), expert install, rescue mode (open a shell in a broken installed system, reinstall the boot loader), and automated install.
- [06:09] The network-console component starts an SSH server so the whole install can be driven from another computer. With preseeding (a file with answers given ahead of time) he thinks an install can run with no one at the screen.
- [07:16] A low-memory mode exists, a sign of early-2000s limits. He says the installer needs more people because changes are getting slow and lost.
- [08:28] Getting the code: the Debian wiki page leads to a "meta" repository, which uses the mr tool (myrepos, by Joey Hess, for managing many Git repositories at once) to check out more than 100 installer repositories. Translations are gathered in one place for all of them.
- [11:29] The main installer repository is itself a Debian source package; building it produces mostly documentation plus a tarball of installer images.
- [12:34] Build steps: install build dependencies (dpkg-checkbuilddeps lists them; apt build-dep did not work at the time because of a kernel version pin), run make in the build folder to list targets, then build e.g. the graphical netboot target, giving a "mini ISO". Daily builds are also published on the d-i website.
- [14:51] Testing: boot the mini ISO in QEMU with a 20 GB qcow2 disk, optionally with UEFI firmware files; he prefers virt-manager (a graphical VM manager).
- [16:30] Inside the mini ISO: a hybrid CD/disk image with a 90 MB main partition, a small EFI partition and an empty "firmware" partition. Most of it is initrd.gz (a compressed starter file system loaded into RAM), and that alone is the whole installer.
- [19:09] The netinst ISO on the Debian website is not made by this build. It is made by debian-cd (run by the images team) and also carries the packages the installer copies to the disk.
- [20:32] The build system picks a configuration by architecture, subarchitecture, boot medium and flavour, with leftover references to floppy disks. He thinks this make design blocks running builds in parallel.
- [26:05] Package lists say which udebs (the installer's own package format) go on each image. Later, around [42:19], he explains udebs are stripped-down packages for the installer only: no changelog, manual pages, licence files or checksums, never upgraded or removed, kept small because they had to fit in RAM in the 2000s.
- [28:10] Example: the net-retriever source package. Its control file marks binaries as udebs and has an installer-menu-item field (heard as "XP installer menu item", UNCERTAIN) that sets the step's place in the installer's step list. Its install script runs anna ("anna's not nearly apt"), the installer's own package manager, which downloads more installer parts. Steps depend on virtual names such as "configured-network" so they only run in the right order.
- [32:22] His view: the installer team maintains a second operating system inside Debian, running fully from RAM, with its own package manager and bootstrapping.
- [35:14] Installer screens are debconf templates. He walks through the types: select, string, password, boolean, multiselect, note, error, text, and progress bars. debconf is used by all of Debian, for example when dpkg-reconfigure locales asks a question, and d-i pre-answers package questions.
- [40:59] By his rough search, around 200 normal packages also build udebs; most installer packages are kernel module udebs, about 50 per architecture per kernel, about a thousand in total.
- [43:25] Testing your own udeb: build with dpkg-buildpackage, sbuild or debuild, drop it into the local udebs folder and list it in the local package list; the build warns this is not for official use.
- [45:16] Shortcut: Salsa CI (Debian's GitLab CI) has a pipeline that builds a mini ISO for each merge request, so you can download it and boot it in a VM. He credits this to Philip Hands (heard as "Philipp Hans", UNCERTAIN).

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep our own image-writing USB installer rather than debian-installer | Take (we already do this) | Installer image | We write a finished, signed A/B image; d-i installs package by package, which does not fit a read-only RAUC system. (our note) |
| Build an installer test image on every change and boot it in QEMU in CI | Adapt | Testing (QEMU T1-T5), CI | Same idea as the Salsa CI mini-ISO pipeline; check our battery covers the installer board, not only the box image. (our note) |
| Use debconf templates for any question our own .deb packages must ask, and preseed answers in the image build | Take | Our own .deb packages, image build | Debian native first: debconf lets the image build answer every question so nothing prompts on a headless box (our note for the image-build part; the talk shows debconf is used all over Debian and d-i pre-answers package questions). |
| Offer a rescue path like d-i's rescue mode (shell into the installed system, reinstall boot loader) | Adapt | Recovery kit | d-i rescue mode is a proven model; our recovery kit should cover the same jobs, adapted for LUKS2 and A/B slots. (our note) |
| Use network-console-style SSH access during install for headless boxes | Watch | Installer image | Handy for boxes with no screen, but it opens a remote door during install; only with strong keys. (our note) |
| Use Calamares or contribute udebs | Not for us | — | No need for a live-desktop installer or installer components. |

## Debian packages, tools and commands named

- debian-installer (d-i) — Debian's official installer; in Debian.
- Calamares — graphical installer on Debian live images; in Debian.
- newt — text front end library for the installer.
- network-console — installer component that starts an SSH server.
- preseeding — answers file for automatic installs.
- mr (myrepos) — manage many Git repositories at once; by Joey Hess.
- build-essential, dpkg-checkbuilddeps, apt build-dep — build dependency tools.
- QEMU, qcow2, virt-manager — virtual machines and disk images for testing (virt-manager heard as "Word Manager", UNCERTAIN).
- GRUB, syslinux/isolinux, U-Boot (extlinux files) — boot loaders used by installer images.
- initrd.gz (cpio + gzip) — the RAM file system that is the installer.
- debian-cd — builds the official netinst ISO; images team.
- udeb — small installer-only package format.
- net-retriever, download-installer, choose-mirror — installer udebs.
- anna — the installer's package manager.
- debconf (db_input, db_go, db_get, db_progress), dpkg-reconfigure — Debian's question system.
- dpkg-buildpackage, sbuild, debuild — package build tools.
- Salsa CI — Debian GitLab CI; builds mini ISOs per merge request.

## Open questions and things to verify

- The talk is from 2023; the apt build-dep breakage he mentions may be fixed now. (our note)
- The "firmware" partition on the mini ISO "might not be able to load firmware", he says; whether that changed for trixie's non-free-firmware handling is not covered.
- The Salsa CI pipeline credit is heard as "Philipp Hans" and the repo as "branched repo"; likely Philip Hands and his d-i branch CI work (UNCERTAIN).
- Whether our QEMU battery already boots the installer board end to end should be checked in the repo. (our note)

## One line from the talk

"The installer team is basically maintaining a second operating system inside the Debian project."
