<!-- SPDX-License-Identifier: Apache-2.0 -->
# Chaoskey - A Hardware Random Number Generator for Everyone

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=qLBfUDvbc1I |
| Event and speaker | DebConf16 (from the archive link in the transcript header); two presenters: Keith, and a second man addressed as "B-Dale" (probably Bdale, UNCERTAIN); surnames not stated in the talk |
| Length | 28 min |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a good lesson on why a box needs real entropy, but the device is a niche add-on, not core |

## The answer first
Chaoskey is a small open-hardware USB stick that makes truly random numbers, which the Linux kernel can use directly. For OneMind the useful part is the idea: a box that makes disk keys and certificates early in life needs good randomness. It is a nice optional extra for old PCs, not something to build around.

## What the talk says
- [01:45] Encryption depends on entropy (unpredictable input). Linux gathers it from timings like key presses and disk activity. Most computers have no robust hardware source; that gap is what the stick fills.
- [02:45] An earlier product, the Entropy Key, is no longer sold and was not open, so it could not be copied. The new device is fully open: circuit plans, board art, parts list and code are public.
- [03:40] Design goal: the upstream Linux kernel recognises the stick by itself, with no extra program needed (rngd is not required, the kernel reads the device itself, said at 23:35).
- [04:40] Safety choices: the chip is reflashable over USB, but only after opening the case and bridging two pads, so malware cannot rewrite it remotely. They do not defend against someone with physical access, and the device is tamper-evident (a label that is hard to cut without damage, said at 21:17), not tamper-proof.
- [11:20] The noise comes from a reverse-biased transistor junction, (the noise-source circuit was borrowed from a New Zealand team's design) amplified by an op-amp and read by an ADC (analog to digital converter). The raw values follow a bell curve, so they are not yet uniform.
- [18:00] To flatten the data ("whitening") the chip's built-in CRC32 unit is used: all 16 bits go in, 8 come out, which is safe because the noise holds at least 8 real bits.
- [15:30] Checks come in three layers (named at 17:59): production tests (one caught a wrongly supplied part), power-on tests, and live tests while running. A broad test suite reported about 7.99992 bits of entropy per byte (17:12).
- [20:04] First run of 1,000 units is under way; price for one is $40 US (21:51).
- [20:20] Supply chain: boards are made in Shenzhen, but the team does the flashing and production tests itself. The chip is a small ARM Cortex-M0 with 32K flash and a built-in USB bootloader. The speaker admits a faked chip is theoretically possible.
- [23:00] The kernel driver was in the stretch (testing) kernel but not in the stable kernel; the speaker wanted to backport it, and the backports kernel (about the same as testing) already has it.
- [24:37] The kernel is being changed to blend bits from several hardware sources (before, the most recently plugged-in one was used). Mixing with a known-good source makes spoofing much harder.
- [26:05] Not yet tested across a temperature range. Throughput is about one megabyte per second (27:17).

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Make sure first boot has enough entropy before LUKS and key creation (our note: the kernel on Debian 13 is generally fine on PCs, but check small ARM boards) | Adapt | First boot, LUKS2, WireGuard keys | Key quality starts with randomness |
| Offer a USB entropy source as an optional extra for field boxes | Watch | Hardware, field leaf | Open and kernel-native, but a small niche |
| Reuse the layered test idea (factory, boot, live) for our own hardware checks | Adapt | QEMU batteries, hardware lab | (our note) Same pattern as our health checks |

## Debian packages, tools and commands named
- Linux kernel hardware random driver, /dev/random and /dev/urandom
- rngd (said not to be needed here, the kernel reads the device itself)
- the USB bootloader reflash tool "already packaged in Debian" (name not given, UNCERTAIN)
- stretch kernel, stable kernel and backports kernel (driver availability)
- Entropy Key (older device), FIPS 140-2 (a US standard)

## One line from the talk
"Cryptographic security really depends on a robust source of entropy."
