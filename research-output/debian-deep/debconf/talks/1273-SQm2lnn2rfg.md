<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian Installer: Jessie & Stretch

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=SQm2lnn2rfg |
| Event and speaker | DebConf15 (from the video archive link); the speaker does not give a name (they act as the installer release manager) |
| Length | 42 min |
| Area | inst |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a 2015 status report on debian-installer; we flash images instead, but a few failure stories map onto our installer stick |

## The answer first
This is a look back at the Debian 8 "jessie" installer and plans for Debian 9 "stretch". We do not use debian-installer, so most of it is history.
The useful part is the list of things that broke: the network card got one name in the installer and another after reboot, missing firmware was hard to spot, the boot loader went onto the USB stick, and a package changed under the release.
The single most useful thing: our installer stick and first boot must give the network card the same name, and our test battery should check that.

## What the talk says
- [00:23] The installer (debian-installer, "d-i": the program that puts Debian on a disk) had its first release candidate for wheezy only about a month before the full freeze. For jessie the installer was released in March against a November freeze, a big step ahead. Jessie had fewer beta builds than wheezy (two against four), so the pace was not kept.
- [01:36] Architecture changes: new ARM support and 64-bit PowerPC were added. s390 (replaced by s390x), sparc, one more port heard as "Italian" (UNCERTAIN, probably ia64) and the kFreeBSD ports were dropped. One person alone could not keep kFreeBSD going.
- [02:44] The default desktop briefly moved to Xfce. That exposed bugs and accessibility regressions, so blind users could not install as easily. Desktop choice moved from the first boot menu into the normal "tasks" step. GNOME came back as the default on 64-bit and 32-bit PC.
- [05:35] grub-installer used to pick the USB stick as the target disk when you booted from USB. Now it always asks which disk gets the boot loader, even on a one-disk machine, so that bug cannot return.
- [07:11] udev (the device manager) stopped reporting missing firmware. The hardware detection step now reads structured kernel log lines instead. That shows which firmware file (for example for a wireless card) you need to add.
- [08:30] Two upstream changes broke the installer without warning: apt-cdrom used in a non-interactive way, and a new parted (the partitioning tool) entering testing in the middle of a release. Fixes were quick. As a side effect the archive team opened "incoming" to the public.
- [11:00] A 30-second hang after reboot vanished when systemd became the default init. The speaker asked the archive team to warn the installer team before changes like that.
- [12:13] Wireless: extra debug output in the WPA supplicant installer package showed that crypto modules were missing from the kernel installer packages. A udeb is a stripped-down .deb made only for the installer, and files often go missing from them. Missing fontconfig files and a Punjabi font hit the same problem.
- [14:33] The Linux kernel changed what a double dash means on the boot command line. The installer switched to a triple dash, which meant patching several packages and the manual.
- [15:47] Requirements for 32-bit PCs went up. Support for very old CPUs was already broken without anyone reporting it, so the project now states openly what it supports.
- [16:43] Adding 32-bit EFI support was breaking Macintosh computers (their firmware cannot pick between BIOS and EFI), so 32-bit EFI was enabled anyway and a separate Mac flavor was added.
- [17:35] Stretch: two installer alphas came out in the first four months. The installer has to wait for the new kernel to reach testing, because its configuration moves forward with the kernel.
- [19:54] A close call: predictable network interface names (systemd naming like "enp3s0" instead of "eth0") gave the installer eth0 but the installed system another name, so networking broke after reboot. systemd maintainers sent patches just before alpha 1.
- [21:22] Fonts moved from ttf-* to fonts-* names, and some installer font packages lag one or two years behind. Chinese, Japanese and Korean now use one full font instead of a font trimmed by scanning installer questions, which silently lost glyphs.
- [23:29] The graphical installer and the 64-bit choice are now the defaults on the multi-arch PC image.
- [24:50] cdebconf (the installer's question engine) still uses GTK 2. A GTK 3 port exists, but its udeb dependencies keep breaking. Xorg stays on evdev input for now, not libinput.
- [29:03] The biggest gap is Secure Boot. The plan: get Debian signing keys, package shim (a small loader that sits between UEFI and GRUB, chain-loading it), merge support into d-i, then test and fix what breaks.
- [30:31] The GCC 5 transition broke one syslinux image (it was built from unstable and no longer boots); d-i itself uses no C++.
- [31:22] A plan to trim the default package set; care is needed because the init system came in through package priority. ISO loopback booting and multipath fixes have volunteers.
- [33:55] DNSSEC in the installer was held back: easy to build, hard to decide, since it could break many setups. HTTPS support exists in Ubuntu patches but Debian had not merged it and was still weighing the gain.
- [36:40] Process asks: packages that build udebs are blocked from testing near installer releases ("block-udeb"). Tell the debian-boot list before changes that touch the installer, and copy it on related bugs.
- [38:27] Questions: VLAN support is still not merged. A systemd maintainer offers to add a preseed option (a pre-written answer to an installer question) to turn off the new naming, so both systems agree.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Add a QEMU test: the network interface name in the installer/recovery image must match the name after first boot (or match by MAC with systemd .link/.network files) | Adapt | Installer stick, first boot, T-battery tests | Exactly the bug the talk nearly shipped (our note) |
| Always ask (or show clearly) which disk the installer will write to; never assume the first disk | Take | Installer stick | USB stick was picked as the target in d-i (our note) |
| Report missing firmware from kernel log lines (the "firmware: failed to load" messages) on the box screen and in the recovery kit | Adapt | First boot, recovery, firmware packs | Same method d-i adopted (our note: whether we already track a firmware licence list is unchecked) |
| Pin every package by snapshot date so nothing changes under a release | Take — we already do this | Image build (snapshot.debian.org pins) | The parted-in-testing surprise cannot happen with pinned snapshots (our note) |
| Secure Boot via Debian's signed shim + GRUB, with owner keys | Take (our note: we have an os/secureboot folder; check it covers shim) | Boot and trust | The talk shows it was the top missing item in 2015; now standard in Debian (our note) |
| Use debian-installer itself | Not for us | Install | We flash a full read-only A/B image; d-i builds systems package by package |

## Debian packages, tools and commands named
- debian-installer (d-i) — the Debian installer — in Debian.
- udeb — trimmed package format for the installer — Debian concept.
- grub-installer — d-i step that installs GRUB — in Debian.
- hw-detect (spoken "hardware detect") — d-i hardware and firmware detection step — in Debian.
- udev — device manager — in Debian.
- apt-cdrom — apt tool to register CD/DVD media — in Debian.
- parted, partman-* — partitioning tool and the d-i partitioning parts — in Debian.
- systemd, sysvinit — init systems — in Debian.
- wpasupplicant (spoken "WPA package") — Wi-Fi authentication — in Debian.
- fonts-lohit-guru (spoken "font-loyte-guru", UNCERTAIN) — Punjabi font — in Debian.
- fontconfig — font configuration — in Debian.
- debian-cd — builds the install images — in Debian.
- syslinux / isolinux — BIOS boot loader for images — in Debian.
- cdebconf, cdebconf-gtk — installer question frontend — in Debian.
- GTK 2 / GTK 3, libepoxy, cairo (spoken "Kero object", UNCERTAIN), at-spi — graphics libraries — in Debian.
- xserver-xorg-input-evdev, xserver-xorg-input-libinput — X input drivers — in Debian.
- shim — signed first-stage UEFI loader — the plan was to package it.
- gcc-5 — compiler transition of the time — in Debian.
- multipath-tools — multipath disks — in Debian.
- di-netboot-assistant — sets up PXE network boot of d-i — in Debian, new maintainer.
- gpgv udeb, GnuPG 1 and 2 — signature checking in d-i — in Debian.
- britney (spoken "Brittany") — testing migration tool — Debian release tool.
- reportbug X-Debbugs-Cc (spoken "xdebugcc") — copy a list on a bug — Debian practice.
- biosdevname, systemd-networkd — interface naming tool and network daemon — mentioned in Q&A.

## Open questions and things to verify
- Speaker name is not said in the talk. It sounds like the d-i release manager of that time; not confirmed here.
- Everything is from 2015. Secure Boot, the GTK 3 port and libinput have all moved on since; check current d-i in trixie before relying on any of it (our note).
- Does our installer stick (planned x86_64 board) use predictable names or MAC-matched .link files? Verify when it is built.
- "Lines theme by Juliet" is the stretch artwork; the name "Lines" is likely right, the artist name is UNCERTAIN.
- "Matthew who works on Ubuntu" for multipath and "Matthew, the shim author" are as heard; UNCERTAIN.

## One line from the talk
"Implementation is easy, but the decision is not."
