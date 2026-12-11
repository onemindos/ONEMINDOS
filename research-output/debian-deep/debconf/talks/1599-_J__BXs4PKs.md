<!-- SPDX-License-Identifier: Apache-2.0 -->
# The Linux kernel in Debian

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=_J__BXs4PKs |
| Event and speaker | Ben Hutchings of the Debian kernel team (introduced by name; heard as "Hutchins"); the archive link files it under DebConf11 (2011) |
| Length | 41 min |
| Area | hw |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — a clear map of how Debian ships kernels (flavours, meta-packages, RT, firmware, DKMS); the structure still holds, the versions are 2011 |

## The answer first
This is an overview of how Debian's kernel team packages Linux: one source package, many "flavours" (builds for different hardware), meta-packages that always point to the newest kernel, a separate real-time flavour, and non-free firmware kept apart.
For OneMind it confirms our house rule: take Debian's own kernel flavours (including the PREEMPT_RT one) and firmware packages instead of building our own kernel, and only go custom where a board truly needs it.
The most useful single point: the kernel's package name changes whenever its module interface (ABI) changes, which is what lets old and new kernels sit side by side. Our A/B slots give us that safety on top.

## What the talk says
- [00:16] The speaker introduces himself: kernel contributor since 2008, Debian kernel team uploader since 2009, first working on removing non-free firmware from the kernel package.
- [01:26] Linux supports more architectures and devices than anything else (he cites 24 architectures and over 2,000 drivers); it is still Debian's default kernel, with kFreeBSD as a newer alternative.
- [02:38] Kernel release model: the old even/odd numbering made users wait years for features. Now a new release comes every two to three months, each with a short bug-fix branch, plus long-term branches that distributions use (2.6.32 for squeeze). Linux 3.0 had just come out and was only a numbering change.
- [06:11] The team has about five general maintainers plus specialists for ARM, MIPS, Xen and bug triage; PowerPC lacks an expert.
- [07:44] Duties: about 1,000 open bugs, often with no logs; backporting fixes and new hardware support into stable (unlike most packages) while keeping the kernel ABI (the interface out-of-tree modules rely on) unchanged; reviewing build options each release so no driver is lost; smooth upgrades through big transitions such as kernel mode setting (graphics setup moving into the kernel) and libata (disk device names changing).
- [11:04] Packaging: the source package (then linux-2.6) builds binary packages whose names include the ABI version, because the kernel is like a shared library to external modules. It also builds headers, userland headers, patched source, documentation and tools such as perf (a performance profiler).
- [13:11] Meta-packages (empty packages that depend on the current real one), such as linux-image-<flavour>, let upgrades move across versions. A flavour is a build configuration for a CPU or board type, for example 486, 686-pae and amd64 on i386. The installer picks a meta-package so users always get the latest kernel of their release.
- [14:58] Separate source packages: firmware-free (the small set of firmware with source), linux-base (shared scripts and a perf wrapper), and linux-kbuild (the kernel build tools, split out for cross-building reasons).
- [16:24] Custom builds are sometimes needed, for example ARM boards that cannot share one configuration. Options: plain make, the upstream `deb-pkg` target, or the older kernel-package (`make-kpkg`), not maintained by the kernel team.
- [18:06] Out-of-tree features: OpenVZ and VServer dropped after squeeze because cgroups and namespaces (the kernel features containers use) replaced most of them; Xen now upstream; AUFS (a union filesystem layering a writable layer over a read-only one) still carried for Debian Live; grsecurity contentious.
- [20:30] Real-time: the PREEMPT_RT patches cap the worst-case delay in reacting to events, useful for industrial control, audio and some finance. Debian's Linux 3.0 package added an RT feature set, at first for amd64 only.
- [22:57] Out-of-tree modules: DKMS (originally from Dell) rebuilds them automatically when kernel headers arrive; module-assistant builds module packages with ABI-specific names. The team leans towards DKMS. He advises against building on production machines.
- [26:02] Firmware: most devices run non-free firmware; drivers that bundled it made the kernel non-free, fixed in squeeze. firmware-nonfree (kept by the kernel team but outside Debian main) covers most Wi-Fi cards, some network chips and all AMD Radeon GPUs.
- [27:57] Documentation: manpages-dev for system calls, linux-doc, generated kernel-API man pages, and the Debian Kernel Handbook.
- [35:00] Asked about newer kernels for the stable release, he says the kernel team does not provide them; others provide kernel backports. A related build limit [34:12]: some build machines were too slow to build every ARM and MIPS flavour, which is why custom builds stay common there.
- [29:20] Questions: send patches against stable to the Debian team first; a request to keep old kernels installed after every update (like Red Hat) runs into apt never auto-removing kernels and /boot filling up; Debian machines should run archive kernels; the next release (wheezy) would probably get 3.2; Ksplice (patching without reboot) has no plans.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Use Debian's PREEMPT_RT kernel flavour for the real-time variant, not our own patched kernel | Take (we already do this) | RT kernel variant | Our x86_64-efi-rt board installs linux-image-rt-amd64; the talk shows this flavour is maintained by the kernel team |
| Pin kernels by meta-package plus snapshot date so each image gets a known ABI version | Take | Image build, snapshot pins | Meta-packages move to new ABIs; with snapshot.debian.org pins we get the newest kernel only when we choose (our note) |
| Ship firmware from Debian's firmware-nonfree packages and track their licences | Take (we already do this) | Hardware support, licence tracking | Our versions.lock pins the firmware-nonfree source and a licence list; the talk explains why this firmware sits outside main |
| Build any out-of-tree modules (for example GPU drivers) into .deb packages at image build time, not with DKMS on the box | Adapt | Read-only root, Jetson/NVIDIA, Secure Boot | The talk warns against building on production machines; a read-only, signed root makes on-box DKMS impossible anyway (our note) |
| Rely on RAUC A/B slots, not kept old kernel packages, for kernel rollback | Take | RAUC updates | The audience wish for "never burn bridges" upgrades is what our A/B rollback gives, without filling /boot |
| Use non-Debian kernels only where a board has no Debian flavour (Raspberry Pi, Jetson) | Adapt | arm64 boards | The talk says ARM boards often need their own configs; we already use the Raspberry Pi vendor kernel for Pi 5 (our note) |
| Ksplice-style live patching | Not for us | — | No plans in Debian then; our update model is reboot into the other slot |

## Debian packages, tools and commands named
- linux-2.6 (source; later renamed linux) — Debian's kernel source package — in Debian
- linux-image-<abi>-<flavour>, linux-headers, linux-source, linux-doc, linux-tools, linux-latest-2.6 — kernel binary and meta-packages — in Debian
- linux-libc-dev (userland headers; named by description only, UNCERTAIN) — headers for programs
- perf — performance analysis tool — packaged by the kernel team
- firmware-free, firmware-nonfree — firmware with and without source — free in main; non-free outside main
- linux-base — shared kernel scripts — in Debian
- linux-kbuild-2.6 — kernel build tools — in Debian
- kernel-package (make-kpkg) — older custom kernel packager — in Debian, not kept by the kernel team
- deb-pkg — upstream kernel make target producing .debs
- dkms, module-assistant — out-of-tree module builders — named as Debian options
- initramfs-tools — builds the early boot image — in Debian
- alien — converts RPMs to .debs — mentioned
- manpages-dev, debian-kernel-handbook — documentation packages
- Also named: AUFS, Xen, OpenVZ, VServer, grsecurity, PREEMPT_RT, LXC, Ksplice, kFreeBSD, apt

## Open questions and things to verify
- All versions are 2011 (2.6.32, 3.0, squeeze, wheezy guess 3.2). Today the source is "linux", firmware moved to the non-free-firmware section in Debian 12, and Debian signs its kernels for Secure Boot (our note). Check current Debian 13 package names before copying.
- Does Debian 13 ship an RT flavour for arm64 as well as amd64? The talk says amd64 only then; verify for our arm64 RT plans (our note).
- How do we build NVIDIA/Jetson modules for a read-only, signed root? The talk only covers DKMS and module-assistant (our note).
- Kernel team member names were hard to hear ("Max Atems", "Reince Mudenhoff"); likely Maximilian Attems and Frederik Schüler or similar. UNCERTAIN; omitted from the summary.
- "Dileks" and "Corsac" are IRC names of people asking questions; their proposals (RT for i686, a grsecurity set) are not resolved in the talk.

## One line from the talk
"The kernel is kind of like a shared library."
