<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian in the Cloud

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=Op7NJngbX88 |
| Event and speaker | Three members of the Debian Cloud team, introduced by first names only (Tomasz, Lukas, Artur); the talk says a BoF follows on Monday. Year 2019 per the archive listing in the transcript header. |
| Length | 41 min |
| Area | cont |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — useful background on how Debian builds, signs and refreshes ready-made disk images, but the cloud agents and accounts do not apply to a home box |

## The answer first
The Debian Cloud team ships official ready-to-boot images for big clouds. Their lessons apply to our image pipeline: use one build tool for all variants, rebuild after every point release and important package update, sign and checksum images, and keep a public "image finder" with a feed so users can see new builds.

## What the talk says
- [00:39] Clouds cannot run the Debian installer. They expect a finished, configured disk image that can start on one or a thousand machines, so the team builds those images.
- [09:24] The team also maintains cloud packages (such as cloud-init and a Python library for AWS) and is starting package mirrors inside clouds to cut traffic cost and delay.
- [11:28] Under discussion: extra image variants with non-free drivers (for example GPU drivers for heavy computing), since the plain images use only the main archive.
- [13:25] Images used to be published from many personal accounts. Now official accounts run through SPI (Debian's legal home); Azure and Google are done, Amazon still in legal talks.
- [16:31] The build tool moved from bootstrap-vz (a Python tool that became too complex for many targets) to FAI, which is easier to extend. The OpenStack image still uses its own script, with a move to FAI planned for the release after Buster (the name is garbled in the transcript, probably Bullseye, UNCERTAIN).
- [19:00] Workflow lives on Salsa with its CI; publishing still has manual approval steps. A Google Summer of Code "image finder" offers filters, a feed and an API [20:02]. They also work on smoke tests (boot, network, partitions, packages) [24:15], a smaller cloud kernel that boots faster [24:56], their own GRUB setup, and Secure Boot (with the EFI team), which reached the Buster release [25:30].
- [28:29] Main tension: Debian wants stability, cloud vendors change fast. Vendor agents are often not free software, so they cannot go in main; a Google agent is in main, some Amazon ones are not.
- [34:42] Security answer: images are rebuilt after every point release and when an important package (such as the kernel) is updated; unattended upgrades were being discussed. For the OpenStack images they publish directly, everything is checksummed and signed with the team's keys, and the same hash can be checked on the cloud side [36:29]; for other platforms how to verify depends on the platform [37:44].
- [35:43] Rebuilding gives new image IDs (for example new AMI ids on Amazon), so users must update their scripts and autoscaling settings; the RSS feed in the image finder is meant to tell them.
- [38:58] Official accounts matter so people know who can publish; the team wants a "Debian image" to be a real one, built by Debian people on Debian hardware, though users still have to trust the cloud provider.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Rebuild and re-sign the image on every security update, and publish a feed of new builds | Adapt | Image build, RAUC bundles, TUF metadata | Talk: people want to be secure from first start, and image IDs change on each rebuild. (our note) We would also need a signed feed of new builds |
| Smoke-test every built image (boot, network, partitions, package list) in CI | Take | QEMU boot batteries T1-T5 | Talk: the team is building the same checks. (our note) Matches our T1-T5 plan |
| Look at FAI as a build tool (our note: we use mmdebstrap-style builds; FAI is Debian-native but may not fit read-only A/B images) | Watch | Image build | Talk: the Debian Cloud team chose FAI because it is easier to extend with variants |
| Cloud agents, SPI accounts, marketplaces | Not for us | none | (our note) Our box is not sold through cloud marketplaces |

## Debian packages, tools and commands named
- FAI, bootstrap-vz, and a custom "build OpenStack Debian image" script
- cloud-init, boto (Python AWS library)
- unattended-upgrades (discussed)
- Salsa and Salsa CI, an image finder web tool with RSS and API
- OpenPGP signatures and SHA-512 checksums for images
- Secure Boot (worked on with the Debian EFI team; shim and signed GRUB are not named in the talk), a cloud-tuned kernel package
- OpenStack Glance (image store), OpenStack, AWS, Azure, Google Compute Engine

## One line from the talk
Not used: no short exact quote worth keeping from this machine transcript.
