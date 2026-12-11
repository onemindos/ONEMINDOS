<!-- SPDX-License-Identifier: Apache-2.0 -->
# Ideas to Move Debian Installer Forward

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=66cJZpP4tUc |
| Event and speaker | DebConf24 (from the archive link). Speaker introduced as Alper, a Debian maintainer from Turkey on the installer team who works on Chromebook support; surname unclear in the captions. |
| Length | 45 min |
| Area | inst |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — confirms we were right not to build on debian-installer; its "headless install" ideas match our box setup |

## The answer first
The speaker explains why debian-installer (d-i) is hard to change: it is a whole separate mini operating system with its own package type, package tool and rules.
He proposes making it a normal application on an ordinary Debian system, split into an install "server" and a user-facing "client".
For OneMind this mainly confirms our path: we ship a ready disk image and do first-boot setup, rather than customising d-i, which he says is very hard for derivatives.
The single most useful thing: his headless-install ideas (Wi-Fi hotspot plus web page, mDNS announcement, QR code on screen, good automatic defaults) are a good checklist for our box setup on boards with no keyboard.

## What the talk says
- [00:18] The speaker works on d-i support for Chromebooks and helped enable the graphical installer on arm64. He calls himself a perfectionist and says this talk is about architecture, not a list of missing features.
- [02:44] d-i is over 20 years old and was designed for limits that no longer apply, like fitting on a floppy.
- [03:12] Main blocker: d-i is its own operating system. It uses udebs (stripped-down "micro" .deb packages), anna (a tiny apt clone), udpkg (a tiny dpkg), cdebconf (a C version of debconf, Debian's question-asking system) and BusyBox instead of coreutils. Every library and even the kernel needs a udeb version.
- [05:52] main-menu acts like a display manager that runs installer steps one by one. Each step is a package; its post-install script does the work and asks questions through debconf templates. Steps can install other udebs, which he calls a "recursive descent".
- [10:08] Plan part 1: take the "magic" out of udebs so they become plain containers of files. Move step scripts into drop-in folders that main-menu runs on purpose; express ordering and dependencies with numbered files and links instead of package fields.
- [13:45] Avoid file clashes between udebs and normal packages by putting udeb files in their own folder, with file lists used to assemble the installer's root file system.
- [15:44] Plan part 2: change the build system to extract and copy files instead of installing udebs, then upload udeb contents as normal .debs side by side, and finally replace anna with apt and udpkg with dpkg.
- [20:33] Server/client idea: split d-i into a server that installs and a client that shows the UI, talking the debconf protocol over a simple text channel, which can be tunnelled anywhere. Later this could be wrapped in something like JSON and slowly move off debconf.
- [23:54] With this, d-i could run from a live image (squashfs) using Debian's live tooling, or as a desktop app like Calamares, letting users browse a guide while it installs.
- [25:25] partman (the partitioner) is very hard to extend: a few lines of logic become many files. He suggests merging it, moving it off debconf, or basing it on sfdisk.
- [28:01] UI problems: the GTK installer looks wide and plain; tables are hand-aligned text; tasksel choices behave oddly. The KDE debconf front end looks better.
- [31:09] Use better defaults and hide questions that have them: generate a host name, auto-detect proxies, auto-pick a mirror. This matches a usability study shown in the session before.
- [32:42] For single-board computers: the server/client split allows images that start a Wi-Fi hotspot and serve a web page, SSH over Ethernet, mDNS/Avahi announcement, a QR code on screen to connect, or install over serial.
- [33:57] Derivatives and blends need branding, custom kernels, package sources, extra steps and defaults. Today that means wrapping udebs inside udebs; preseed cannot add questions and late_command runs too late.
- [38:08] Build system wishes: reproducibility first (so refactors are safe), build flavours in parallel, and real cross-building instead of slow QEMU chroots, maybe copying the Linux kernel package's approach.
- [41:04] He asks whether to do this, adopt another distro's installer, or start over. An audience member says comparing Calamares and d-i really means comparing "app on a running system" with "separate OS", and encourages him.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep shipping a ready, signed disk image plus first-boot setup instead of customising d-i | Take (we already do this) | Installer image, first boot | The talk says d-i is very hard to customise for derivatives (udebs inside udebs, preseed cannot add steps). |
| Headless setup for boards: hotspot or Ethernet plus web page, mDNS announcement, QR code on screen | Adapt | First boot, phone app pairing, recovery web | Exactly the flow he proposes; (our note) we already ship an Avahi service file and a recovery web service; check the QR/box-code path. |
| Fewer setup questions: auto host name, auto mirror/proxy, hide questions with good defaults | Take | Setup wizard, phone app | Usability evidence cited in the talk; matters for a non-technical owner. |
| Use sfdisk or systemd-repart for disk layout, not partman-style logic | Take | Installer / data partition setup | (our note) our image already uses repart-style tools; the talk shows why partman is a dead end. |
| Make our installer image reproducible and build flavours (x86, arm64) in parallel | Take | Image build, CI | Same priorities he gives for the d-i build: reproducibility first, parallel flavours, avoid slow emulated builds. |
| Watch d-i's move to normal .debs and a server/client protocol | Watch | Installer roadmap | If it lands, a stock d-i could install a OneMind box remotely; not ready in 2024. |

## Debian packages, tools and commands named
- debian-installer (d-i) — Debian's installer — in Debian.
- udeb — stripped-down package format used only by d-i.
- anna — d-i's small package installer (apt replacement inside d-i).
- udpkg — d-i's small dpkg.
- cdebconf / cdebconf-gtk — C implementation of debconf and its GTK front end used in d-i.
- debconf — Debian's configuration question system; a KDE front end is mentioned.
- main-menu — d-i's step runner.
- rootskel / rootskel-gtk — skeleton root file system for d-i (heard as "root scale").
- busybox — small all-in-one utilities used in d-i.
- partman — d-i partitioner; uses a parted server.
- sfdisk — named as a simpler base for partitioning.
- tasksel — task selection screen.
- preseed and late_command — d-i automation features, called limited.
- Calamares — installer app running on a live system (used elsewhere).
- Avahi / mDNS — named for announcing an installer on the network.
- squashfs and Debian live tooling — named for a live d-i flavour.
- debootstrap — UNCERTAIN: the transcript only says people create images "with the bootstrap or something" for odd devices.
- grow-lite — a past partitioner proposal for d-i, name UNCERTAIN.

## Open questions and things to verify
- These were proposals in 2024, not decisions. Check whether any landed for trixie (for example the KDE front end or drop-in steps).
- The speaker's surname is unclear in the captions; not needed here.
- "GrowLite" as the earlier replacement partitioner is UNCERTAIN.
- He was unsure whether the live-image idea is sound; the audience did not discuss it.
- (our note) For OneMind: confirm our first-boot flow works fully headless on Pi 5 and Jetson, and whether the setup code is shown on a screen or by QR.

## One line from the talk
"The Debian installer is an operating system."
