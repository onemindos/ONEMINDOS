<!-- SPDX-License-Identifier: Apache-2.0 -->
# What's new in the Linux kernel (and what's missing in Debian)

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=7GBnPiHE71A |
| Event and speaker | DebConf22 (from the archive link in the transcript header). The host thanks "Ben" at the end; the speaker says he is on the Debian kernel team and the LTS team and has worked on Debian since about 2003 (surname not stated in the talk) |
| Length | 42 minutes |
| Area | hw |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — good background on kernel features between 5.10 and 5.18 that touch our boxes (preemption choice, real-time, sandboxing, entropy at boot, hardening); a few small settings to check |

## The answer first

A Debian kernel maintainer walks through kernel features added after Linux 5.10 (the Debian 11 kernel) and says which ones Debian does not use yet. The parts that matter for us: the kernel can now pick its preemption style at boot (throughput for servers, low latency for desktops), most of the real-time patch set is now in the main kernel, sandboxing (seccomp, Landlock) got faster and broader, and early-boot randomness is now strong.

The single most useful thing: decide per box role whether to set the `preempt=` boot option (for example lower latency for the kiosk/desktop leaf, throughput for the hub), and keep the `rtla` latency tool in our real-time board's test kit.

## What the talk says

- [00:12] The speaker has done Debian kernel work since about 2008, packaging the kernel and backporting fixes for stable and LTS releases.
- [01:07] Linux has about five feature releases a year (a 9-10 week rhythm) plus roughly weekly stable updates. New features are often incomplete at first and many need user-space tools or distribution changes before anyone benefits.
- [02:37] Scope: changes since Linux 5.10, the Bullseye (Debian 11) kernel. RISC-V gained KVM virtualisation, performance counters, tracing, kexec (booting a new kernel without the bootloader), huge pages and virtually mapped stacks (stack overflow crashes cleanly instead of corrupting memory).
- [04:31] io_uring (the newer fast way to do asynchronous disk and network I/O) covers almost all operations now; its worker threads run in the calling process, which is faster and safer, and it now obeys audit and security modules. MariaDB, plocate, QEMU and Samba use it.
- [05:57] eBPF (small programs loaded into the kernel to monitor or control it) gained module type info, timers, bloom filters and in-kernel "compile once, run everywhere", the base for signed BPF programs, which Debian has not done. Because of many security bugs, eBPF is now off by default for unprivileged users unless they hold CAP_BPF or CAP_SYS_ADMIN.
- [08:47] seccomp (system call filters used by Docker, systemd services, bubblewrap, Firefox, Flatpak) is faster: the kernel works out which calls a filter always allows and skips running the filter for those. No user-space change needed.
- [10:45] Landlock is a new security module that lets any process restrict its own file access, similar to OpenBSD's pledge/unveil. File system only for now; network may come later.
- [11:51] ID-mapped mounts (5.12) add a user-ID translation layer per mount, so several containers with different user namespaces can share one root file system, even read-only. Supported in most block file systems and overlayfs; systemd uses it for portable services and home directories; containerd (Docker, Kubernetes) did not yet, with a merge request open.
- [14:15] Preemption (letting the kernel interrupt a running task) trades throughput against latency. Debian builds one middle setting. Since 5.12, PREEMPT_DYNAMIC lets you choose the model at boot on x86. He wonders if the installer should set it per use (server vs desktop). Real-time preemption is not part of this choice.
- [16:56] Core scheduling: hyper-threading lets two threads share one core, which leaks information between them and makes timing unpredictable. User space can now say which threads may share a core. containerd and LXC offer it as an option; QEMU and libvirt did not yet.
- [19:58] PREEMPT_RT (the real-time patch set, for industrial and safety work and media) is mostly upstream now: its patch shrank from about 16,000 changed lines (5.10) to under 4,000 (5.18). New tracers osnoise and timerlat measure interruptions and timer delay; the front-end tool rtla would get its own Debian package from 5.19.
- [22:20] ksmbd is an in-kernel Windows file-sharing (SMB) server, faster than Samba but without Active Directory integration; ksmbd-tools is packaged in Debian.
- [23:13] fanotify can now report file system errors such as corruption, but only ext4 supports it and nothing in Debian listens yet; he suggests udisks, systemd or monitoring tools should.
- [24:26] Internal changes: memory "folios" remove a class of page bugs and improve speed; a 5.16 rewrite fixes write throttling that made tasks wait too long on slow storage (not backported).
- [28:01] The random number generator now uses modern crypto, relies less on the slowed Intel RDRAND, takes seed randomness from the bootloader or UEFI firmware and arm64 firmware, and uses a timing-jitter source at boot, so even /dev/urandom is strong right from the start. These were backported to stable branches.
- [31:10] Hardening: per-syscall kernel stack offset randomisation exists but needs a boot parameter; stricter bounds checks on memcpy-family calls; virtually mapped stacks on more architectures. Control flow integrity (blocking return/jump hijacks) needs Clang on arm64 or Intel CET on x86; Debian builds with GCC and has not enabled either.
- [35:40] Packaging: new arm64, RISC-V and x86 platforms enabled; a generic MIPS flavour; linux-perf is now a normal package usable with any kernel; kernel CI on Salsa with a quick build profile (about 10 minutes on a fast machine) and lintian/blhc warnings fixed.
- [38:13] Q&A: a question on Snapdragon 845 phones (he does not know); one on whether the write-throttling fix could help ci.debian.net disk load (worth trying); a listener reports seccomp locking-down of every service hurt throughput, so the speed-up is welcome.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Choose `preempt=` per role on the kernel command line (for example `full` for desktop/kiosk leaf, default or `none` for hub/worker) and measure | Adapt | Boot (UKI/GRUB command line), roles | Same Debian kernel, tuned per box without a second build; follows Debian native first |
| Ship rtla and run osnoise/timerlat checks on the real-time board variant | Take | Real-time kernel variant, hardware lab | Debian-native way to prove real-time latency; we have an RT board but no latency gate (our note) |
| Keep `randomize_kstack_offset=on` | Take | Kernel command line | We already do this in our hardening switches |
| Lock down our own systemd services with seccomp and file sandboxing (SystemCallFilter, ProtectSystem and similar) | Take | Go daemon, capability gateway services | The seccomp cost is now small, so there is less reason not to sandbox (our note) |
| Watch containerd ID-mapped mount support for k3s pods | Watch | k3s, Market apps | Would let app containers run with remapped users on a shared read-only base (our note: check current status) |
| Rely on UEFI and jitter entropy at early boot; do not add extra entropy daemons | Take | Boot, TPM/LUKS unlock | The kernel now has strong randomness from the start (our note: confirm on old x86 PCs) |
| Listen for ext4 error reports (fanotify) in our health checks | Watch | Health gate, monitoring | Nothing in Debian uses it yet; could warn owners of disk corruption early |
| ksmbd for file sharing | Not for us | Files | No clear need now; Samba is the safer default if we ever share to Windows (our note) |

## Debian packages, tools and commands named

- linux (Debian kernel packages) — the kernel; Debian builds one shared configuration
- rtla — real-time latency analysis tool; he planned a new Debian binary package from 5.19
- linux-perf / perf — performance tool; now a regular package
- ksmbd-tools — manages the in-kernel SMB server; already in Debian
- Samba — user-space Windows file sharing
- io_uring users named: MariaDB (RocksDB backend), plocate, QEMU, Samba
- libbpf — user-space half of eBPF (named in Q&A); libseccomp also mentioned
- bubblewrap, Flatpak, Firefox, Docker, systemd — seccomp users named
- containerd, LXC, Kubernetes — container tools; ID-mapped mount and core scheduling status discussed
- QEMU, libvirt — virtual machine tools; core scheduling not used yet
- udisks, Prometheus, Munin — suggested listeners for file system error reports (Munin heard as "Muni", UNCERTAIN)
- Clang, GCC — compilers; Debian builds the kernel with GCC
- Salsa CI, blhc, lintian — kernel packaging CI and checks

## Open questions and things to verify

- The talk is from 2022 (5.10 to 5.18 era). Debian 13 ships a much newer kernel; check which features (PREEMPT_RT in mainline, Landlock network rules, containerd ID-mapped mounts) have landed since (our note).
- Is PREEMPT_DYNAMIC enabled in the Debian 13 arm64 kernel, or only x86? The talk says x86 by default (our note: verify for Pi 5 and Jetson).
- Does Debian 13 now ship rtla as its own package? The talk only says it was committed for 5.19.
- Would `preempt=full` cost measurable throughput for k3s on old PCs? Needs a lab test (our note).
- Speaker identity: only "Ben" is heard; the surname is not stated (UNCERTAIN).

## One line from the talk

"Maybe the installer should be setting this on the kernel command line now?"
