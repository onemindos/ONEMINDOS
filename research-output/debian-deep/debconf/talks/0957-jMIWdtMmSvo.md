<!-- SPDX-License-Identifier: Apache-2.0 -->
# What's new in the Linux kernel

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=jMIWdtMmSvo |
| Event and speaker | DebConf18, 31 July 2018 (from the archive link in the transcript header). Speaker: Ben Hutchings, Debian kernel team and long-term support team member (introduced by the host). |
| Length | 40 minutes |
| Area | hw |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a solid yearly kernel round-up, but it covers Linux 4.15-4.18 (2018); most points are now history. A few still touch our choices |

## The answer first

Debian's kernel maintainer walks through what changed in Linux 4.15 to 4.18 and what Debian did about it: RISC-V, security hardening, the Meltdown and Spectre CPU flaws, the year-2038 clock problem, user namespaces, SATA power saving, and kernel packaging changes.

For OneMind the lasting lessons are small but real. CPU flaw fixes need CPU microcode from Debian's non-free area, so our images must ship it (we already list the microcode packages). Debian had just added the settings to build real-time kernels for armhf and arm64, waiting for an RT patch set. And the signed-kernel packaging he mentions is Debian's Secure Boot route, which we replace with our own keys.

## What the talk says

- [00:26] The speaker has worked on the Linux kernel, initramfs and firmware packaging for over 10 years, does about half of Debian's kernel packaging, handles kernel updates for Debian LTS, maintains the 3.16 stable series on kernel.org (and earlier 3.2), and a 4.4-based branch for the Civil Infrastructure Platform.
- [01:28] Linux releases about five times a year with weekly-ish stable fixes. New features often need user-space and distribution changes, and the kernel team needs help from other developers.
- [02:42] Updates to last year's items: schedutil (a CPU speed governor tied to the task scheduler) is still not Debian's default. Tools for shingled (SMR) very large hard drives, dm-zoned-tools, still have no packager.
- [04:03] The block layer (the kernel part handling all disk access) moved to a new driver interface (blk-mq, multi-queue; our note on the name). Debian switched the SCSI disk default around 4.16/4.17 without complaints; SD cards and embedded flash (MMC) switched too; MD RAID was the last big holdout.
- [05:33] The ARM Mali GPU kernel driver is GPL but its user-space part is proprietary, so it is not in mainline Linux and sits in Debian's contrib section. The statx system call is now in glibc 2.28.
- [06:36] RISC-V: an open instruction set from 2010; Debian targets only the 64-bit version (riscv64). Basic support came in Linux 4.15, then a console driver, performance monitoring and tracing.
- [08:22] Hardening: timer callbacks now get a pointer to their structure instead of an attacker-chosen argument, making overflows less useful; future control-flow integrity would add runtime type checks. Hardened usercopy (copying data between programs and kernel) can now whitelist the part of a structure that may be copied.
- [11:48] Meltdown and Spectre explained: CPUs guess ahead (speculative execution); wrong guesses are thrown away but leave traces in caches that attackers can time to read secrets such as encryption keys. Real fixes need new CPU designs; for now, microcode updates plus kernel changes.
- [15:07] Spectre v1 (bounds check bypass) is handled case by case in sensitive array lookups. Spectre v2 (branch target injection) is mitigated in the kernel on x86, POWER and System z; extra x86 fixes need new microcode, available only with Debian's non-free section or a vendor BIOS/EFI update.
- [17:52] Meltdown, the worst, is fixed on amd64 and arm64 with page table isolation (kernel memory unmapped while user programs run), with real speed costs for some workloads. No fix existed yet for 32-bit i386.
- [21:27] Spectre v4 (speculative store bypass) mostly matters for sandboxes; its microcode-based fix is costly, so it is on by default only for sandboxed processes, adjustable on the kernel command line. A floating-point register leak (Intel only) was fixed by turning off an optimisation.
- [21:56] Year 2038: 32-bit systems store time as seconds since 1970 in a signed 32-bit number, which overflows in early 2038. Kernel internals were nearly ready for 64-bit time, but no architecture had wired the new system calls and glibc support was slow; not expected for buster, perhaps bookworm.
- [24:27] Many 32-bit Debian programs still lack large file support (files over 2 GB). He suggests turning on large-file and 64-bit time by default in dpkg-buildflags, early in a release cycle.
- [26:20] User namespaces (let a normal user be "root" inside a container) exposed many security bugs, so Debian kernels disable unprivileged creation by default. Only safe filesystem types can be mounted inside them; FUSE (filesystems run as normal programs) is now allowed. He suggests more FUSE filesystems could make mounting untrusted hot-plugged devices safer.
- [29:50] SATA link power management: Linux 4.15 added a mode copying Windows' settings on Intel controllers. Debian enabled it from 4.17; some boot hangs were reported (no data loss known), so some drives may need blacklisting.
- [32:19] Packaging: a template source package now feeds Debian's signing service for Secure Boot signed kernels and modules; source packages can choose which binary packages to build (useful for derivatives); kernel config files moved to their own binary packages; Python 2 build dependencies removed (perf docs moved from asciidoc to asciidoctor); real-time (RT) kernel packages added for armhf and arm64, waiting on an RT patch set for 4.18; all repos moved to Salsa, merge requests preferred.
- [35:57] Q&A on why glibc 64-bit time is slow: many library calls are affected and ABI and source compatibility rules are strict; the build-time switch will work like the old large-file macro.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Ship intel-microcode and amd64-microcode in every x86 image | Take — we already do this | Image build, non-free firmware | The talk says key Spectre fixes need microcode from non-free or a vendor BIOS update. Old PCs rarely get BIOS updates. |
| Keep a real-time kernel variant on Debian's own RT packages, including arm64 | Take — partly already | Real-time kernel variant, arm64 boards | Debian added RT packages for arm64 in this period. (our note) We reference linux-image-rt-amd64; check the arm64 RT package for Pi 5 and Jetson. |
| Sign Debian's kernel and modules with our own Secure Boot keys, since Debian's signed kernel trusts Debian's key | Watch | Secure Boot with owner keys, UKI signing | The talk describes Debian's signing template; our owner-key route must cover module signing too. (our note) Verify how we handle module signature checks. |
| Decide unprivileged user namespaces on purpose, per role | Take — we already do this | Hardening sysctl, k3s, rootless tools | Talk explains the security trade-off; our hardening config already addresses it. (our note) Debian's default has changed since 2018; recheck for trixie. |
| Include a hardware-quirk path on the kernel command line for SATA power-saving boot hangs on old PCs | Adapt | Old x86 hardware support, installer | Debian saw boot hangs after enabling the Windows-like SATA power mode. Old PCs are a target for us. |
| Prefer FUSE or user-space mounting for untrusted USB drives | Watch | Files, kiosk, offline packs import | Kernel filesystem code is not robust against crafted disks; worth considering for imported media. |
| 32-bit i386 and year-2038 concerns | Not for us | — | (our note) We target amd64 and arm64 only, which use 64-bit time already. |

## Debian packages, tools and commands named

- linux (Debian kernel source package) — maintained by the Debian kernel team on Salsa.
- dm-zoned-tools — tools for shingled (SMR) drives — request for package filed, not packaged at the time.
- Mali kernel driver — ARM GPU driver — in Debian contrib, not mainline.
- glibc 2.28 — added statx support.
- intel and AMD CPU microcode — needed for some Spectre fixes — in Debian non-free (package names are our note: intel-microcode, amd64-microcode).
- Xen — hypervisor, possibly also mitigated (speaker unsure).
- dpkg-buildflags — sets default build flags (heard "depackage build flags").
- FUSE — filesystems in user space.
- Debian signing service template package — for Secure Boot signed kernels.
- kernel config binary packages — copies of Debian's kernel configs (names not stated).
- asciidoc, asciidoctor — documentation tools; perf docs moved to asciidoctor.
- RT kernel packages for armhf and arm64 — config added, waiting for a 4.18 RT patch set.

## Open questions and things to verify

- Everything here is as of Linux 4.18 (mid-2018). Spectre/Meltdown mitigations, user-namespace defaults and 64-bit time have all moved on since. (our note: Debian 13 completed a 64-bit time_t transition for 32-bit ports.)
- Whether Debian later made schedutil the default governor is not covered.
- Whether the SATA power-saving boot hangs were resolved with a drive blacklist is not stated.
- Which RT kernel packages exist for arm64 in Debian 13, and whether they fit the Pi 5 kernel, needs checking.
- "Selsa" is Salsa, Debian's GitLab; "SkedUtil" is schedutil; "DMZonedTools" is dm-zoned-tools. Other names may be misheard. UNCERTAIN where noted.

## One line from the talk

"Linux releases early and often, about five times a year in fact."
