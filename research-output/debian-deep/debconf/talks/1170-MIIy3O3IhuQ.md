<!-- SPDX-License-Identifier: Apache-2.0 -->
# Building cloud images for Microsoft Azure

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=MIIy3O3IhuQ |
| Event and speaker | DebConf16 (from the archive link in the header). Speakers introduced as Martin Zobel-Ellas (UNCERTAIN spelling) and Steven Sarkis (UNCERTAIN), one Debian side and one Microsoft side |
| Length | 18 min |
| Area | cont |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a case study of how a vendor and Debian ran a daily image pipeline, mirrors and trademark rules; little for our box image |

## The answer first
This is a project report on getting official Debian images into Microsoft's cloud. It is about cloud virtual machines, not home boxes. The useful parts for us are the daily rebuild habit, public build logs, and the trademark conversation about calling an image "Debian".

## What the talk says
- [02:50] The team first built a build host, then an internal package mirror network inside the cloud, so VMs fetch updates from a close copy and traffic stays in-region (Microsoft asked for update traffic to stay inside Azure regions).
- [03:16] Two mirrors per region sit behind a load balancer. On each archive push, one mirror is taken out, updated, swapped in, then the second is updated. Users never see a half-synced mirror.
- [04:09] Images for Wheezy, Jessie and Stretch are rebuilt daily so new security fixes are already inside, and uploaded daily. Older images from a few days before can still be booted on request.
- [05:30] Builds run on Jenkins and all logs are public. The Debian trademark team asked for this.
- [07:03] Mirrors cover main and security archives, amd64, i386 (for 32-bit closed software) and source. All regions plus the master are roughly 25 TB.
- [08:11] They chose the OpenStack Debian image builder script (a roughly 600-line script) over bootstrap-vz because one speaker already knew it.  The other candidate was bootstrap-vz; they said they could switch to it later with some work.
- [09:34] The cloud's guest agent (the Azure Linux agent) did first-boot setup; they plan to hand provisioning to cloud-init and keep the agent only for scripting. Stretch images already did this.
- [10:06] A patch to the DHCP client package (static address handling) was already in the Debian bug tracker; the release team accepted it for Debian 8.2.
- [11:51] After a long trademark discussion, images are to be built on Debian's own CD/image build machine (agreed with the CD team), so they count as official.
- [11:09] Side effect: one speaker now spends one to two hours a week of paid work time on the Debian mirror network and mirror list.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Rebuild images on a schedule so security fixes are already inside | Watch | Image build, CVE gate | We pin snapshots for repeatability; a scheduled re-pin gives the same freshness |
| Publish build logs publicly | Adapt | CI, SBOM, release | Public logs build trust (our note); the talk says the trademark team asked for them |
| Check Debian trademark rules before calling an image Debian | Take | Release and licence tracking | The talk shows official use needs review (our note: check Debian's trademark policy before release) |

## Debian packages, tools and commands named
- openstack-debian-images (build script), bootstrap-vz (UNCERTAIN spelling), Jenkins
- cloud-init, Azure Linux agent (uploaded to the Debian archive by one speaker; versions 2.0.16 and 2.1.3 mentioned)
- DHCP client package (UNCERTAIN: transcript says "IRC DHCP", probably isc-dhcp-client; patch accepted for 8.2)
- Debian mirror push and sync proxies

## One line from the talk
No direct quote used.
