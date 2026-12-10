<!-- SPDX-License-Identifier: Apache-2.0 -->
# Hardware enablement in Debian: the Thinkpad X13s experience

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=WH-e3ibFjuw |
| Event and speaker | The archive link in the transcript header points to MiniDebConf Cambridge 2023. The speaker is introduced by a name heard as "Emanuela Loca" (UNCERTAIN spelling), a Debian developer since November 2003, who calls the talk their 20th Debian birthday. |
| Length | 39 minutes |
| Area | hw |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — a clear, honest recipe for bringing up a new arm64 machine on Debian; useful method for our board work, but the laptop itself is not our hardware |

## The answer first

This talk shows, step by step, how one person got Debian running on a new arm64 laptop (the ThinkPad X13s). The work was mostly switching on kernel drivers and then making sure the right drivers end up in the first small boot image.

For OneMind the lesson is a method, not a product: when a new board will not boot or the screen stays black, the cause is usually a driver missing from the initramfs (the tiny starter system the kernel loads first), and it can "work by accident" on one image and fail on another. The most useful thing to do is keep an explicit, per-board list of drivers that must be in our initramfs, and test each board image on its own.

## What the talk says

- [01:03] The goal is Debian working well on an arm64 laptop. The core of the job is turning on kernel modules (drivers the kernel can load) in Debian's kernel configuration, then getting from a kernel package to something that can install the system.
- [02:30] What did not work at the time: EFI variables (settings stored in the machine's firmware, used to tell it where the boot loader is). The two needed kernel modules existed only in a development branch of Linux. Sound started working the day before the talk.
- [03:20] Three things depend on the maker's firmware, not on Debian: virtualization (running virtual machines), Secure Boot, and pointer authentication (a CPU security feature). Everything else worked: screen, disk, touchpad, and running 32-bit ARM programs at full speed.
- [04:24] How to install at that time: take the daily arm64 "netinst" installer image, boot with a kernel option that switches pointer authentication off, say yes when the installer offers to put GRUB in the "removable media path" (a fixed fallback location, needed because EFI variables cannot be set), and add one module to the initramfs before the first reboot.
- [06:39] Changing the Debian kernel: the packaging lives on Salsa (Debian's GitLab) with one branch per release. It holds only the debian folder; a script (heard as "genorig.py") fetches the upstream kernel source. Driver settings are in a config file; you may add a setting anywhere, and a team script (heard as "kconfigeditor2") puts them in order and checks them.
- [08:51] Building a test kernel: Debian's kernel handbook explains it. Build profiles let you skip slow parts (debug symbols, tools such as perf, documentation). A script regenerates the control file. You can set your own "ABI name" so your test kernel is clearly named and does not get mixed up with the official one.
- [11:42] The Debian installer is basically a kernel plus an initramfs plus small special packages called udebs (stripped-down packages used only by the installer). Some udebs carry kernel modules. Files in the kernel source decide which module goes into which udeb. Putting everything in the first image would work but makes it large.
- [14:09] A trap: the small "netboot" image has a much bigger initramfs than the larger "netinst" image, because netboot cannot load extra udebs from a disk. The screen worked on netboot and failed on netinst.
- [17:18] The cause: the display driver was being pulled in only as a side effect of a network-card package. The fix was to list the needed module explicitly in the initrd.
- [17:46] Building a test installer: a kernel-team script makes a test-signed kernel (official kernels are signed in a second step with Debian's key); sbuild (Debian's clean-room build tool) then produces the udebs; they go in a "localudebs" folder in the installer source; a make target builds a mini ISO.
- [19:27] Customising boot media: ISO images are read-only. On UEFI machines you can instead format a USB stick as FAT32 and copy the ISO contents onto it. Then you can swap GRUB or shim, edit the GRUB config, or add a preseed file.
- [21:06] Preseeding means answering the installer's questions in advance from a file, for fully or partly automatic installs. A "late command" can also run commands inside the freshly installed system; the speaker uses it to add the initramfs module automatically.
- [22:55] Building a full install CD with debian-cd needs a mirror of the Debian archive (slow to get), a patch to allow unsigned local packages, and two edited config files. The speaker got it working once and says it needs polish.
- [25:58] Live images (boot and try without installing; they include the Calamares installer) are made by a different team. There was no official arm64 live image because cross-built images were not reproducible. With the live-build package you can make your own: one configure command, one build command, plus options for kernel arguments, extra initramfs modules and extra packages.
- [28:35] Next steps: firmware fix for pointer authentication; use "softdep" (a way to declare that one module needs another) so the manual module list can go; EFI variable support so the GRUB workaround can go.
- [32:40] Questions: virtual machines are blocked by the privilege level the firmware boots into. Secure Boot is blocked because the firmware menu lacks the third-party certificate option, and own keys cannot be enrolled without EFI variables.
- [34:20] Question on getting this into Debian 12 (bookworm): most of the needed drivers first appeared in kernels 6.5, 6.6 and 6.7 and are not backported to bookworm's 6.1 kernel, so for this laptop the answer is no. In general, if a driver already exists in 6.1 and is only switched off, the kernel team can be asked to enable it. Another person says work on installer images that carry a backports kernel exists as a stack of patches but is not finished.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep an explicit per-board list of kernel modules that must be in the initramfs (display, storage, the board's "interconnect" drivers), and never rely on a module arriving as a side effect of another package | Take | Board definitions (arm64, Raspberry Pi 5, Jetson), initramfs build | The talk's black-screen bug came from exactly this. An explicit list makes boot repeatable. (our note) initramfs-tools reads such a list from its modules file. |
| Boot-test every image type separately (installer image, installed system, recovery), not only one | Take | QEMU boot batteries, installer image | One image worked and another failed with the same kernel. We already boot-test images; make sure the installer and recovery images are each in the battery. |
| Before buying or supporting an arm64 machine, check four things: EFI variables work, Secure Boot allows own keys, virtualization is available, and which kernel version first supports it | Take | Hardware support list, Secure Boot with owner keys | Our trust model needs own-key enrolment. On this laptop that was impossible at the time. |
| Use the GRUB "removable media path" fallback on boards whose firmware cannot store boot entries | Adapt | Installer, boot setup | It is the standard workaround. (our note) Many cheap boards and some VMs need it; our installer should handle it without a question. |
| Use Debian kernel build profiles and a custom ABI name if we ever rebuild the Debian kernel for a board | Watch | Real-time kernel variant, board kernels | Saves build time and keeps our test kernels clearly labelled. Debian-native first: prefer the stock or backports kernel and rebuild only when needed. |
| Preseed files for unattended Debian installs | Not for us | Installer | We ship our own signed image installer, not the Debian installer. Useful only for lab VMs that need plain Debian. |
| Do not target the ThinkPad X13s | Not for us | Hardware list | It needed very new kernels and maker firmware fixes; not one of our boards. |

## Debian packages, tools and commands named

- linux (Debian kernel source packaging on Salsa) — the kernel as Debian builds it — in Debian.
- genorig.py, gencontrol.py — kernel-team scripts that fetch the source and regenerate the control file — part of the kernel packaging (names heard, UNCERTAIN spelling).
- kconfigeditor2 — kernel-team script that sorts and checks kernel config files — in a kernel-team repository (UNCERTAIN spelling).
- dpkg-buildpackage — the standard package build command — in Debian.
- sbuild — clean-room package builder — in Debian.
- debian-installer (d-i), udebs, localudebs — the installer and its small packages — in Debian.
- netboot mini ISO, netinst ISO — two kinds of installer image — official Debian images.
- initramfs-tools, update-initramfs — builds the initramfs — in Debian.
- GRUB, shim — boot loader and the small signed first-stage loader — in Debian.
- preseed (preseed.cfg, late command, in-target) — installer automation — part of the Debian installer.
- debian-cd (easy-build.sh, CONF.sh) — builds full install CDs — in Debian.
- live-build (lb config, lb build) — builds live images — in Debian.
- Calamares — graphical installer used on live images — in Debian live images.
- softdep — module dependency hint — a kernel/modprobe feature.
- Salsa CI add-on heard as "branch2repo" — builds udebs in signed test repositories — mentioned by an audience member (UNCERTAIN name).

## Open questions and things to verify

- Speaker name is UNCERTAIN (speech-to-text). (our note) It is likely Emanuele Rocca; check the conference schedule before citing.
- The exact kernel option for switching off pointer authentication was garbled; (our note) it is probably `arm64.nopauth`. Verify before use.
- The name of the module added to the initramfs is not readable in the transcript; the speaker also could not say exactly which module was the missing piece.
- The talk is from late 2023. EFI variable support, firmware fixes and arm64 live images have likely moved on; check the Debian wiki page for the X13s for the state in Debian 13.
- Whether an official backports-kernel installer image exists now; the audience said work was in progress.

## One line from the talk

"So it was working by accident, but I was happy anyways."
