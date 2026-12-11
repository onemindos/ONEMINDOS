<!-- SPDX-License-Identifier: Apache-2.0 -->
# cloud-init: Building clouds one Linux box at a time

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=1joQfUZQcPg |
| Event and speaker | DebConf17 (Montreal), Josh Powers of Canonical (Ubuntu server team, cloud-init maintainer) |
| Length | 31 min |
| Area | inst |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — good background on first-boot setup, but our read-only image needs a careful fit |

## The answer first
cloud-init (the talk is from 2017 and uses Debian Stretch) is a tool, also in Debian, that sets up a fresh machine on its first boot, in one go, with no extra reboots. It reads a small settings file (user data) and does the work. It could be OneMind's first-boot engine for naming the box, adding keys and setting the network. We must check how it fits a read-only root.

## What the talk says
- [01:10] cloud-init means "cloud instance initialization". It customises a stock image (hostname, packages, keys, disks, network) in a single boot, so you do not need reboot after reboot.
- [01:56] Debian's own cloud images already ship it. All big clouds, LXD and MAAS (Canonical's tool for bare-metal servers) use it, so it is close to a standard.
- [02:58] It has four inputs: the image, user data (your settings), metadata (facts from the host, such as instance ID) and vendor data (the host's own defaults). User data always wins over vendor data.
- [04:07] User data can be a shell script or a "cloud config", which is plain YAML. Keys such as time zone, hostname, SSH keys, extra apt sources, package list and upgrade do the work. It also handles disks and networking (bridges, VLANs).
- [08:19] Demo with no cloud account: build a small seed disk image with a helper command (cloud-localds), attach it to a QEMU/KVM VM with the Debian Stretch cloud image, and the setup finishes in about 83 seconds.
- [11:12] Where to look when it fails: a status file and a result file (JSON) under the cloud-init run directory, plus an output log and a debug log under /var/log. The result file lists errors, for example a missing ssh-import-id command on Debian.
- [15:23] Four boot stages: init-local (early, sets up network, blocks boot), init (network data sources, disks), modules-config (most work, e.g. apt) and modules-final (like rc.local).
- [18:29] New tools from the last year: "cloud-init analyze" shows which module costs time (like systemd-analyze), and cloud-id names the cloud it runs on, so it stops probing wrong sources. 
- [23:15] Their integration tests boot a customised image (LXD containers now, KVM coming), wait for the result file, check there are no errors, then compare collected output with what was expected, using Python unit tests. Every merge request also runs unit tests (via tox, UNCERTAIN: heard as "talks"), lint, a package build and some of these tests. This is a pattern for testing first-boot behaviour.
- [27:29] Release 7.8 was the first in a couple of years, with 7.9 soon after and 7.10 in progress (2017 state; the tool has changed since).
- [28:41] Q&A: a Debian developer asked whether it is turning into config management. Answer: you may use it only for first boot (SSH host keys, hostname) and ignore the rest.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Use the cloud-init NoCloud seed idea (a small disk with user data and metadata) for first-boot setup of hub, worker and leaf boxes | Adapt | Installer, first boot, roles | Debian ships it. Test that it works on a read-only root with A/B slots (our note) |
| Test our images in QEMU by attaching a seed disk, as the demo does | Take | QEMU boot batteries T1-T5 | Cheap way to feed different settings to the same image with no cloud (our note: the talk shows this for a Stretch cloud image, not our T1-T5) |
| Copy the "analyze" idea: record how long each first-boot step takes | Watch | Boot health checks, RAUC rollback | Helps catch slow or stuck first boots (our note) |

## Debian packages, tools and commands named
- cloud-init (also cloud-id, cloud-init analyze blame / show)
- cloud-localds (from cloud-image-utils, our note)
- QEMU/KVM, LXD, MAAS
- ssh-import-id (missing on the Debian image)
- apt, tox (used in their CI; heard as "talks", UNCERTAIN), systemd-analyze (compared)

## One line from the talk
"User data always wins."
