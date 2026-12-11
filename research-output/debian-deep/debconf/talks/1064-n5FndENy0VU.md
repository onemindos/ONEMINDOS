<!-- SPDX-License-Identifier: Apache-2.0 -->
# whalebuilder: building packages using Docker

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=n5FndENy0VU |
| Event and speaker | The speaker gives his first name as Hubert. The event is not stated in the talk (the archive link in the transcript header points to DebConf17). |
| Length | 24 min |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 1 — a Docker-based package builder; we build images with mmdebstrap and sbuild-style tools, so little is new |

## The answer first
The talk shows a small tool, whalebuilder, that builds .deb packages inside Docker containers. It is a clean-room build with a cached layer for build dependencies. It gives OneMind little. We do not use Docker for builds, and the tool is a personal project.

## What the talk says
- [00:30] Building a package on your daily computer is a bad idea. Leftover packages can hide missing build dependencies, and some software changes its features depending on which libraries happen to be installed.
- [02:48] The fix is to build in a separate, minimal environment. It holds only the declared build dependencies plus the build-essential set. Known tools are sbuild, pbuilder and cowbuilder.
- [04:05] The speaker found pbuilder slow. Each build copies the base system and reinstalls all build dependencies. One example package needs a very large TeX Live install, over 15 minutes, for a build of about 2 minutes.
- [06:15] Docker uses layered (union) file systems, so a base layer is reused without copying. Whalebuilder saves an image that already has the build dependencies installed, so the next try skips that step.
- [07:28] Docker gives the build no network access. That proves a build does not fetch things from the internet, which Debian forbids. A live demo shows the build failing to reach a server for that reason.
- [08:15] Whalebuilder reports any file changed outside the build tree, such as a stray config file. Docker can also show what changed in a container.
- [15:38] Flow: start from a base image (self-made, or pre-built from a hub), create a dependency image, build, copy the result out. A "container" is more isolated than a chroot and less isolated than a VM.
- [16:08] Trust: images you did not build yourself may not be trustworthy, so he suggests making the base with debootstrap (our note: mmdebstrap is the faster modern alternative).
- [19:12] A failed build leaves its container in place so it can be inspected (the speaker could not find a way to open a shell in a stopped container).
- [20:33] You can stack your own base image with shared dependencies, for example a Qt set.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep the "no network during build" rule as a CI gate for our own .deb packages | Adapt | Our .deb packages, CI | The idea is good. Our note: sbuild with its unshare backend does it natively in Debian, with no Docker. |
| Cache a ready-made build-dependency layer to speed up repeat builds | Watch | CI on self-hosted runners | Could cut build time. Our note: sbuild with a prepared chroot or tarball does the same. |
| Use whalebuilder itself | Not for us | Image build | House rule: Debian native first. Docker adds an extra layer we do not need. |

## Debian packages, tools and commands named
- whalebuilder (the speaker's own tool; version 0.5 mentioned)
- docker (export, commit, build)
- sbuild, pbuilder, cowbuilder
- debootstrap
- build-essential
- apt-get (update, install -f, dist-upgrade)
- dpkg-buildpackage
- travis.debian.net (named as a similar idea)

## One line from the talk
"It's generally not a good idea to build packages on your working environment."
