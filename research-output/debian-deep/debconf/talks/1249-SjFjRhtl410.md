<!-- SPDX-License-Identifier: Apache-2.0 -->
# systemd: How we survived jessie and how we will break stretch

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=SjFjRhtl410 |
| Event and speaker | DebConf15 (2015, per the archive link); Michael Biebl and Martin Pitt, the Debian systemd maintainers at the time (Martin also maintained it in Ubuntu) |
| Length | 24 |
| Area | sys |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — good history of why Debian boots the way it does; the forward-looking parts are now normal Debian |

## The answer first
This 2015 talk explains how Debian switched its default "init" (the first program that starts and runs everything else) to systemd, and what the maintainers planned next.
Most of those plans are now just how Debian 13 works: predictable network names, systemd-networkd, native unit files.
For OneMind the lasting lesson is the last one: systemd has strong built-in sandboxing for services, and packages rarely use it.
The single most useful thing to do: add systemd hardening settings to every OneMind service unit and check them with `systemd-analyze security`.

## What the talk says
- [00:22] The two speakers introduce themselves as the current Debian systemd maintainers. They thank earlier maintainers and contributors and say they need more help.
- [01:17] History: the push for a modern init began around 2007 (with upstart). By late 2013 pressure from upstream projects (for logind, the login manager, and the journal, systemd's log store) led to a formal proposal. The technical committee decided after months of heated debate.
- [03:32] The switch itself: sysvinit was an "essential" package (one apt will not remove casually). They split it into sysvinit-core plus a transitional sysvinit package, and added a new essential meta-package called init that pulls in an init system.
- [04:54] Users could now switch between init systems. To keep a service's on/off state in sync across them, they reimplemented parts of systemd's tools in init-system-helpers and created dh-systemd, so packages enable services correctly under either init.
- [06:11] GNOME and others moved to logind after ConsoleKit (the old session tracker) was abandoned. systemd-shim (first from Ubuntu) supplied just enough systemd API to run logind on sysvinit.
- [07:01] They chose not to keep supporting old sysvinit config files under /etc/default forever. Sensible settings got a one-time migration instead, so Debian behaves like other systemd distros.
- [07:38] Compatibility work: starting a service the old way (the exact command is garbled in the transcript) still works, through an LSB hook. Many users do not notice they run systemd; some ask for it and are told they already have it.
- [08:08] The default was switched on upgrades too, to keep new and upgraded systems alike. As a safety net, a fallback sysvinit binary could be picked from the GRUB menu.
- [08:52] Bug counts rose after the August 2014 switch in unstable, but the expected flood after the April 2015 jessie release did not come.
- [09:59] The main user complaint: systemd is stricter. Stale /etc/fstab entries (the list of disks to mount) now stop boot into an emergency shell instead of being silently ignored.
- [10:24] Example: an encrypted-swap helper for ecryptfs had been broken for years, leaving machines with no swap or unencrypted swap. Nobody noticed until systemd complained.
- [11:20] Already in stretch: predictable network interface names. The old method recorded names per MAC address in udev rules; it was racy, did not work for VMs or cloud, did not work with a read-only root, and broke when one image was copied to many machines. The new naming is declarative and only applies to new installs, not upgrades.
- [13:15] systemd-networkd: a small, event-driven service to bring up network interfaces, including bridges, VLANs and bonds, and it handles hot-plug. It is not a NetworkManager replacement; NetworkManager stays for desktops and Wi-Fi. At the time it did not run if-up.d scripts or integrate with resolvconf.
- [14:26] Ongoing: replacing early-boot rcS.d init scripts, the main source of dependency loops. A new lintian check was coming, with a mass bug filing.
- [15:08] Maybe for stretch: kdbus (D-Bus messaging inside the kernel). It was not merged upstream; they uploaded a DKMS module to try it. (our note: kdbus was later abandoned upstream.)
- [16:46] Mentioned briefly: systemd presets (lists of which services are on by default, useful for derivative distros) and systemd-boot (a simple UEFI boot loader).
- [17:18] Ideas for volunteers: run systemd inside the initramfs (the small early-boot system) instead of shell scripts, giving a cleaner handover, fewer races and the whole boot in the journal. This tied to whether Debian keeps initramfs-tools or moves to dracut.
- [17:59] debhelper: the three separate steps (dh_systemd_enable, dh_installinit, dh_systemd_start) felt bolted on and should be unified.
- [18:32] Packages should use systemd features: timers, path and socket activation, and sandboxing. A couple of lines in a unit file can confine a service almost like a container.
- [19:57] Q&A: networkd sits between ifupdown and NetworkManager because it reacts to devices coming and going. systemd in the Debian installer was not studied; the initramfs matters more. Native unit files are added beside init scripts, which policy still required.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Add sandboxing settings (for example ProtectSystem, NoNewPrivileges, PrivateTmp) to every OneMind unit and gate on `systemd-analyze security` scores in CI (our note) | Take | Our services (Go daemon, gateway, update, display units) | The talk says this costs a few lines and is rarely done; it fits our read-only, least-privilege design |
| Use predictable interface names and never MAC-pinned udev rules | Take | Image, networking | The talk names read-only root and one-image-many-machines as the cases the old scheme broke; that is exactly our image model |
| systemd-networkd for headless or cloud boards, NetworkManager where Wi-Fi or a desktop needs it (our note: today our x86 and VM boards pick NetworkManager and only cloud boards keep networkd) | Adapt | Networking (board.yaml `network:` choice) | The talk's own split between server and desktop use; keep the choice per board and revisit for headless leaf boxes |
| Use systemd presets to decide which services are on by default in our image (our note) | Adapt | Image build, rootfs | Presets are the Debian-native way for a derivative to change defaults without patching packages |
| Watch the systemd-in-initramfs question (initramfs-tools vs dracut or a systemd initrd) | Watch | Boot, TPM unlock, measured boot | Our secure boot notes already list this as open; a systemd initrd gives journal logging of early boot and better TPM integration (our note) |
| Keep strict fstab behaviour: missing disks should fail loudly, with a recovery target | Take | Boot, recovery kit | The talk shows silent errors hid broken encrypted swap for years |
| kdbus | Not for us | — | Abandoned upstream (our note) |

## Debian packages, tools and commands named
- systemd — the init and service manager — in Debian, default since jessie
- sysvinit, sysvinit-core — the old init, split into a transitional and a core package — in Debian
- init — essential meta-package that ensures an init system is installed — in Debian
- init-system-helpers — reimplements parts of systemd's enable logic for maintainer scripts — in Debian
- dh-systemd (dh_systemd_enable, dh_systemd_start), dh_installinit — debhelper steps for unit files and init scripts — in Debian (our note: later folded into debhelper itself)
- systemd-shim — runs logind without systemd as init — in Debian at the time
- logind (systemd-logind), journal (journald) — session tracking and logging — part of systemd
- ConsoleKit — older session tracker, deprecated
- udev — device manager that names network interfaces
- systemd-networkd — small event-driven network setup — in Debian, usable, not yet integrated
- ifupdown, NetworkManager, resolvconf — other network tools — in Debian
- ecryptfs (setup swap helper) — encrypted home tool whose swap setup was broken
- lintian — package checker; new check for rcS.d scripts
- kdbus and its DKMS module — kernel D-Bus; the DKMS module was prepared that day and they planned to upload it to experimental
- systemd presets, systemd-boot — default-enable lists and a UEFI boot loader — mentioned only
- initramfs-tools, dracut — tools that build the early-boot image — both discussed
- git-buildpackage on Alioth — how the systemd package was maintained then

## Open questions and things to verify
- Most "future" items are from 2015. Check today's state: networkd hooks, debhelper's single dh_installsystemd step, and whether Debian 13 still uses initramfs-tools by default (our note: it does, dracut is available).
- Whether OneMind should move to a systemd-based initrd for TPM unlock and measured boot; our secure boot notes already flag this.
- UNCERTAIN: the first speaker is heard as "Michael Bibel"; Michael Biebl is our reading. Names of contributors (heard as "Didier Roche", "Felipe Sateler", "Marco d'Itri", "Tollef Fog Heen", "Michael Stapelberg") come from speech-to-text and are spelled from Debian knowledge.
- UNCERTAIN: the kernel version kdbus "might be proposed for" was garbled in the transcript.
- The talk skipped some slides for time, so parts of the debhelper plan were not explained.

## One line from the talk
"systemd opts for correctness" rather than hiding errors.
