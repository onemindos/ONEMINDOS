<!-- SPDX-License-Identifier: Apache-2.0 -->
# What's new in the Linux kernel (and what's missing in Debian)

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=UR8TBLhjVgg |
| Event and speaker | DebConf22 (from the recording archive name in the transcript header); speaker addressed only as "Ben" at the end, a long-time member of the Debian kernel and LTS teams (surname not stated in the talk) |
| Length | 43 min |
| Area | hw |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — a plain tour of kernel changes since 5.10 that explains our real-time, sandbox, security and boot-entropy choices |

## The answer first
This is a tour of what changed in the Linux kernel between version 5.10 (Debian 11) and 5.18/5.19, and which of those features Debian had not yet switched on. It gives OneMind good background for our real-time kernel variant, our sandboxing of services, and hardening. It is a 2022 snapshot, so check each item against the kernel in Debian 13 (our note).

## What the talk says
- [01:07] Linux makes about five big releases a year, with weekly fixes for each long-term branch. New features often need new user-space tools before they help anyone.
- [04:31] io_uring (a fast way to do disk and network work in bulk) gained more operations. It now respects security policy and audit, and more programs in Debian use it (MariaDB with RocksDB, plocate, QEMU, Samba).
- [05:57] eBPF (small programs loaded into the kernel for monitoring) got many additions, but it is now off by default for ordinary users because it caused many security bugs. Signed BPF programs are not yet used in Debian.
- [08:52] Sandboxing: seccomp filters got faster with no code change, because the kernel remembers system calls that are always allowed. Landlock is a newer sandbox that limits what files a process may touch.
- [11:51] ID-mapped mounts (kernel 5.12) let many containers in separate user spaces share one read-only root file system. systemd uses them; container runtimes were still catching up.
- [14:29] Preemption: Debian ships one compromise setting, but since 5.12 it can be chosen at boot on x86. Real-time preemption is separate and not part of that choice.
- [17:06] Core scheduling lets you stop threads from different trust levels, or real-time threads, from sharing one CPU core. Container tools offer it; QEMU and libvirt did not yet.
- [20:01] The PREEMPT_RT real-time patch set shrank from about 16,000 lines (5.10) to under 4,000 (5.18) as most of it went upstream. New tracing tools measure delays; an "rtla" package was planned.
- [22:20] An in-kernel SMB file server (ksmbd) exists but has no Active Directory support [22:58]; file system error reports exist but only ext4 supports them [23:18].
- [26:19] A fix for slow write-back under congestion landed in 5.16 and will not be back-ported to older stable kernels, so moving to a newer kernel may speed up disk writes.
- [28:01] Random-number seeding at boot improved: firmware or bootloader random data, CPU random instructions and a timing-jitter source now feed the pool by default, so early-boot randomness is better; these were back-ported to maintained stable branches.
- [31:10] Hardening: stack-offset randomisation exists but is off by default [32:16]; control-flow integrity is not enabled in Debian (needs Clang, or limited Intel CET) [35:04].
- [35:47] Debian added config for new ARM64, RISC-V and MIPS platforms, a quick kernel build profile for CI on Salsa, and made perf a normal package [37:08].

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Use systemd service sandboxing (seccomp filters) for our daemons, but measure speed on syscall-heavy services | Adapt | Go daemon, gateway, k3s services | The kernel now speeds up filters; an audience member said locking down every service slowed a syscall-heavy one badly |
| Keep unprivileged eBPF off and use core scheduling or isolation for real-time and mixed-trust workloads | Take | Real-time kernel variant, k3s | Reduces side-channel and escape risk; real-time threads should not share a core |
| Check preempt-dynamic boot options per role: server-like hub versus desktop-like kiosk | Watch | Boot (GRUB command line), roles hub/leaf | The talk says the boot-time choice avoids two kernel builds; setting it per role is our note |
| Record kernel version per image in the SBOM and re-check this feature list against Debian 13's kernel | Adapt | SBOM, CVE gate | Many items here were "not yet enabled in Debian" in 2022 and may have changed |

## Debian packages, tools and commands named
- linux (kernel packages), linux-perf, rtla
- ksmbd-tools, samba
- libbpf, libseccomp, bubblewrap
- systemd (portable services, service sandboxing)
- containerd, lxc, qemu, libvirt
- plocate, mariadb
- Landlock, io_uring, eBPF, seccomp, PREEMPT_RT
- Salsa CI (build profile for the kernel)

## One line from the talk
"The kernel really shouldn't let threads run in different security contexts share a core."
