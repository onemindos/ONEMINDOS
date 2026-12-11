<!-- SPDX-License-Identifier: Apache-2.0 -->
# An intro to Guarded Control Stack and its current status

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=VSXljcPDMic |
| Event and speaker | MiniDebConf Cambridge (named in the archive header); Steve, from the Arm distributions team (surname misheard in the captions, UNCERTAIN) |
| Length | 29 min |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — arm64 hardening that arrives by itself with the toolchain; no silicon exists yet |

## The answer first
Guarded Control Stack (GCS) is an arm64 chip feature that keeps return addresses in a protected side stack. It makes attacks that hijack program flow harder, and makes profiling easier. It will not be in Debian 13; it targets the release after (named Forky). OneMind needs to do almost nothing except keep up with Debian's compiler and C library.

## What the talk says
- [00:51] GCS is optional from Armv9.3. It is not planned for Debian 13 (trixie) because it needs compiler and libc changes; the target is Forky.
- [03:35] Normally the return address sits on the ordinary stack, where an attacker can overwrite it. Pointer authentication and branch target identifiers (earlier Arm features, already on in Debian 13) help; GCS goes further.
- [05:15] With GCS, each function call also pushes the return address onto a separate protected memory area. On return the chip checks both match. Normal code can read that area but not write to it.
- [04:58] Bonus: profilers get a clean list of the call chain for free, which is otherwise slow and fiddly.
- [09:14] It is opt-in. The user sets a glibc tunable (an environment setting); the dynamic loader checks the binary is marked compatible and asks the kernel to turn GCS on. Default is off, so there is no risk to ordinary users. A strict mode can crash on any incompatible library [19:10].
- [12:49] Debian enablement reuses the compiler flag already used for PAC and BTI (mbranch-protection=standard). A newer GCC will start marking binaries as GCS-ready, so packages pick it up on normal rebuilds [26:08]. Hand-written assembler needs a marking note.
- [14:20] Code that edits the stack on purpose (setjmp/longjmp, GCC computed goto) needs changes; glibc and GCC have them. A new check instruction lets low-level code detect GCS, also on older chips.
- [27:12] No real hardware exists yet; testing uses an Arm software model, run through a Yocto test layer.
- [25:26] Only third-party assembler that is not annotated makes a binary non-GCS; everything else follows the compiler. Packages not rebuilt after the compiler change stay without it, so the plan is a normal rebuild plus fixing important stragglers [26:14]. A Debian release-team member offered a big rebuild of stragglers [28:17].
- [17:28] The kernel side is still being upstreamed (a Kconfig clash with uprobes at the time); Debian would enable it in the kernel config once it lands. The kernel keeps the old return-address-on-stack too, for compatibility with unwinders [20:10].

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep using Debian's default build flags and kernel for arm64 images; do nothing special | Take | arm64 images (Pi 5, Jetson) | The talk says hardening arrives through the normal compiler and libc upgrade; the board mapping is (our note) |
| Revisit when a Debian release ships GCS and boards with the feature exist | Watch | Image build, hardware lab | (our note) The talk never mentions Pi 5 or Jetson; the speaker says no silicon exists yet |

## Debian packages, tools and commands named
- gcc (14 in Debian 13, speaker not sure; newer for GCS), binutils, glibc (tunables), gdb, llvm 18
- Linux kernel (GCS upstreaming; a Kconfig clash with uprobes mentioned)
- Compiler flag mbranch-protection=standard
- Pointer authentication (PAC), branch target identification (BTI)
- Yocto test layer and the Arm fixed virtual platform model
- libbacktrace and the perf profiler (named as tools that could use GCS)

## One line from the talk
"The first rule of assemblers, don't use assembler."
