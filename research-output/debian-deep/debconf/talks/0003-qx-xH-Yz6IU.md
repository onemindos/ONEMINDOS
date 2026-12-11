<!-- SPDX-License-Identifier: Apache-2.0 -->
# Ham Radio in Debian

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=qx-xH-Yz6IU |
| Event and speaker | DebConf25 (per the archive link in the transcript header); introduced as Christoph Berg, with comments from other maintainers in the room |
| Length | 35 min |
| Area | net |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a hobby-community session; gives a few useful radio packages for field boxes, little on the OS itself |

## The answer first
This is a friendly session about amateur ("ham") radio and the Debian packages for it. It gives OneMind a short list of ready Debian packages for radio links and position tracking, which could matter for field "leaf" boxes. It is not about building an OS.

## What the talk says
- [01:53] Ham radio means exchanging messages by radio for learning, fun, sport and emergency help. Operators need a national licence and a call sign. Rules differ by country but are similar.
- [03:14] Modes range from voice and Morse (called CW) to computer-based digital modes. FT8 (a weak-signal digital mode) is shown on screen [20:55].
- [04:08] Bands run from worldwide shortwave to local VHF/UHF to microwave. Activities include contests, building your own low-power (QRP) radios, fox hunting (finding hidden transmitters), satellite and Moon-bounce contacts.
- [12:00] Licensing is usually an exam on basic electronics, operating practice and law. Many countries let you operate abroad with a prefix.
- [15:25] One featured radio family (uBITX, sBITX, zBITX, UNCERTAIN spelling) is a Raspberry Pi add-on board (hat) that does the whole radio in software. It runs a Raspberry Pi OS (Debian-based) by default, and one speaker runs stock Debian on his. Digital modes then need no separate laptop.
- [18:20] A ham-radio foundation (ARDC) funds grants from the sale of part of an old IPv4 block; it welcomes projects, including from Debian.
- [23:17] Debian has roughly 100 packages in the ham radio section. They cover digital modes, antenna modelling, logging, and radio control. Hamlib is a central library for talking to transceivers [25:11].
- [25:46] Xastir shows who is nearby on a map from position beacons (two-metre radio or LoRa) [25:46]. SPLAT plans radio paths over terrain, but terrain data is not packaged because it is large [26:49]. GNU Radio covers software-defined radio (SDR, digitising the signal early and doing the rest in code) [28:10]. A maintainer in the room also mentioned an SDR driver library (heard as "PSDR", probably SoapySDR, UNCERTAIN) [31:16].
- [33:22] Emergency-communication kits are one branch of the hobby; the speaker does not do this himself.

## What OneMind should do with it
| Action | Verdict | Which part of our OS | Why |
|---|---|---|---|
| Offer an optional radio kit (hamlib, xastir, a digital-mode program) for field boxes with a radio attached | Watch | Add-on kits, TAK/field use | Debian already packages them; install them rather than build |
| Note that a Raspberry Pi radio can run stock Debian, like our arm64 targets | Watch | Hardware support (Pi 5) | The talk shows Pi 4 and Zero 2 W boards running a software radio on Debian; a Pi 5 is our note |
| Treat licensing as a user duty; do not ship transmit features by default | Adapt | Capability gateway, kits | Transmitting needs a licence in most countries (our note) |

## Debian packages, tools and commands named
- hamlib, xastir, splat, gnuradio, soapysdr (UNCERTAIN, heard as "PSDR"), wfview (speaker said "WFU, Waterfall View"; UNCERTAIN)
- ham radio section of the Debian archive, Debian Hams IRC channel on OFTC
- FT8 and Morse (CW) as modes, not packages

## One line from the talk
"The main problem with ham radio is you always want one more radio."
