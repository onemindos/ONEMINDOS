<!-- SPDX-License-Identifier: Apache-2.0 -->
# GRUB, ancient and modern

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=xntX0TuRhlo |
| Event and speaker | Colin Watson, de facto GRUB maintainer in Debian and a GRUB upstream developer (stated by him). The archive link in the transcript header places it at DebConf14 (2014); he refers to the DebConf of the year before. Audience members named: Steve McIntyre, Tom (Marble), Ben. |
| Length | 47 minutes |
| Area | boot |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — a clear history of how GRUB works and why it is built that way, plus warnings about buggy UEFI firmware and the "removable path" that still bite us; the Debian Secure Boot status it describes is long out of date |

## The answer first

A recruitment talk by Debian's GRUB maintainer. He explains why the old GRUB ("GRUB Legacy") had to be rewritten, how GRUB 2 is built like a small operating system with modules, and which problems were still hard in 2014: the config generator, MBR disks, multiple disks, UEFI firmware bugs and Secure Boot signing in Debian.

For OneMind the most useful lessons are about firmware. Some UEFI machines ignore normal boot entries and only boot the "removable media" fallback file, and no firmware Steve McIntyre knows of falls back to a second EFI partition. We already put a signed fallback file on the ESP; the action is to test our A/B boot-entry switching on real, older PCs, because cheap firmware is exactly where this breaks.

## What the talk says

- [00:00] Colin Watson calls this a recruitment drive: he maintains GRUB in Debian largely alone and needs help. GRUB (GRand Unified Bootloader) started in 1995; people preferred it to LILO because you did not have to reinstall the loader after each new kernel.
- [01:34] GRUB Legacy was started by Erich Boleyn (heard as "Eric Boulain") to boot the GNU Hurd, around the "multiboot" standard. It stood out because you could edit menu entries at boot with an Emacs/bash-style interface and it could read filesystems.
- [03:14] Old layout: stage 1 in the 512-byte MBR, a separate stage 1.5 per filesystem type, and stage 2 with all real features. Problems: no clean way to add things like LVM (one stage 1.5 per filesystem per layer would explode), heavy PC BIOS assumptions, and UEFI support only via hacks.
- [05:30] Upstream maintenance faded, so Debian, Ubuntu, Fedora and SUSE each ended up with a different GRUB Legacy, with different install tools. Upstream cannot support GRUB 0.97 because it is not one product.
- [06:41] GRUB 2 began around 2002 as "PUPA" (a pun: a pupa follows a larva, or grub; "PUPA" is how he spelled it out). Roughly usable around 2007, adopted by distributions around 2009, version 2.0 in 2012. The first non-x86 port was PowerPC in 2004.
- [08:49] GRUB 2 design: a small core with a virtual filesystem layer and a module loader; nearly everything is a module. grub-install builds a minimal "core image" with just the modules needed to read /boot/grub. Layers stack: XFS on LVM on RAID works; a loopback module even boots a system stored in a file. Almost all code is portable C; PC BIOS assembly is about 4,500 lines.
- [11:37] Platforms: several x86 flavours including Xen PV, and ARM and ARM64 added the year before. Many ARM32 boards fail because their U-Boot lacks the API GRUB needs. Nearly all of jessie's release architectures except s390x have some GRUB support.
- [12:33] Debugging: the same filesystem code is built into user tools, grub-probe and grub-fstest, so disk-reading bugs can be chased with GDB or Valgrind without rebooting. grub-mount is a FUSE filesystem using GRUB's code: a truly read-only view of the disk exactly as the bootloader sees it, useful for os-prober.
- [15:13] At boot there is an interactive shell with a "debug" variable. grub-mkrescue builds a small ISO with your GRUB; booting your real disk with QEMU in snapshot mode lets you test without risk. A hello-world command is about 30 lines.
- [16:21] Config generation: Debian's old update-grub guessed which parts of menu.lst you had edited, which caused complaints; mixing hand edits and generated text in one file is a bad idea. GRUB 2's grub-mkconfig builds grub.cfg from /etc/default/grub and scripts in /etc/grub.d. But deep changes mean editing complex shell scripts that are hard to merge on upgrades; he thinks a third design (maybe templates) is needed.
- [18:41] MBR disks: no proper place for boot code beyond 446 bytes. Options: a file at a fixed offset (filesystems may move it), a filesystem embedding area (Btrfs has one), or the gap before the first partition, which GRUB uses. Some Windows software writes there (licence-trial markers), so GRUB added error correction to survive a few overwritten sectors. 1 MiB partition alignment now leaves room.
- [22:18] Multiple disks: Linux cannot tell which disk the BIOS booted from or will boot next; the least bad answer is to install to all fixed disks.
- [23:09] GPT is, in his view, probably the best thing from the UEFI spec: a real partition type for boot code, even on BIOS. But vendors read the protective-MBR rules differently (old Apple hybrid MBRs; some PCs need an active flag the spec forbids).
- [25:16] UEFI is now the base of PC firmware (vendors build on Intel's TianoCore); expect the legacy BIOS layer to vanish. GRUB's UEFI support is fine. Secure Boot (firmware only runs signed pre-boot code) can threaten user freedom; the community found schemes that still let owners change their OS. It works in Ubuntu; for Debian, the archive software (heard as "DAC", most likely dak, UNCERTAIN) must be able to sign bootloaders with a Debian key, which he failed to push forward.
- [27:47] The EFI system partition layout: the spec separates fixed-disk and removable-disk paths. Debian follows it, but some firmware only boots the removable path. They need a persistent way to choose it, ideally detected automatically rather than asking an incomprehensible installer question.
- [28:33] Non-x86: two architectures heard as "Parpacy" and "Spark" (probably PowerPC and SPARC, UNCERTAIN) work and the default loader could switch to GRUB; some MIPS types work, and building the installer for a Yeeloong laptop on top of GRUB took about a tenth of the expected work; the arm64 port was about 2,000 lines of patches.
- [30:09] Why GRUB by default rather than LILO, SYSLINUX/EXTLINUX, yaboot or booting the kernel straight from UEFI: simpler loaders push complexity into the installer (forbidding setups, extra /boot partitions). A loader that handles almost anything can also notice when the last boot failed. He adds that some old MIPS loaders could not load an initramfs or boot anything but ext2/3/4, which forced restricted kernel configs; an audience member says a recent switch removed that limit.
- [33:28] Wanted help: a better config system; MBR installs where the core image goes to a disk that is not actually booted, so it drifts out of step with new modules and breaks; Debian signing plus shim and MokManager so users control signing and signed kernels can be required; ESP layout; a Xen PV boot convention; GRUB by default on more architectures.
- [37:02] Q&A: GRUB 2 documentation went stale during the rewrite; he got about halfway through documenting every command and wants it shipped in the package. For mirrored disks, the GRUB package records disks (he is unsure whether by UUID or by path) and offers to update when one vanishes, and the installer had a bug installing to only one disk. Regression testing: module isolation and some boot tests in the build system; he wants emulated boot tests on ci.debian.net via autopkgtest. A second voice (apparently Steve McIntyre) knows of no UEFI firmware that falls back to a second ESP, and some firmware only recognises the installed loader after an odd sequence of reboots and removable-media boots.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Always ship the removable-path fallback file (EFI/BOOT/BOOTX64.EFI, BOOTAA64.EFI) on the ESP | Take (we already do this: signed slot-A UKI as fallback) | Boot, installer | The talk confirms some firmware boots only that path |
| Test RAUC's firmware boot-entry switching (BootNext/BootOrder; our note, the talk does not name them) on several real, older PCs, not only OVMF | Take | Boot, updates, hardware lab | The talk describes firmware that forgets or ignores entries; our rollback depends on those entries |
| Plan for one ESP only; mirrored boot disks will not get automatic firmware fallback | Take | Disk layout, hub role | a second speaker (apparently Steve McIntyre) knows of no firmware that falls back to a second ESP (our note: if we mirror, sync both ESPs and add both entries) |
| On boards still on GRUB, never hand-edit grub.cfg; use a small /etc/grub.d snippet or a fixed generated file in the image | Adapt | Image build (GRUB boards) | Talk warns that mixing hand edits and generated text breaks on upgrades; a read-only image avoids the merge problem |
| Use grub-mkrescue and QEMU snapshot mode to test boot changes safely | Adapt | Boot testing, T1-T5 | Cheap way to try loader changes without touching a real disk |
| Use grub-mount or grub-fstest when debugging "GRUB cannot read the disk" on our GRUB boards | Watch | Support, lab | Shows exactly what the loader sees |
| Rely on Debian's signed shim/GRUB chain | Not for us (our note) | Secure Boot | The talk only says shim was not yet in Debian. We use owner-held keys and signed UKIs started by firmware; our own notes show GRUB chainloading under Secure Boot needs shim |

## Debian packages, tools and commands named

- grub (GRUB 2, GRUB Legacy 0.97) — bootloader — Debian default on x86 per the talk
- grub-install — builds and installs the core image — named
- grub-mkconfig, update-grub, /etc/default/grub, /etc/grub.d — config generation — named
- grub-probe, grub-fstest — user-space tools using GRUB's disk code — named
- grub-mount — FUSE read-only mount with GRUB's code — named
- grub-mkrescue — makes a small bootable ISO — named
- grub-pc postinst — package step that tracks install disks — named
- PV-GRUB 2 / grub-xen-bin — GRUB for Xen guests — said to be in unstable (UNCERTAIN package name)
- os-prober — finds other operating systems — named
- mbr (Debian package) — tiny 446-byte boot code — named
- LILO, SYSLINUX, EXTLINUX, yaboot — other loaders — named
- shim, MokManager — Secure Boot first stage and key manager — named as not yet in Debian
- dak — Debian archive software, needed for signing — named
- QEMU (snapshot mode), GDB, Valgrind — testing and debugging — named
- TianoCore — Intel's open UEFI code base — named
- debian-installer, ci.debian.net, autopkgtest — named in passing

## Open questions and things to verify

- This is a 2014 talk. Debian has since shipped Secure Boot with signed shim and GRUB; the "not done" status is out of date (our note).
- The removable-path setting Debian later added (our note: a debconf option in grub-efi packages to also install to the removable path) is not described here; check the trixie package.
- Whether our target old PCs honour BootNext reliably is unknown until tested on real hardware.
- "Eric Boulain" is Erich Boleyn; "Felix Zielke" and "Jordi Malach" are likely Felix Zielcke and Jordi Mallach; "Vladimir Serbenenko" is likely Vladimir Serbinenko; "Ryan Lorty" UNCERTAIN; "Yilung" is the Lemote Yeeloong laptop. All UNCERTAIN spellings.
- The "error correction on the core image" claim is reported as heard; detail not given.
- The last minute of audio (Plymouth, "3-3-8") is off-mic chatter and unclear.

## One line from the talk

"mixing user-editable and automatically updated content in this same file"
