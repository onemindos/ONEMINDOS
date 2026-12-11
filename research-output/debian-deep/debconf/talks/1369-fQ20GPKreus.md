<!-- SPDX-License-Identifier: Apache-2.0 -->
# My PGP/GPG key is RSA 2048-bit, but I put the private key on Gnuk Token

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=fQ20GPKreus |
| Event and speaker | DebConf14 (named in the archive link of the transcript header); the speaker is the author of Gnuk and speaks for a Japanese free-software group (FSIJ per the transcript); name not clearly stated |
| Length | 45 min |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — good plain explanation of why a small, open hardware key beats a general computer for secrets; YubiKey advice is only touched on |

## The answer first
The speaker built Gnuk, free firmware that turns a cheap chip into a USB key holding your OpenPGP private key. His point: keep secrets on a small device you can inspect, even if the key is "only" 2048-bit. For OneMind this supports the YubiKey ceremony idea and a note on open hardware, but it does not change the plan.

## What the talk says
- [00:50] The key length is not the main worry. Who controls the computation is. Secrets are safer on a small special-purpose device than on a general computer.
- [01:40] Dilemma: most smart cards and readers are closed and under non-disclosure deals. The OpenPGP card protocol itself is public, so a free token is possible.
- [08:40] History: slow 8-bit try in 2008, then a 32-bit ARM chip at 72 MHz, with signing time cut from about 2.2 s to 1.4 s.
- [10:30] You can build a token from a cheap education board, or from a free hardware design. Many people found DIY too hackish, so a factory made them, at about 35 US dollars.
- [15:00] The first tokens could not make keys on the device, because there was no good random source. Elliptic-curve signing needs fresh randomness, so he built a random number generator (heard as "Noizy", probably NeuG, UNCERTAIN) using noise from the chip's analog-to-digital converter and sensors, mixed through SHA-256 ([18:21]).
- [28:00] Demo: the token signs for SSH login in about 1.4 s with RSA 2048. RSA 4096 took over 5 s in a raw test, too slow for him.
- [32:00] The OpenPGP card holds only three keys (sign, decrypt, authenticate). That makes key rotation awkward. Fix discussed: speak the gpg-agent protocol directly over USB.
- [03:40] He hoped that once Ed25519 (a modern small-key curve) is accepted by the Debian community, one would get both control and freedom. Gnuk 1.1 already had an Ed25519 implementation ([18:06]).
- [35:45] Other OpenPGP-card options named: CryptoStick (out of stock then), YubiKey, and Java cards; GnuPG had just gained support for another hardware security module. Gnuk itself only did 2048-bit RSA.
- [25:00] Licence point: selling the device with GPLv3 code means GPLv3 must travel with it. His random-number device shows the licence text as a USB disk on first plug-in; for the Gnuk token he supplied a paper copy.
- [38:50] The random-number device shows up as a serial port. A udev rule starts the random-number daemon, which feeds the computer's entropy pool and watches its quality.

## What OneMind should do with it
| Action | Verdict | Part of our OS | Why |
|---|---|---|---|
| Keep private signing keys on a hardware token, never on a general PC | Take | YubiKey ceremony, Secure Boot keys, update signing | Same principle as the talk; (our note) our ceremony already follows it |
| Note the three-key limit when planning key rotation on the YubiKey | Watch | Key ceremony, TUF roles | (our note) the talk only covers OpenPGP-card slots; check the slot count of the YubiKey applet we actually use before design |
| Add a hardware random source check for small boards | Watch | First boot, LUKS, key generation | Low entropy at first boot is a real risk on small boards; (our note) Debian has rng-tools and kernel jitter entropy |

## Debian packages, tools and commands named
- gnupg and gpg-agent (the card daemon scdaemon is implied, not named)
- Gnuk (firmware), a noise-based random number generator (heard as "Noizy", probably NeuG, UNCERTAIN)
- a random-number daemon (said as "RNG daemon"; rngd from rng-tools is implied), udev rules
- OpenPGP card protocol, YubiKey, CryptoStick
- randomness test suites heard as "Daihada" (probably dieharder, UNCERTAIN), the NIST STS tests, TestU01 and another SourceForge suite

## One line from the talk
"both better control and computing freedom"
