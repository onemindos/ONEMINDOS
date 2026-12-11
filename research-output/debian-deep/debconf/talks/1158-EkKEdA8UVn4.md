<!-- SPDX-License-Identifier: Apache-2.0 -->
# What's new in the Linux kernel

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=EkKEdA8UVn4 |
| Event and speaker | DebConf18 (2018); Ben Hutchings, Debian kernel team (named in the intro) |
| Length | 41 min |
| Area | hw |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — good background on kernel risks and 32-bit time, but dated (Linux 4.14 to 4.18) |

## The answer first
This is the yearly Debian kernel update for Linux 4.15 to 4.18. Most of it is old news now. Three lessons still hold for us: the CPU leak bugs (Spectre/Meltdown) need kernel plus microcode updates, user namespaces are off by default for ordinary users in Debian for safety, and the kernel team had set up real-time ARM builds but could not produce them yet because no matching real-time patch set existed.

## What the talk says
- [01:28] Linux ships a release about five times a year, with weekly bug-fix updates. Some features arrive half-done and need Debian-side changes later.
- [02:50] Follow-ups from last year: the "schedutil" CPU speed governor is still not the Debian default. Tools for very large shingled (SMR) disks were still unpackaged. The new block layer (the code between disks and drivers) became the default for SCSI disks in Debian (around 4.16 or 4.17); MD RAID was the last big driver not yet moved.
- [05:33] The ARM Mali GPU kernel driver is open, but its user-space part is proprietary, so it is only packaged in Debian's contrib section.
- [06:30] RISC-V (an open instruction set) got basic Linux support in 4.15. Debian only looks at the 64-bit version.
- [08:20] Hardening: timer structures and user-copy range checks were tightened so a memory bug is harder to turn into a takeover.
- [12:00] Long section on Meltdown and Spectre. The CPU guesses ahead and leaves traces in its caches. Fixes are kernel changes (including page table isolation on amd64 and arm64, which hides kernel memory from programs) plus CPU microcode; the extra x86 mitigations that need new microcode are only available if the non-free archive section is enabled (or through a vendor BIOS update). Costs: slower system calls. The Meltdown-type fix has no equivalent for 32-bit x86 (i386).
- [21:50] The year 2038 problem: 32-bit time runs out. Kernel work is mostly done, but the C library was not ready, and he expected it not to make Buster. He wonders whether dpkg should turn on large-file and 64-bit-time build flags by default early in a release.
- [26:20] User namespaces (lets a normal user act as root inside a private sandbox) exist but are disabled for ordinary users in Debian, because they exposed many security bugs. FUSE (file systems run as normal programs) may become a safer way to mount untrusted disks.
- [29:50] SATA link power saving was turned on in Debian kernel 4.17 and caused some boot hangs.
- [32:19] Packaging changes: a template source package for the signing service (signed kernels for Secure Boot), a more flexible way to pick which binary packages are built (asked for by derivatives), kernel config files moved into separate binary packages, Python 2 removed from the build, ARM hf and arm64 real-time packages configured but not yet built (no real-time patch set for 4.18), and repos moved to Salsa (Debian's GitLab), where he prefers merge requests.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep intel-microcode / amd64-microcode in the image and check mitigations at boot | Adapt | Image build, old x86 PCs | Mitigations need microcode from non-free (our note: Debian 13 ships it in non-free-firmware; the boot check is also our note) |
| Keep user namespaces off for plain users, enable only where k3s needs it | Watch | k3s, hardening | The talk shows why Debian defaults to off (our note: check what rootless containers need) |
| Expect real-time kernel packages to lag the main kernel; plan for arm64 | Watch | Real-time variant, Pi 5/Jetson | Talk says RT packages were configured for ARM but waited on the upstream patch set |
| Ignore the 2038 and 32-bit details | Not for us | Image | We target 64-bit only (our note) |

## Debian packages, tools and commands named
- linux (kernel source and binary packages), linux-source
- dmzoned / dm-zoned tools (unpackaged then)
- glibc, dpkg-buildflags (large file and 64-bit time flags)
- intel/amd microcode (non-free)
- asciidoc and asciidoctor (perf docs build), Salsa (git hosting)

## One line from the talk
"Sometimes when features appear in the kernel, they aren't quite ready."
