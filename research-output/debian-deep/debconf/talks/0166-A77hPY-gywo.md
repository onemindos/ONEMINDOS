<!-- SPDX-License-Identifier: Apache-2.0 -->
# Linux live patching in Debian

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=A77hPY-gywo |
| Event and speaker | DebConf24 (from the archive link in the transcript header); two presenters named Santiago and Emmanuel (surnames not stated) |
| Length | 35 min |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — early idea, no service yet; our A/B reboot updates already cover kernel fixes |

## The answer first
Live patching means fixing a running kernel without a reboot. Debian has no such service today. These two developers are at the proof-of-concept stage using kpatch. For OneMind it is background: our boxes update by RAUC with a reboot and rollback, so we do not need it.

## What the talk says
- [00:40] Live patching applies a security fix to a running kernel. Useful for long jobs and servers that must not go down.
- [01:55] Other systems have it: Ubuntu ships patches for high or critical bugs, Red Hat and SUSE have their own kernel-module based systems, and a Gentoo-style service (heard as "Hentube"/eLivePatch, UNCERTAIN) used a client-server design. No community distribution offers it.
- [04:38] kpatch takes an ordinary patch file and builds a kernel module from it. It works by swapping a function through the kernel tracing hook (ftrace). [06:05] kpatch 0.9.1 was freshly uploaded to Debian, with no release-critical bugs.
- [07:10] Limits: no Secure Boot support at first (modules would need signing), probably amd64 only, and patches that change data structures are hard. A human must still review each patch.
- [08:39] Two ways to ship: as .deb packages (reuses mirrors and tools, but kpatch needs full kernel source per kernel) or a client-server service (faster in theory, but all tooling would be new).
- [12:47] Open questions: how long to support each kernel version, how to handle embargoed fixes, and how to run CI (needs real kernel access, not shared runners).
- [15:04] Demo: a "hello world" patch changed the kernel command line text, and a patch for a block-device overflow bug (CVE-2024-36917, number as heard) was loaded live.
- [27:00] Several patches can be stacked: early kernels needed cumulative patches, newer kernels allow atomic replacement, and kpatch has a flag for it. The speakers had not tried it yet.
- [31:54] Secure Boot plan: reuse the new Debian signing service (heard as "Debucene", probably debusine) and adapt it to kernel modules. Not a first priority. A questioner suggested a machine owner key could already work.
- [24:25] A listener warned of false security: only patch bugs with real exploits and say clearly which kernels are covered. [28:05] The module must be built with the same config and compiler as the running kernel.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Do not build live patching (our note) | Not for us | RAUC A/B updates | A reboot into the new slot with health-check rollback is simpler and already planned |
| Watch whether Debian ships a live-patch service | Watch | Kernel security updates | Could help a hub that must stay up (our note), but the talk says module signing for Secure Boot is unsolved, so we would have to sign modules with our own key |
| Note the signing lesson | Watch | Secure Boot, kernel modules | Any extra kernel module we ship must be signed with the owner's key (our note) |

## Debian packages, tools and commands named
- kpatch (version 0.9.1)
- kernel livepatch framework and ftrace
- debusine (signing service idea; UNCERTAIN spelling)
- sysfs entries under /sys/kernel/livepatch
- Debian kernel security updates (about one a month)

## One line from the talk
"we don't want to give more work to the Debian teams"
