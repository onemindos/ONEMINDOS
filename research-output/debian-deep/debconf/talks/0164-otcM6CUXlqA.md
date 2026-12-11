<!-- SPDX-License-Identifier: Apache-2.0 -->
# What's new in eBPF and how you could use it today

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=otcM6CUXlqA |
| Event and speaker | DebConf24 (from the archive link in the transcript header); speaker introduced as "TK Surab" (spelling UNCERTAIN, machine transcript) |
| Length | 33 min |
| Area | sys |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — good plain introduction to eBPF tracing tools we can ship for debugging boxes; no Debian-specific packaging detail |

## The answer first
eBPF lets you run small, checked programs inside the Linux kernel to watch or filter what the machine is doing. For OneMind it is a debugging and observability tool: we can ship ready-made tracing tools on the box image to find slow disks or network problems without building anything. The talk is a general beginner tour, not a Debian packaging talk.

## What the talk says
- [01:10] It starts from tcpdump: packet filtering runs inside the kernel in a tiny virtual machine, so only wanted packets travel up to normal programs. This old form is called classic BPF.
- [02:42] eBPF ("extended" BPF) widened the registers, added more of them, added a just-in-time compiler and a system call for loading programs. Old filters are now translated to eBPF inside the kernel.
- [04:24] How it works: you write a small program, a compiler (LLVM/Clang) turns it into bytecode, a system call loads it, and a "verifier" checks it is memory safe and always ends. Then it attaches to "hooks" (tracing, socket filter, XDP and tc network points).
- [06:12] "Maps" are shared data tables for passing information between the kernel program and normal programs. A newer "ring buffer" fixes ordering problems of the older perf buffer. "Helper functions" are the stable, safe way for these programs to reach kernel data.
- [12:56] Limits: resource use was once capped by rlimits and needed a resource capability; newer kernels count it through cgroups (5.11). He also mentions something about unprivileged access in 6.3, but the transcript is garbled there (UNCERTAIN). The system call dates from kernel 3.18.
- [14:45] Tools: BCC (Python plus C, needs kernel headers on each machine), bpftrace (one-liners, like DTrace), and the newer "compile once, run everywhere" way using BTF (kernel type info) with libbpf, which does not need headers on the target. Libraries also exist for Go and Rust.
- [23:10] XDP is a hook right after the network driver, before the kernel builds its packet buffer, so it is very fast but keeps the normal network stack, unlike DPDK. AF_XDP can pass packets up to user space.
- [16:24] BCC tools are packaged in almost all distributions. [20:43] bpftool can list loaded programs and maps and can generate a kernel type header, so kernel headers may not be needed; BTF must be enabled by a kernel config option (18:13).
- [25:23] In Q and A the speaker says eBPF is not too big for the kernel because it reuses existing tracing machinery, and features can be removed with kernel config for embedded systems.
- [29:40] A real case he read about, not his own: a company found slow file writes by writing its own trace program, and the fix was changing the file system from ext4 to XFS.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Add Debian's BPF tracing tools (bpftrace, BCC tools, bpftool) to a "debug" add-on kit, not the base image (our note: check package names on trixie) | Adapt | Kits, hub/worker debugging | Lets us find slow disk, network and k3s problems on a real box |
| Check our kernels (stock and real-time) are built with BTF type info so "compile once, run everywhere" tools work (our note: Debian kernels normally have it; verify on the RT variant) | Take | Kernel, RT variant, arm64 boards | Avoids needing kernel headers on boxes |
| Keep unprivileged BPF off on boxes (our note: the talk is garbled on this; check the Debian trixie kernel default and set the sysctl explicitly) | Adapt | Hardening | Fewer ways for unapproved code to run in the kernel |
| XDP and fast networking for our mesh | Not for us | WireGuard mesh | Not needed at home-box scale |

## Debian packages, tools and commands named
- tcpdump, wireshark
- bcc (BPF Compiler Collection), bpftrace
- bpftool, libbpf, libbpf-bootstrap
- clang / llvm
- cilium (named as a user of eBPF), seccomp, LSM BPF
- XDP, AF_XDP, DPDK, tc (traffic control)
- BTF, CO-RE ("compile once, run everywhere")
- ext4, xfs

## One line from the talk
"If the existing tool doesn't exist, you can write your own stuff."
