<!-- SPDX-License-Identifier: Apache-2.0 -->
# Advancing container support in Debian

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=i2dWlRMg6B8 |
| Event and speaker | DebConf16 (from the archive link in the header). Speaker introduced as Tim Potter, who says he works at HP |
| Length | 19 min |
| Area | cont |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — dated 2016 overview of containers and Docker packaging; confirms the Go packaging burden but we are past it |

## The answer first
A beginner talk on what containers are and why Debian should package Docker and Kubernetes properly. It gives background only. (Our note: Debian packaging of container tools has moved on since 2016, and our box uses k3s, so there is little to act on beyond the idea of a stable host with separate guests.)

## What the talk says
- [00:34] Containers are light virtualisation at the process level, built from two kernel features: control groups (limits on CPU, memory, I/O) and namespaces (separate views of processes, network, mounts, users, host name).
- [03:09] History: OpenVZ and Linux-VServer, then LXC, then Docker, which added easy tools and a shared image registry rather than new technology.
- [08:46] He argues Debian loses new users because its container support is weak, yet Debian stable is a great stable host while guests can be anything.
- [10:50] Docker came as a vendor binary package. The room objected: nobody knows what source it was built from. The goal was Docker in Debian main.
- [11:36] Status then: old Docker (1.6) in stable backports, 1.8.3 in testing, 1.11.2 just uploaded to unstable. New upstream versions every couple of months bring more dependencies to package, and new things cannot go into stable, so backports are used.
- [12:45] Kubernetes was only in experimental; rkt (Rocket) was in testing and unstable. Almost all container software is written in Go.
- [15:19] The Go packaging team had 55 members, with a small core on Docker.
- [16:03] Q&A: asked if gccgo could build the container tools, since the main Go compiler covers fewer CPU architectures (SPARC64 was named). He said gccgo is not the Go community's preferred compiler, and bootstrapping Go 1.5 on ARM with it was hard; he believed everything was built with the main Go.
- [17:02] Go upstream wanted to drop old PowerPC big-endian support; the speaker said he talked them out of it. Debian depends on upstream Go here, and few packagers know Go deeply.
- [18:04] Debian images on Docker Hub were built by some Debian developers; the trademark team wants verification before calling any image official.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep a stable Debian host and run apps as containers | Take | k3s Market apps | Matches our design: host is read-only and stable, apps change on top |
| Prefer Debian-packaged container runtime over vendor binaries | Adapt | Image build, SBOM | The talk's objection was that a vendor binary has no known source; (our note) trixie ships containerd and runc |
| Check Go architecture support for arm64 and other boards | Watch | Go daemon and CLI | Architecture coverage was the Go worry in the Q&A (our note: arm64 is well supported by Go today) |

## Debian packages, tools and commands named
Docker, Kubernetes, rkt (Rocket), LXC, OpenVZ, Linux-VServer, Go (golang), gccgo, `docker pull` (these are projects named in the talk; exact Debian package names were not stated)

## One line from the talk
No direct quote used.
