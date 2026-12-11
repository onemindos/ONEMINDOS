<!-- SPDX-License-Identifier: Apache-2.0 -->
# What's new in the Linux kernel (and what's missing in Debian)

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=gfwyM1k2Ego |
| Event and speaker | DebConf22 (from the archive link). The speaker is addressed as "Ben"; he says he is on the Debian kernel team and the LTS team. Full name not stated in the talk. |
| Length | 40 min |
| Area | hw |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — good map of kernel features between 5.10 and about 5.19; a few are knobs we can set, most are background |

## The answer first
This is a tour of kernel features added after Linux 5.10 (the Debian 11 kernel), and which ones Debian did not yet use in 2022.
For OneMind the useful parts are: choosing the preemption model at boot (`preempt=`), the stack-randomising boot option we already set, faster seccomp sandboxing, ID-mapped mounts for containers, and the new real-time measuring tool `rtla`.
The single most useful thing: for our real-time variant and our kiosk/desktop boxes, test `preempt=full` against the default and measure with `rtla`. Pick per role, and write the choice down.

## What the talk says
- [01:07] Linux ships about five feature releases a year. Many features need user-space tools or distro changes before anyone benefits. The talk covers changes since 5.10, the Bullseye kernel.
- [02:54] RISC-V got catch-up features: KVM virtualisation, performance counters, tracing, kexec (boot a new kernel without the boot loader), huge pages and virtually mapped stacks.
- [04:31] io_uring (the new fast async I/O interface) now covers almost every I/O type. Its worker threads run inside the calling process, and it now obeys audit and security modules, so it is no longer a way around a sandbox. MariaDB, plocate, QEMU and Samba use it.
- [05:57] eBPF (small programs loaded into the kernel to watch or steer it) gained BTF type info for modules, timers, bloom-filter maps and kernel-side "compile once, run everywhere". This lays the base for signed BPF programs, not done in Debian. Unprivileged eBPF is now off by default because it caused many security bugs.
- [08:47] seccomp (a per-process list of allowed system calls, used by systemd, Docker, bubblewrap) got a speed-up: the kernel works out which calls a filter always allows and skips the filter for them. No user-space change is needed.
- [10:45] Landlock is a new sandbox where any process can limit its own file access, like OpenBSD's pledge/unveil. In 2022 it covered only file-system operations.
- [11:51] ID-mapped mounts (5.12) add a user-ID translation layer on a mount. Containers in separate user namespaces can then share one read-only root. Most block file systems and overlayfs support it. systemd uses it for portable services and homes; containerd did not yet.
- [14:15] Preemption (when the kernel may pause a task for a more urgent one) trades throughput against latency. Debian builds the middle option. Since 5.12 PREEMPT_DYNAMIC lets you choose the model at boot on x86. The speaker wonders if the installer should set it per use (server vs desktop).
- [16:56] Core scheduling lets user space say which threads may share a hyper-threaded core. This closes a timing side channel and helps real-time work. containerd and LXC offer it as an option; QEMU and libvirt did not yet.
- [19:58] The PREEMPT_RT patch set shrank from about 16,000 changed lines (5.10) to under 4,000 (5.18), because most of it went upstream. New tracers osnoise and timerlat measure interruptions and timer delay. Their front end, `rtla`, would become a new Debian package from 5.19.
- [22:20] ksmbd is an in-kernel SMB file server, managed with ksmbd-tools (already packaged). No Active Directory support, so Samba is still needed for that.
- [23:13] A file-system health reporting API came to fanotify. Only ext4 supported it, and no Debian program listened yet; he suggests udisks, systemd or monitoring tools should.
- [24:26] Internal changes: memory folios (clearer handling of multi-page blocks, fewer bugs) and a rewritten write-back throttling in 5.16 that stops writers waiting too long on slow disks. Not backported.
- [28:01] The random number generator now uses modern crypto to mix sources. It takes seeds from boot loader/UEFI and CPU instructions by default, has a jitter-based fallback, and uses arm64 firmware RNGs. So random numbers are good right from boot on most systems. Backported to stable branches.
- [31:10] Hardening: random kernel stack offset per system call (off by default, needs a boot parameter); stricter fortify bounds checks on memcpy; vmap stack on more arches. Control-flow integrity exists for arm64 only with Clang, and Debian builds with GCC, so it was not enabled. Intel CET was also not enabled.
- [35:40] Packaging: new SoC configs (arm64 Hyper-V, Snapdragon 845, some RISC-V), a generic MIPS flavour, linux-perf as a normal package, and CI on Salsa using a quick build profile.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep `randomize_kstack_offset=on` on the kernel command line | Take (we already do this) | Boot / GRUB and UKI command line | The talk says it is off by default and needs the parameter; our grub and UKI configs already set it. |
| Test `preempt=full` (kiosk, desktop) vs default (hub) and record a per-role choice | Adapt | Kernel command line per role | PREEMPT_DYNAMIC makes this a boot choice, no rebuild. (our note) Debian 13 kernels have it on x86. |
| Ship `rtla` in the real-time variant and use osnoise/timerlat as a latency test | Take | RT kernel variant, test batteries | Gives a number for "is this box real-time enough", and it comes from the kernel tree. (our note) check the Debian package name in trixie. |
| Keep tight systemd `SystemCallFilter=` on our services | Take (we already do this) | Go daemon, gateway, system units | The seccomp bitmap fast path removes most of the speed cost of filtering. |
| Consider Landlock self-sandboxing for the capability gateway and daemon | Watch | Capability gateway, Go daemon | Lets a process lock its own file access. (our note) newer kernels add network rules too. |
| Enable core scheduling for untrusted Market apps or VMs if k3s/containerd exposes it | Watch | k3s / containerd | Closes SMT side channels between tenants; off by default. |
| Do not rely on unprivileged eBPF | Take | Security baseline | Debian disables it by default; our apps should not need it. |

## Debian packages, tools and commands named
- linux (Debian kernel packages) — the kernel; the talk is about it.
- rtla — real-time latency analysis front end for osnoise/timerlat — the talk says a new Debian package was being added for 5.19.
- linux-perf — kernel performance tool — the talk says it is now a regular package, not a meta package.
- ksmbd-tools — user-space tools for the in-kernel SMB server — the talk says it is already in Debian.
- samba — user-space SMB server — in Debian, mentioned as using io_uring.
- mariadb (RocksDB backend), plocate, qemu — named as io_uring users in Debian.
- systemd — uses seccomp and ID-mapped mounts (portable services, homed).
- bubblewrap, flatpak, firefox, docker, containerd, lxc, libvirt — named as sandbox or container users; Debian status not stated except general use.
- libbpf, libseccomp — user-space halves of eBPF and seccomp; an audience member says they need updates.
- udisks — named as a possible listener for file-system health events.
- clang, gcc — compilers; Debian builds the kernel with GCC.
- Salsa CI — Debian GitLab CI, used with a quick build profile.

## Open questions and things to verify
- The talk is from 2022 (kernel around 5.18/5.19). Debian 13 ships a much newer kernel; check which "missing" items are now done (for example signed BPF, CFI, Landlock network rules).
- Whether PREEMPT_DYNAMIC is enabled on arm64 Debian kernels (the talk says only x86 by default then). Matters for Pi 5 and Jetson.
- Whether the `rtla` package exists in trixie and under which name (our note: verify).
- Whether k3s's bundled containerd now supports ID-mapped mounts and core scheduling.
- "Damien kernel team" is a mishearing of Debian kernel team; "XT4" is ext4; "sitcom/setcomp" is seccomp. UNCERTAIN: the exact SoC names (Marvell MMP2/3) as heard.
- The file-system health API: did systemd or udisks start listening since 2022?

## One line from the talk
"eBPF is now basically disabled by default for unprivileged users."
