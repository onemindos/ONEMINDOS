<!-- SPDX-License-Identifier: Apache-2.0 -->
# What's new in the Linux kernel (and what's missing in Debian)

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=wPkQWt68sjk |
| Event and speaker | Event not stated in the talk (the speaker only says he gave last year's edition in Toulouse). Speaker: "Ben", a member of Debian's kernel team and long-term support team; the talk was pre-recorded because he was unwell. |
| Length | 37 minutes |
| Area | hw |
| Transcript source | YouTube auto-captions (errors in names and terms are possible) |
| Worth for OneMind | 4 — it explains how Debian's real-time kernel is changing and how kernel revocation under Secure Boot (SBAT) is arriving; both touch things we ship. |

## The answer first

This is the yearly kernel update from Debian's kernel team, covering Linux 6.13 to 6.16. (Our note: Debian 13 ships the 6.12 kernel, so all of this is newer than what we build on.)
Two parts matter to us. First, Debian's real-time kernel is no longer a patched kernel: it is becoming the normal kernel with different settings, and in that move it loses some hardware support. Second, the kernel itself is getting a Secure Boot "generation number" (SBAT), so old, unsafe kernels can be blocked without filling up the firmware's block list.
The single most useful thing to do: before we ever move our real-time board to a newer kernel, test it on Intel graphics, and plan our own kernel generation numbers to line up with Debian's.

## What the talk says

- [00:51] The speaker has worked on the kernel for about 15 years, in Debian and in his paid job. He does kernel packaging and backporting (bringing fixes to older versions).
- [01:18] A new kernel version arrives every 9 to 10 weeks, about five or six a year. Big features are built over several versions, and many need changes outside the kernel too: new tools, changed programs, or changes to Debian packaging.
- [02:31] Updates on older topics. io_uring (a newer way for programs to do input and output without waiting) gained more abilities. ID-mapped mounts (a way to share one disk image between containers that use different user numbering) can now be nested, which should help containers inside containers.
- [03:17] Rust in the kernel keeps growing: many more "bindings" (glue that lets Rust code call the kernel's C code) exist, and Rust now builds for 32-bit ARM. But there is still no big Rust driver; the new NVIDIA GPU driver "Nova" is only a skeleton. bcachefs (a newer filesystem) is probably leaving the main kernel because of unresolved conflicts between people, but should stay usable as a separately built module.
- [04:39] Preemption explained: preemption means the kernel can pause one task to let a more urgent one run. There are four long-standing build choices, from "none" (most total work done) through "voluntary" (a compromise) and "full" (low delay) to "RT" (real time: the smallest worst-case delay, not the smallest average delay).
- [07:12] Debian uses the compromise setting on most builds, and offers a separate real-time kernel on some architectures. A newer "dynamic" option lets the choice between the first three be made at boot instead of at build time; Debian has it on only on amd64 so far and may turn it on elsewhere.
- [08:35] A new "lazy" mode is meant to replace the "none" and "voluntary" choices in the long run. Ordinary tasks wait up to one timer tick before interrupting, which costs little throughput, while real-time tasks (for example audio mixing) still get in quickly. Debian has turned it on in experimental, so it is headed for the release after Debian 13.
- [09:56] Large atomic writes: an "atomic" write either lands completely or not at all, even if power is cut. Databases use blocks bigger than the disk's guaranteed size (the speaker says 4 KB on the disk against 16 KB in MySQL and PostgreSQL), so they do extra careful writing to survive half-written blocks. Modern NVMe (and some SCSI) drives can write bigger blocks atomically, and the kernel can now pass that ability up through ext4, XFS (needs a per-file flag), software RAID levels 0, 1 and 10, and the device-mapper mode that LVM uses. Programs must opt in with a new flag. A quoted measurement claims 60 to 100 percent faster MySQL.
- [14:52] BPF (small checked programs that run inside the kernel) gained a lock type that can detect and recover from deadlock, two new instructions for lock-free code, and ways to walk through trees and lists without removing items.
- [17:00] Script execution control: a security policy can say "only programs under the system directory may run", but that never covered scripts started by naming the interpreter first. A new kernel check lets interpreters ask "is this script allowed?" before running it. The speaker says every interpreter, and the dynamic linker for shared libraries, should call it.
- [19:26] FUSE (filesystems that run as ordinary programs instead of inside the kernel) is safer, more portable and free in licence choice, but slower. FUSE can now talk to the kernel through io_uring, with a channel per processor, removing one main bottleneck.
- [23:51] Secure Boot Advanced Targeting (SBAT): the speaker says Debian will have to deal with this fairly soon, because the kernel is part of the Secure Boot chain of trust. The firmware block list of bad boot programs has only tens to hundreds of kilobytes of room and keeps growing. SBAT gives each boot component one "security generation" number, and only the minimum allowed number per component is stored in a firmware (EFI) variable; each boot stage checks both the signature and the generation of what it loads. shim, GRUB and Windows already do this. The kernel gains it in 6.16 for arm64, LoongArch and RISC-V; x86 is expected in 6.17.
- [26:16] Debian packaging changes. The real-time patch set is now mostly in the main kernel, so in experimental Debian dropped the patches and builds the RT flavour only by changing settings. Result: no RT kernel for armhf for now, and the Intel graphics driver (i915) is missing from the amd64 RT kernel because it has problems under real time that Debian's patch set used to fix and the main kernel does not yet. One broken SH4 flavour was also removed.
- [27:09] More packaging: a new tools package provides the firmware converter needed to build firmware-free from source; kernel images are compressed with zstd instead of xz on most architectures (faster, similar size); BPF type information now works for modules built outside the kernel; package names get a release-specific suffix to tell backports from stable; hook scripts that run on kernel install and removal can now live in the system share directory as well as the admin config directory (in place in Debian 13, to be used in the next release).
- [29:47] Smaller fixes: the `test-patches` script (used by bug reporters to build a kernel with a trial patch) failed when no email address was set in the environment, now fixed. After several reports where the AMD GPU driver did not load because third-party software had left a blacklist entry behind, the kernel bug-report script now collects more module-loading configuration. The team's git branches were renamed to roughly follow DEP-14.
- [30:54] Hardware and virtual-machine support added or improved: AMD and Intel confidential virtual machines, AWS Nitro enclaves, ARM confidential compute, several ARM, LoongArch and RISC-V chips, and one ARM laptop.
- [33:12] Questions. On the EEVDF scheduler (the newer way the kernel shares processor time): the speaker believes it is already the standard one in Debian 13, but says he may be misremembering. On script checking: he does not know which interpreters support it yet; he knows only of related work in Python for Windows and guesses Linux will follow.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep our real-time board on Debian 13's signed `linux-image-rt-amd64`, and add a graphics check (does the desktop come up on Intel graphics?) to that board's tests before any move to a newer kernel | Take | Real-time kernel board, QEMU and lab tests | The talk says the newer Debian RT kernel is built without Intel's i915 graphics driver. A kiosk or desktop box on Intel graphics could lose its screen. We already ship the RT board; this adds one guard. (our note) |
| Plan how our own SBAT generation number relates to the kernel's future one | Adapt | Secure Boot, signed kernel image (UKI), release signing | We already embed an SBAT entry for our own signed boot image. When Debian kernels carry their own generation (6.16 on arm64, 6.17 on x86 per the talk), we should carry it through and document who raises which number. (our note) |
| Do not build a real-time ARM variant on assumptions; check which RT flavours Debian actually ships per architecture | Watch | arm64 boards (Raspberry Pi 5, Jetson) | The talk says RT for 32-bit ARM (armhf) is gone in experimental; it does not say arm64 RT is affected. Debian native first means we follow what Debian builds. (our note) |
| Watch "lazy" preemption for the release after Debian 13 | Watch | Kernel choice for all boards | If it gives good audio and control latency on the normal kernel, some boxes may not need the separate RT kernel at all. Nothing to do on Debian 13. (our note) |
| Note large atomic writes as a future speed-up for databases on the box | Watch | PostgreSQL behind the gateway, storage layout | Needs a newer kernel than Debian 13 has and a database that opts in. Our LUKS layer was not listed among the supported layers in the talk; verify before relying on it. (our note) |
| Track script execution control as a future hardening step | Watch | Read-only root, AppArmor policy, Python gateway | It would let us enforce "only our signed files run" for scripts too, but only once Python and shells support it. The speaker did not know of any that do. (our note) |
| Put any of our own kernel-install hook scripts in the system share location, not the admin config directory | Adapt | Our .deb packages, image build | Debian 13 supports it per the talk, and it fits a read-only root where the config directory is for the owner's changes. (our note) |
| Rust drivers, bcachefs, BPF locking details | Not for us | — | No effect on what we ship today. (our note) |

## Debian packages, tools and commands named

- linux (kernel packages) — the Debian kernel — in Debian.
- RT flavour, for example the amd64 real-time kernel — kernel built for real-time use — in Debian; changing to a settings-only build in experimental.
- linux-misc-tools (heard as "Linux MIS tools", UNCERTAIN name) — new package of small kernel tools — added recently per the talk.
- ihex2fw — converts firmware from a text format to the binary the kernel loads — shipped in the new tools package.
- firmware-free, firmware-nonfree — firmware packages — in Debian; firmware-free can now be built from source with packaged tools.
- linux-support packages — helper files for building other packages — removed.
- shim, GRUB — boot loaders that already check SBAT — in Debian (implied).
- zstd (Zstandard) and xz — compression formats for the kernel image — zstd now used on most architectures.
- test-patches — script in the kernel source package for building a kernel with a trial patch — in the Debian source package.
- kernel image hooks — scripts run on kernel install and removal — supported in Debian 13 from the share directory.
- io_uring, FUSE, BPF and BTF, ID-mapped mounts — kernel features — not packages.
- `pwritev2` with `RWF_ATOMIC`, `statx` with `STATX_WRITE_ATOMIC` — the calls a program uses for atomic writes — kernel interfaces.
- `execveat` with `AT_EXECVE_CHECK` — the call an interpreter uses to ask if a script may run — kernel interface.
- SELinux — named as an example security module — status in Debian not discussed.
- ext4, XFS, MD software RAID, device-mapper (dm-linear), LVM — storage layers that pass atomic writes through.
- MySQL, PostgreSQL — databases named as beneficiaries — status in Debian not discussed.
- Nova — skeleton Rust driver for newer NVIDIA GPUs — not yet useful.
- DEP-14 — Debian's convention for naming git branches — the kernel team's branches now roughly follow it.

## Open questions and things to verify

- Which RT kernels will the release after Debian 13 actually ship, and has the Intel graphics driver problem under real time been fixed since the talk?
- The captions garble the "dynamic" preemption explanation (they swap boot time and build time). We wrote the sense that fits the rest of the talk. UNCERTAIN.
- The EEVDF answer was hedged by the speaker himself. Verify on a Debian 13 box. (our note: EEVDF replaced the old scheduler upstream in 6.6, so a 6.12 kernel should have it.)
- Did SBAT for x86 land in 6.17 as expected, and how does Debian set the generation number for its signed kernels?
- When collecting diagnostics from a box, should we also capture module blacklist settings, as Debian's bug script now does? (our note)
- Does the dm-crypt layer (what LUKS uses) pass large atomic writes through? The talk lists only some device-mapper modes and names the one LVM uses.
- The 60 to 100 percent MySQL figure is second-hand (a news site quoting the ext4 maintainer); treat it as a claim, not a measurement.
- Names of chips and boards near the end are badly misheard in the captions; we left most of them out. UNCERTAIN.
- The compiler dependency change ("for host" packages) was unclear in the captions. UNCERTAIN.

## One line from the talk

"So really all script interpreters should be calling this."
