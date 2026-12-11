<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian@Toradex - or how we use Debian containers in an embedded system

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=UBD5qx0Gy6c |
| Event and speaker | DebConf24 (from the archive link); speaker's name not stated in the talk. Self-described: Brazilian computer engineer, Debian contributor since 2020, recently a Debian Developer, software engineer at Toradex |
| Length | 22 |
| Area | cont |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — a real product with our shape (lean base OS plus Debian containers for apps) and a clear warning about forked hardware libraries |

## The answer first
Toradex ships a lean Yocto-built OS (Torizon) that only runs containers; customer apps run in Debian-based container images.
They repackage hardware-accelerated forks (libdrm, Weston, GStreamer, OpenCV and others) with standard Debian tools, publish them with aptly, and test on a hardware farm daily.
For OneMind this backs our split of "small, fixed OS" and "apps in containers", and warns that forked graphics libraries break the ABI for everything built against Debian.
Most useful thing: for Jetson and Pi acceleration, keep vendor forks out of the base OS, package any we need with sbuild in our own signed repo, and test on real boards.

## What the talk says
- [00:49] Outline: who he is, a show of hands, what Toradex does, containers, and why and how they package Debian software.
- [01:53] Background: Brazilian computer engineer, Debian contributor since 2020 (translation and packaging), recently a Debian Developer, working at Toradex.
- [04:03] Toradex makes system-on-modules (small computer boards that plug into a carrier board) and the software for them, plus cloud services for device management and remote updates. Uses include healthcare, industry, robotics, transport and farming.
- [05:22] Embedded systems want a lean OS with controlled build inputs and a software bill of materials (SBOM, a list of everything inside) for regulators, but also an easy, standard platform for developers.
- [06:36] He cites a stable kernel maintainer saying Debian is the largest Linux user after Android, to argue Debian is the most standard platform there is.
- [07:15] Their design: Torizon (heard as "Horizon"), a small controlled base OS built with Yocto, plus a container engine; customers run Debian inside containers on top.
- [07:58] Containers explained: an app with all its libraries, isolated but sharing the host kernel; cheaper than virtual machines, with access control and resource limits. Docker, Podman or Incus can run them.
- [09:23] Why Debian in containers: long history, a security team that backports CVE fixes, wide familiarity, heavy testing, three years of security support plus LTS and a third-party Extended LTS for up to ten years.
- [11:27] Their container images start from the Debian image on Docker Hub ("almost official") and add hardware acceleration for GPU, video encode and decode, and machine-learning accelerators.
- [12:12] That needs downstream forks of upstream software, so they repackage: libdrm is always heavily changed; also Wayland and Weston (a Wayland compositor), GStreamer, OpenCV, TensorFlow and Chromium.
- [13:23] They build with Salsa CI, sbuild, git-buildpackage and lintian, and send fixes to Debian maintainers when bugs also affect Debian.
- [13:55] A hardware test farm in Switzerland runs tests every day so new bugs are caught.
- [14:57] They publish their packages through an apt repository managed with aptly. Many of their servers and laptops run Debian.
- [17:38] Q&A: Torizon is open source; a "Common Torizon" effort aims at more boards, including Raspberry Pi 4 and 5.
- [17:50] The hardest problem: downstream forks that change a library's ABI (binary interface), so programs built against Debian's version break; and vendor binary blobs built against a newer glibc than Debian stable has.
- [19:31] Business case: app and OS are separate, so updating the app is a container update and the OS stays bootable; whole-system A/B updates exist but are harder to reason about. Example customer: a bar breathalyser kiosk.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep the base OS small and fixed, with apps in containers on k3s | Take | Image, Market | We already do this (read-only root, RAUC A/B, apps via k3s); the talk shows a shipping product with the same split |
| Build any patched or hardware-specific packages with sbuild, git-buildpackage and lintian in CI | Take | Our .deb packages | Same standard Debian tools they use; reproducible and checkable |
| Serve our own .deb repo with a proper repo tool (aptly or reprepro), signed | Adapt | Kits, offline packs | They use aptly; Debian has both. We need signed, pinned feeds for kits (our note) |
| Never put vendor-forked libdrm, Mesa or Weston into the base OS for Jetson or Pi | Adapt | arm64 boards, desktop | Forks break the ABI for every Debian-built program; keep them inside the app container that needs them |
| Check vendor binary blobs against trixie's glibc before accepting them | Take | Hardware support, firmware | Blobs built against newer glibc will not run on Debian stable |
| Start an automated real-board test farm (Pi 5, Jetson) | Adapt | Testing | They test on real hardware daily; we have no automated real-board tests yet |
| Use Debian container base images for our own app images | Watch | Market apps | Gives Debian security fixes inside apps; check against our image size and SBOM rules (our note) |

## Debian packages, tools and commands named
- Yocto — embedded Linux build system — not described as in Debian
- Torizon — Toradex's base OS — not in Debian
- Docker, Podman, Incus — container engines — the talk does not say; all are in Debian (our note)
- libdrm, Wayland, Weston — graphics libraries and compositor — Debian packages they fork
- GStreamer, OpenCV, TensorFlow, Chromium — media, vision, ML, browser — they repackage with acceleration
- Salsa CI — Debian's GitLab CI pipeline — Debian service
- sbuild — clean-room package builder — in Debian
- git-buildpackage — packaging with git — in Debian
- lintian — package checker — in Debian
- aptly — apt repository manager — they use it; in Debian (our note)
- LTS, Extended LTS — longer support for old Debian releases — LTS by Debian, ELTS by a third-party company

## Open questions and things to verify
- The speaker's name is not said in the transcript (the host may say "Tars" at the end; UNCERTAIN).
- "Horizon" is corrected to Torizon and "the Octo" to Yocto; "Hasbro Pi" is Raspberry Pi.
- The accelerator acronym after GPU was unclear (TPU or NPU, UNCERTAIN).
- Whether Toradex's packaging and Docker images are public, and for which Debian release, is not stated.
- Board list for Common Torizon was the speaker's best recollection, not a firm list.
- How Toradex signs its apt feed and container images, and how devices verify them, was not covered.
- Whether their hardware farm results gate releases automatically is not stated.

## One line from the talk
"Sometimes people like to mess with the ABI of programs."
