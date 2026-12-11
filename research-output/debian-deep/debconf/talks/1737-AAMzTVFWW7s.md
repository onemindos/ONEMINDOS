<!-- SPDX-License-Identifier: Apache-2.0 -->
# QEMU for Debian Developers

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=AAMzTVFWW7s |
| Event and speaker | DebConf9 (2009, per the archive link in the transcript header). Speaker introduces himself as "Aurélien Gernot" (UNCERTAIN, probably a misheard name) |
| Length | 52 min |
| Area | test |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a 2009 QEMU primer; the basics still hold, but the version details are long out of date |

## The answer first
This is a beginner tour of QEMU as a tool for Debian developers, given in 2009. It explains the two modes (full machine and single program), how to run other CPU types, disk and network choices, and a few handy options. Our QEMU boot batteries already use most of this, so it gives background, not new direction.

## What the talk says
- [00:10] QEMU is an open-source machine emulator. "System mode" runs a whole virtual computer as an ordinary user. "User mode" runs one program built for another CPU type on your own system.
- [01:10] Why developers care: you can port and debug on other CPU types without asking an admin, be root, work offline, and test installer, live and upgrade boots without burning discs.
- [02:38] QEMU translates the guest's instructions on the fly and caches the result. It aims for speed, not exact timing, so it is not usable for benchmarking [04:52].
- [08:37] The old kqemu kernel module ran some guest code directly on the host CPU, but it was unmaintained and risky. Hardware virtualization on Intel and AMD CPUs replaced it [09:34] and gives close to native speed [10:41]. KVM began as a fork and was being merged back into QEMU [10:45].
- [11:07] State of each CPU target in 2009: x86 and ARM good; MIPS, PowerPC and 32-bit SPARC usable with limits (small memory, broken graphics); 64-bit SPARC not working.
- [19:54] The speaker built big packages under QEMU and on real machines and got identical results, so it is good for reproducing build bugs. Uploading packages built under pure emulation is not allowed in Debian [21:00].
- [22:10] User-mode demo: running a foreign-CPU program needs a matching root tree of libraries (the -L option); a syscall trace option helps debugging [24:36].
- [31:15] Disk tips: use the -drive syntax, force the image format on servers (auto-detect is a risk), and prefer qcow2. A "snapshot" option throws away all changes on exit, so a good image stays safe [34:47]. Fastest I/O is raw on a partition with write-back caching, at the cost of data loss on a crash.
- [21:16] The speaker saw no real problem with using KVM, unlike pure emulation, to build packages for upload, since instructions run on the host CPU; this was his opinion, not a Debian rule.
- [26:10] Run QEMU as an ordinary user, never root, because it is complex software and may have security holes [26:37]. Auto-detecting an image format can also be a security issue [31:50].
- [50:40] Debian packaging differs from upstream: upstream ships BIOS and firmware as prebuilt binaries, while Debian uses separate firmware packages, so packaging a raw upstream checkout can clash with them.
- [36:05] Network: default user-mode networking needs no root but has no ping or IPv6; tap is fast and complex. You can forward a host port to the guest [37:09]. Direct kernel boot skips the bootloader [38:15]. qemu-nbd mounts images without booting [39:22].

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep QEMU as the base of the T1-T5 boot batteries; use KVM acceleration in CI where the runner allows | Take | QEMU boot batteries, self-hosted runners | The talk's point that real CPU speed makes VM tests practical still holds. |
| Use qemu-user with binfmt to run arm64 programs on x86 for image builds and smoke checks (our note) | Adapt | arm64 images (Pi 5, Jetson), mmdebstrap builds | The user-mode idea from the talk is how cross-architecture images are built and sanity-checked. |
| Use qcow2 snapshot/overlay images so each test starts clean (our note) | Adapt | QEMU test batteries | The talk's snapshot idea keeps one golden image reusable. |
| Run test VMs as an unprivileged user and force the disk image format (our note) | Adapt | QEMU boot batteries, self-hosted runners | The talk warns that QEMU is complex software and that format auto-detect is a risk. |
| Do not copy the version advice or board lists | Not for us | none | All 2009-specific and obsolete. |

## Debian packages, tools and commands named
- qemu (system and user emulation, versions 0.9 to 0.11 in the talk)
- kvm, kqemu (old kernel module, unmaintained)
- qemu-nbd (mount disk images)
- qemu-img formats: raw, qcow, qcow2
- options named: -drive, -snapshot, -enable-kvm, -usb tablet device, -redir (port forward; the transcript hears it as "radial", UNCERTAIN), -kernel and -initrd, -smp, -nographic, VNC output
- vde (virtual networking), tap networking
- Debian Live, Debian Installer (as test targets)

## One line from the talk
"You have to be prepared for something which is slow."
