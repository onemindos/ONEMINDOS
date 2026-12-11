<!-- SPDX-License-Identifier: Apache-2.0 -->
# What's new in the Linux kernel (and what's missing in Debian)

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=-mHpoKXDA20 |
| Event and speaker | DebConf22 (from the talk's archive link). Speaker: Ben (as the audience addresses him), a member of the Debian kernel team and the LTS team, involved in Debian since about 2003. |
| Length | 43 minutes |
| Area | hw |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — a good tour of kernel features between Linux 5.10 and 5.18; several touch our real-time variant, sandboxing and boot-time choices, but it is from 2022 |

## The answer first

A Debian kernel maintainer lists the kernel features added since Linux 5.10 (the Debian 11 kernel) and says which ones Debian does not yet use. The themes: faster and safer sandboxing (seccomp, Landlock), container helpers (ID-mapped mounts), choosing the preemption model at boot, the real-time patch set now mostly upstream, a stronger random number generator, and hardening options that are built in but switched off.

For OneMind the most useful thing to act on: we ship a real-time kernel variant, and the talk names rtla, the kernel's own tool for measuring real-time delays. We should add it to our real-time testing. We could also choose a preemption mode per role with the `preempt=` boot setting.

## What the talk says

- [00:10] The speaker has worked on the Linux kernel for Debian and at his job since about 2008. He does much of Debian's kernel packaging and backports fixes to older releases.
- [01:07] Linux has about five feature releases a year, roughly every 9 to 10 weeks, and stable updates about weekly. New features are often unfinished at first and usually need matching user-space tools before anyone can use them.
- [02:45] RISC-V (an open CPU design) gained KVM virtualisation, performance counters for the perf tool, tracing (kprobes, uprobes, ftrace), kexec (jump straight into another kernel), transparent huge pages and virtually mapped stacks (a stack overflow crashes cleanly instead of corrupting memory).
- [04:31] io_uring (the newer fast way to do input/output without waiting): it now covers almost all operations, its worker threads run in the calling process (faster and safer), and it respects audit and security modules. MariaDB, plocate, QEMU and Samba use it.
- [05:57] eBPF (small programs loaded into the kernel to watch or steer it) gained module type info, timers, bloom filters and kernel-side "compile once, run everywhere". This lays groundwork for signed BPF programs, which Debian does not do yet. Because eBPF caused many security holes, it is now off by default for normal users; you need root-like CAP_SYS_ADMIN or CAP_BPF.
- [08:47] seccomp (a filter that limits which system calls a program may make, used by Docker, systemd services, bubblewrap, Firefox and Flatpak) got faster. The kernel now learns which calls a filter always allows and skips the filter for those, with no change needed in programs.
- [10:45] Landlock: a newer security module that lets any process restrict its own file access, like FreeBSD Capsicum or OpenBSD pledge/unveil. At the time it covered file system operations only; network rules might come later.
- [11:51] ID-mapped mounts (Linux 5.12): an extra user-ID translation on a mount, so several containers with different user namespaces can share one root file system, even read-only. Supported by most block file systems and overlayfs. systemd uses it for portable services and home directories; containerd (used by Docker and Kubernetes) did not yet, with a merge request open.
- [14:15] Preemption models (how readily the kernel pauses work to run something more urgent): a trade-off between throughput (servers) and low delay (desktops). Debian built the middle option. Since 5.12, PREEMPT_DYNAMIC lets you choose the model at boot time on x86. He wonders whether the installer should set it per use case. This does not include full real-time.
- [16:56] Core scheduling: hyper-threading lets two threads share one CPU core, which leaks information between them through timing and makes timing unpredictable. User space can now say which threads may share a core. He says the kernel should never put a real-time thread on a core with another thread, but does by default today. containerd and LXC offer this as an option, off by default; QEMU and libvirt did not use it yet.
- [19:58] PREEMPT_RT (the real-time patch set, important for industrial and safety uses and for audio and video): most of it has gone upstream. The patch shrank from about 16,000 changed lines for 5.10 to under 4,000 for 5.18. New tracers measure kernel interruptions (osnoise) and timer delay (timerlat). Their front-end tool, rtla, was to get a new Debian package from the 5.19 upload.
- [22:20] ksmbd: a Windows file-sharing (SMB) server inside the kernel, expected to be faster than Samba in general, with a few extra features but no Active Directory integration. Managed by ksmbd-tools, already packaged in Debian.
- [23:13] File system health reports through fanotify: the kernel can now report corruption or I/O errors. Only ext4 supports it, and nothing in Debian listened for it yet; he suggests udisks, systemd or monitoring tools should.
- [24:26] Internal changes: memory "folios" (a clearer way to handle groups of memory pages, fewer bugs), and a rewrite of write throttling in 5.16 that stops programs waiting too long when storage is slow. That fix will not be backported.
- [28:01] Random numbers: more standard cryptography in the generator; less reliance on Intel's RDRAND after a microcode fix made it slower; firmware and CPU sources are mixed in by default; a jitter-based source gathers entropy at boot, so /dev/urandom is secure from the start on most systems. These changes were backported to stable branches.
- [31:10] Hardening: random kernel stack offset per system call (built in, off by default, needs a kernel parameter); stricter bounds checks on memory copy functions; vmap stacks on more architectures; early control-flow integrity, not enabled in Debian (needs Clang on arm64 or Intel CET on x86).
- [35:40] Debian packaging: new boards and chips enabled (Hyper-V on arm64, Snapdragon 845, new RISC-V chips), a generic MIPS flavour, linux-perf is now a normal package that works with any running kernel, and the kernel now has CI on Salsa with a quick build profile (about 10 minutes on a fast machine).
- [41:05] Questions (earlier ones cover a Qualcomm phone board and disk speed for Debian's CI): an audience member says strict system-call filters on every service slowed a busy service noticeably, so the seccomp speed-up is welcome; libbpf and libseccomp also need updates.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Add rtla (osnoise, timerlat) measurements to the real-time variant's tests | Take | Real-time kernel variant (linux-image-rt-amd64), hardware lab | The kernel's own latency tools; gives the RT image a measured pass or fail instead of a guess. |
| Choose preemption per role with the `preempt=` boot setting (none for hub servers, full for desktop and kiosk) | Watch | Boot (GRUB command line), roles | Cheap, Debian-native knob from the talk; measure before changing the default. (our note) |
| Keep systemd `SystemCallFilter` on our services | Take (we already do this) | Gateway, daemons (systemd units) | Our service units already set SystemCallFilter (our note, checked in the repo). The talk says the kernel now skips the filter for always-allowed calls, so most sandboxed programs get faster; the audience member still saw big slowdowns on call-heavy services, so measure ours. |
| Test Landlock for the capability gateway's file access | Watch | Capability gateway | Lets a process restrict itself on top of systemd sandboxing; check what trixie's kernel supports. (our note) |
| Consider `randomize_kstack_offset=on` on the hardened profile | Watch | Boot, security baseline | Built-in hardening that is off by default because of a small speed cost. (our note) |
| Check ID-mapped mount support in k3s/containerd before relying on it for shared read-only app layers | Watch | k3s, Market apps | In 2022 containerd did not use it yet. |
| Listen for file system error events (fanotify) in the health check | Watch | Go daemon, health-checked rollback | Early warning of disk corruption; only ext4 reported it then. (our note) |

## Debian packages, tools and commands named

- linux (Debian kernel packages, 5.10 in bullseye, 5.18 and 5.19 mentioned) — the kernel.
- KVM, kexec, perf / linux-perf — virtualisation, fast reboot into a kernel, performance tool; linux-perf said to be a regular package.
- io_uring users: MariaDB (RocksDB backend), plocate, QEMU, Samba — said to be in Debian.
- eBPF, BTF, libbpf — kernel programs and their user-space library.
- seccomp, libseccomp, bubblewrap, Docker, Flatpak, Firefox, systemd — sandboxing users.
- Landlock — self-restricting security module.
- ID-mapped mounts, overlayfs, containerd, LXC — container features.
- PREEMPT_DYNAMIC, PREEMPT_RT — preemption options.
- rtla (osnoise, timerlat) — real-time latency tool; new Debian package planned with the 5.19 upload.
- ksmbd, ksmbd-tools — in-kernel SMB server; tools said to be in Debian.
- fanotify, udisks, Prometheus, Munin — file system error reporting and possible listeners.
- QEMU, libvirt — virtual machines.
- Clang, GCC, Intel CET — compilers and CPU feature for control-flow integrity.
- Salsa CI — Debian's GitLab CI, now building the kernel.

## Open questions and things to verify

- The talk is from 2022, based on Linux 5.10 to 5.19. Debian 13 ships a much newer kernel; check what changed since, especially Landlock network rules and full PREEMPT_RT upstream. (our note)
- Whether the rtla package is in trixie, and under which name, is not confirmed by the talk. (our note)
- Whether containerd (and so k3s) now uses ID-mapped mounts is not stated.
- "Selsa" in the transcript is Salsa; "Damien kernel team" is the Debian kernel team. The speaker's full name is not stated; "Ben" is how the audience addresses him (likely Ben Hutchings, UNCERTAIN).
- The exact kernel parameter name for stack randomisation is not said in the talk (our note: `randomize_kstack_offset`).

## One line from the talk

"Maybe the installer should be setting this on the kernel command line now?"
