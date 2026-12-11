<!-- SPDX-License-Identifier: Apache-2.0 -->
# Making Debian excellent in Google's cloud

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=NwYyCg0GJd8 |
| Event and speaker | DebConf14 (per the archive link in the transcript header); a Google engineer who gives his first name as Jimmy. Talk is about Wheezy and the coming Jessie, so about 2014 |
| Length | 36 minutes |
| Area | cont |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a dated (Wheezy era) case study of building and shipping Debian cloud images; a few lessons still apply |

## The answer first
This talk is a progress report from Google on how it builds Debian images for its cloud. It is old, and OneMind does not run on Google's cloud. The useful parts are three lessons: keep image changes small and justified, shrink the boot ramdisk, and ship fresh images after big security fixes.

## What the talk says
- [03:00] Google builds Debian virtual machine images with an open tool called bootstrap-vz (a Python tool that builds images from a list of tasks and plugins). Earlier tools were shell scripts that grew too hard to maintain. A Debian package of it had just arrived.
- [05:40] The image is a plain raw disk file in a compressed archive, built sparse (empty space is not stored) to be faster and smaller. It uses standard virtio drivers, so Google needed no custom kernel module.
- [07:10] Two image flavours: one with only stable packages, one with the kernel and SSH from backports (newer packages offered for stable). Backports gave a big network speed gain. In the speaker's usage data (covering about 96% of instances), roughly 85% ran the backports flavour [34:50]. The speaker recommends it because the stable kernel lacks features such as multi-queue networking [09:20].
- [08:04] A new image is shipped at least once per stable release, and also after big events such as Heartbleed, so users do not wait for a long update cycle on first boot.
- [10:19] Changes to Debian defaults are few and each has a reason: a shortened hostname (a Java 7 crash), password SSH login off, SSH keepalive, time sync from the host. Unattended upgrades were debated and left off by default [12:30].
- [13:40] Google adds its own free software on top: a cloud command line kit, a startup-script runner, an account daemon that adds SSH keys, and a routing daemon. Packaging these properly for Debian was the main ask.
- [25:26] A 13 MB initramfs (the small boot-time filesystem) took about 16 seconds to load; setting modules to "dep" (only what this machine needs) cut it to 2.4 MB.
- [09:39] The catch with the backports flavour: its kernel and SSH are not covered by the Debian security team the way stable is. The speaker says fixes still reach testing and backports, and that updated images are pushed from time to time.
- [20:15] Culture gap: Google tools release every few weeks; Debian releases every two years. Backports is the middle ground.
- [23:18] They hoped Debian-affiliated people, not only Google staff, would build the images, and floated using Debian's CD-building infrastructure for it.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Set initramfs modules to "dep" for fixed-hardware images and measure boot time | Adapt | Image build, boot speed on old PCs and Pi 5 | A large ramdisk slows boot; "dep" suits a box whose hardware is known (our note: keep "most" for the generic installer image) |
| Keep a written reason for every change to Debian defaults | Take | Image build rules, docs/DECISIONS.md | Matches the Debian-native-first house rule and makes updates safer |
| Rebuild and ship images after major security fixes, not only per release | Adapt | RAUC update channel, CVE gate | Same idea as their post-Heartbleed image |
| Staged rollout rather than blanket auto-updates | Take | RAUC A/B updates | Audience member in the Q&A [29:17] warned one bad update can take a whole fleet offline; test on one or two machines first (our note: this maps to RAUC health checks) |

## Debian packages, tools and commands named
- bootstrap-vz (image builder; now in Debian)
- Debian backports, stable kernel from backports
- unattended-upgrades
- cloud-init (wanted, not used yet)
- initramfs-tools (MODULES=dep)
- dhclient exit hook, openssh-server (PermitRootLogin without-password)
- busybox, virtio-scsi, virtio-net, ntp
- Google Cloud SDK (being packaged), puppet, chef, ansible, salt (mentioned)

## One line from the talk
"Debian does not default to automatic updates"
