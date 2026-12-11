<!-- SPDX-License-Identifier: Apache-2.0 -->
# More Entropy, Please

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=GAv7Mm8dOCM |
| Event and speaker | Speaker introduced as "Nibe" (spelling UNCERTAIN), who calls himself Yutaka, with a Debian developer called Yabuki and family helping with a game. Event not stated in the talk; the archive name points to DebConf15 |
| Length | 19 min |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a short plea for good randomness plus a useful Q&A on entropy sources; thin on detail |

## The answer first
Good encryption keys need good random numbers, and a computer that cannot get enough randomness makes weak keys. The talk is short and partly a stage game. The useful part is the Q&A: which free tools feed a Linux machine more randomness, and why a separate hardware source is safer than trusting the CPU alone.

## What the talk says
- [01:15] Since the Snowden leaks (two years earlier), more people use encryption, so more randomness is needed. Every key, session key and one-time value must be impossible to guess or control.
- [03:55] The speaker promotes an open hardware random number generator built from a cheap (about 10 euro) education board from a chip maker (named "SD Micro", probably STMicroelectronics, UNCERTAIN). The kit has two parts, a USB stick and a target board, so you get two generators. Firmware and board design are free.
- [05:35] To explain the idea he plays the Monty Hall game (three doors, one prize; the host reveals a losing door, the player may switch). The host must pick doors fairly, so he needs good randomness.
- [10:20] The host also must not leak hints: no peeking (a "side-channel attack") and no timing differences ("constant time"). Software like GnuPG must care about both.
- [14:05] In Q&A, asked if the device is open: yes, the firmware and the circuit board design are free, so anyone can build it and check it.
- [15:02] An audience member asked for one page that compares ways to feed the Linux random pool. They had used a daemon that reads the microphone (randomsound) and a webcam one. Nobody was writing such a page.
- [15:56] The speaker's advice: on your own physical computer, haveged (uses CPU timing noise) is the easy choice. But it depends on the CPU maker, so a separate hardware source is better, and best is to mix several sources. Virtual servers are a weaker case.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| (our note) Make first-boot key creation (disk encryption, WireGuard, k3s secrets) wait until the kernel random pool is ready, and use the TPM as an extra source | Adapt | First boot, LUKS2/TPM, mesh keys | The talk says good keys need good randomness; the image-cloning risk is our own reasoning: a read-only image copied to many boxes can start with the same weak state (our note: modern Debian kernels already collect jitter entropy, so haveged is usually not needed) |
| (our note) Add a test to the QEMU boot battery that checks entropy is available early and that cloned VMs get different keys | Take | T1-T5 boot tests | Cheap, catches a real failure on VMs and old PCs; not from the talk |
| USB hardware random generator as an optional add-on for old or low-power boards | Watch | Hardware kits, Pi 5 and Jetson | Raspberry Pi and PC boards often have a hardware source already (our note: check, do not assume) |

## Debian packages, tools and commands named
- haveged (CPU timing randomness)
- randomsound (reads the microphone; the transcript says "random sound", UNCERTAIN)
- /dev/random (the kernel pool)
- gnupg (as an example of software needing constant-time code)

## One line from the talk
"should be reproducible by anyone, and it should be transparent"
