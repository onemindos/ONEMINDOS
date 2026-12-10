<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian on the Raspberryscape

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=AOxYftlVprU |
| Event and speaker | DebConf19 (from the archive link in the transcript header). The name Gunnar is heard at the start, most likely the speaker being introduced (UNCERTAIN: the captions do not show who says it); no surname is given in the talk |
| Length | 17 min |
| Area | hw |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — good history of why the Pi is awkward for Debian, but it stops before the Raspberry Pi 5 we actually target |

## The answer first

This short talk explains how plain Debian came to run on Raspberry Pi boards and what still stands in the way.
The lasting lessons for OneMind: a Pi cannot start without a closed, non-free boot file, so any Pi image is "Debian plus non-free"; and Pi users expect a ready image they copy to a card, not an installer.
We already follow both: our Pi 5 board build uses Debian's Pi firmware package and ships a ready image.
The one thing to do is make the non-free boot firmware visible in our licence tracking and SBOM for the Pi image.

## What the talk says

- [00:15] A Raspberry Pi is a small, cheap, single-board computer first aimed at education. It made ARM machines (a different chip family from PC chips) something ordinary people could tinker with.
- [02:04] There were four families at the time. The first family and the Zero use an older chip type (ARMv6) that falls just below what Debian's 32-bit ARM port (armhf) needs.
- [03:00] The Pi 2 was the first to run Debian's armhf port properly. The Pi 3 is 64-bit and added wireless. The Zero W also has wireless.
- [04:05] The Pi 4 had been announced one month before the talk, with up to 4 GB of memory. It was not yet supported.
- [04:20] Most people run Raspbian, a rebuilt and patched Debian made so the oldest boards work. The speaker respects it for crediting Debian. It carries some non-free software and does not make separate 64-bit images.
- [05:28] The main blocker for calling it full Debian support: the boards need a closed binary file ("blob") just to start. At power-on the graphics chip is in charge, and the blob is what hands control to the main processor.
- [06:07] Plain Debian on the oldest boards works but is much slower, because the chip's maths hardware cannot be used by that port and is imitated in software. He does not recommend it.
- [06:39] Michael Stapelberg packaged the Pi firmware for Debian in late 2016, aimed at the Pi 3. It lives in Debian's non-free section and must stay there. It had close to 20 uploads in two and a half years. The package was to be renamed raspi-firmware because it now serves the other families too.
- [07:23] An unconfirmed hope at the time: the Pi 4 has enough built-in storage that it might not need the blob to start.
- [07:47] Users expect to download an image, write it to an SD card and boot, with no installer. The images are built with vmdb2 (an image-building tool by Lars Wirzenius, driven by a simple YAML recipe file). A build takes about 20 minutes on his machine.
- [09:26] The images use Debian's standard kernels for each port with no special Pi kernel. Hardware coverage is not fully tested: he asks people who do electronics to check the pins and buses. The Zero W's wireless did not show up yet.
- [10:16] The images are unofficial and sit in his personal Debian web space with date-stamped names. They run on Debian buster without borrowing from experimental. He took the work over about a year before, with kernel help from Romain Perier.
- [12:06] Plans: a proper way to test all models (he owns all four), automatic image builds, and Pi 4 support. He had heard, as a rumour, that important parts for it had reached the Linux 5.2 kernel, so a release shortly after buster might support it.
- [13:59] Questions: could Debian build these on its own machines? The images team answer: images with non-free parts are never called official, but Debian does build some such images centrally, and he is invited to join the team. An effort to replace the blob with a free one seems stalled as far as he knows.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Use Debian's raspi-firmware package for the Pi boot files instead of copying files from elsewhere | Take (we already do this) | arm64 board build for Raspberry Pi 5 | The talk names this package as Debian's home for the Pi boot files. (our note) Our Pi 5 board code already follows raspi-firmware's layout; it is the Debian-native route and keeps firmware versions pinned |
| List the Pi boot firmware as non-free in the SBOM and licence report for the Pi image | Take | SBOM, licence tracking | The talk is clear that this blob can never be free software. Our users should see that plainly |
| Ship the Pi build as a ready-to-write image, not an installer | Take (we already do this) | Signed image, first boot | It is what Pi users expect, per the talk. (our note) It matches our own image approach |
| Prefer Debian's standard arm64 kernel on the Pi where it works | Adapt | Kernel choice for arm64 boards | The talk's images used standard kernels. (our note) The Pi 5 is much newer than this talk; check what Debian 13's kernel supports on it before relying on this |
| Test real pins, buses and wireless on real boards, not only boot | Watch | Hardware lab, testing | The speaker admits software-only testing misses hardware gaps (his Zero W wireless). We have no automated real-board tests yet |
| vmdb2 as an image builder | Not for us | Image build | (our note) We already build from pinned snapshots in an mmdebstrap style. Switching tools gains nothing |
| Support for the oldest 32-bit Pi boards | Not for us | Hardware list | The speaker himself does not recommend plain Debian on the oldest family: it is much slower there. (our note) Those boards are also far too small for k3s and local AI |

## Debian packages, tools and commands named

- raspi-firmware (earlier name heard as a Pi 3 specific firmware package) — the closed boot files a Pi needs — in Debian's non-free section, per the talk
- vmdb2 — tool that builds disk images from a YAML recipe — presented as the Debian tool used for these images
- vmdebootstrap — the older image builder that vmdb2 replaces — mentioned only as the predecessor
- Debian installer — the normal Debian install program — mentioned as something users asked for but not used here
- Raspbian — the Pi-focused rebuild of Debian — a separate distribution, not part of Debian
- armel, armhf, arm64 — Debian's three ARM ports (old 32-bit, newer 32-bit, 64-bit) — all part of Debian, standard kernels used
- Linux 5.2 — kernel version said by rumour to carry the first Pi 4 parts — not a package claim

## Open questions and things to verify

- The talk is from 2019 and ends at the Pi 4. Nothing in it covers the Raspberry Pi 5. (our note) Pi 5 support in Debian 13's standard kernel and firmware package must be checked against current sources, not this talk.
- The hope that the Pi 4 would boot without the blob was unconfirmed in the talk. (our note) Later boards still need non-free firmware; verify the exact files for the Pi 5.
- The price range is garbled in the captions (currency unclear). UNCERTAIN.
- Surnames are caption guesses: Stapelberg, Wirzenius, Perier. UNCERTAIN spelling.
- The talk does not cover Secure Boot, disk encryption or A/B updates on a Pi. These are our hard parts and need other sources.
- Whether these images later became regularly built on Debian machines is not answered in the talk.

## One line from the talk

"These computers require a completely non-free blob just to boot."
