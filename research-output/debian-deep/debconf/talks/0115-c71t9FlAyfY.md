<!-- SPDX-License-Identifier: Apache-2.0 -->
# Linux live patching in Debian

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=c71t9FlAyfY |
| Event and speaker | DebConf24 (named in the archive header); speakers Santiago and Emmanuel (first names only, as said in the talk) |
| Length | 34 min |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — early idea, no product yet; useful only to know the option exists and how hard it is |

## The answer first
Live patching means fixing a running kernel without a reboot. Debian has no such service today. The speakers only have a proof of concept using kpatch, and the design is unfinished. For OneMind, our A/B update with rollback already covers kernel fixes, so this is background, not a task.

## What the talk says
- [00:43] Live patching applies a security fix to the running kernel so the machine need not reboot. Useful for long computations or services that must not go down.
- [01:55] Ubuntu, Red Hat and SUSE already offer it, and a Gentoo project (spoken as "Hentube", UNCERTAIN) was working on a client-server service that looks idle lately. The speakers say no community distribution does, and that the task is hard. Ubuntu tests patches on its own servers and pushes a notice to users.
- [04:38] kpatch turns an ordinary patch file into a loadable kernel module. This is far easier than writing the module by hand with the kernel's own livepatch samples [17:03]. kpatch 0.9.1 was freshly uploaded to Debian and had no release-critical bugs [06:03].
- [05:19] The trick: the compiler leaves a no-op at the start of each function (used by ftrace, the kernel tracer). Live patching swaps that to call the new function.
- [07:10] Limits: no Secure Boot at first (modules would need signing; they hope the Debian signing service in development can do it later); only one 64-bit architecture at first (amd64 is the likely reading; the transcript is garbled); hard when a patch changes data layouts or driver start-up code. A human must still check every patch [08:18].
- [08:39] Two ways to ship: as .deb packages (reuses Debian mirrors and tools, but kpatch needs the full kernel source for each kernel, which is heavy) or a client-server build service (new infra, unclear benefit).
- [12:53] Open questions: how long to support each kernel version (security updates come about monthly), embargoed fixes, CI on non-shared runners, which CVEs to cover.
- [24:25] An audience member warned of false security: only cover CVEs that are actively exploited, state the rules clearly, and skip very old kernels.
- [24:08] The speaker's understanding is that kpatch does not support arm64, so the first version would not help Raspberry Pi 5 or Jetson style boards.
- [27:30] Several live patches can be applied one after another; patches used to have to be cumulative, and newer kernels also allow atomic replacement (kpatch has a flag for it). The speakers had not tried it yet.
- [28:19] A patch module must be built with the same compiler and kernel config as the running kernel; Debian's kernel config files are available for this. A bug in how kpatch recognises Debian's kernel version string was admitted [30:20].

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Rely on RAUC A/B kernel updates and reboot in a quiet window | Not for us | Update system, kernel | (our note) Our boxes can reboot and roll back; live patching has no Debian service yet, needs signed modules under Secure Boot, and kpatch lacks arm64 per the speaker |
| Track whether Debian ships a live-patch service | Watch | Update system, Secure Boot | If it appears it could help a hub that must stay up; module signing with owner keys would be a work item (our note) |

## Debian packages, tools and commands named
- kpatch (version 0.9.1 uploaded)
- Linux livepatch framework in the mainline kernel (files under sys/kernel/livepatch)
- ftrace (kernel function tracer)
- Debusine (named as the possible module-signing service; spelling UNCERTAIN)
- GCC version must match the kernel build; Debian kernel config files used for this

## One line from the talk
"We don't want to reboot the system in that case."
