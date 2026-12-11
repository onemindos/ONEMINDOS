<!-- SPDX-License-Identifier: Apache-2.0 -->
# DUE - A container manager for building things that aren't Debianized (and things that are)

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=O41s5WHjrtk |
| Event and speaker | DebConf20 (from the archive address in the transcript header); speaker introduces himself as Alex Doyle, a build tools engineer |
| Length | 22 min |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 1 — a Docker wrapper for ad-hoc builds; we already build images with pinned, reproducible tooling |

## The answer first
DUE ("Dedicated User Environment") is a small bash tool that wraps Docker so you can quickly get a build container for any Debian release, or for things that are not Debian packages at all. It is a developer convenience. It gives OneMind little: our image build is already pinned and reproducible, and a Docker wrapper is not part of that.

## What the talk says
- [01:00] The speaker (Alex Doyle) is a build tools engineer on Cumulus Linux, a Debian derivative (releases based on Debian 8 and 10), and works on ONIE (the transcript writes "ONI"; UNCERTAIN spelling), an open source install environment for network switches. DUE grew out of building packages for several Debian releases. His employer allowed it to be open sourced.
- [03:45] Debian makes building easy because it has three fixed steps: get the source, install the build dependencies with apt, build with the standard packaging tools. Non-Debian software leaves the user to make their own build environment.
- [04:47] Docker (a tool that runs programs in isolated "containers" from saved "images") can do this, but it takes a lot of typing and is closer to a programming language than an app.
- [06:29] DUE stores defaults for creating and running such containers, so the same setup can be repeated with small variations (another release, another apt sources list).
- [07:25] Demo: building the "watchdog" package for Debian 10 from an Ubuntu 18 host. DUE pulls a Debian image, adds helpers, and starts a container. The home directory is mounted and a matching user ID is created, so built files land on the host owned by the user [10:33].
- [14:17] Templates are plain directories: a config file, a file tree copied into the image, a default build script, and pre-install and post-install steps. A Debian-package template and an ONIE template are shown; the ONIE one adds backports and builds extra tools from GitHub.
- [19:49] DUE is written in bash on purpose, to be easy to read and change. [01:54] It was being packaged for Debian with a Debian developer's help; in the Q and A [20:48] he hoped for a few weeks.
- [21:19] Q and A: it overlaps with sbuild but has a wider scope. Other CPU types run through QEMU emulation, which is not true cross-compiling. It is hard-coded for Debian-style package commands.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep our mmdebstrap-style pinned build; do not add a Docker build wrapper | Not for us | Image build | We already have a reproducible chroot-based build; containers add a second moving part |
| Reuse the idea of one "build environment definition" per target (release, sources list) | Watch | CI build runners | Could help for building our own .deb packages for trixie from a laptop (our note: sbuild or debci tooling in Debian already does this) |

## Debian packages, tools and commands named
- apt, dpkg-buildpackage, apt-get source, apt-get build-dep
- Docker, Docker Hub, Dockerfile
- sbuild (mentioned in a question)
- QEMU user emulation (for other CPU types)
- watchdog (the example package)

## One line from the talk
"Why is building for Debian easy?"
