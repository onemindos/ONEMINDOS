<!-- SPDX-License-Identifier: Apache-2.0 -->
# Why Debian Container?

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=smRpZKZSMSg |
| Event and speaker | MiniDebConf Belo Horizonte 2024 (from the archive link in the transcript header); speaker gives his name as Daniel Pimentel. The talk is in Portuguese (Brazil); this is an English summary. |
| Length | 39 min |
| Area | cont |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — supports using Debian slim images for Market apps because of glibc compatibility, but the benchmark is a toy and the numbers are unclear |

## The answer first
The speaker argues that Debian is a good base for container images, not only Alpine. His strongest points are practical: Debian uses glibc (the standard C library) so compiled software just works, it has a huge package set, and its slim images are small enough. His speed test is a tiny demo, so we should not rely on its numbers.

## What the talk says
- [00:08] Goal: compare Debian and Alpine as container bases, not to say one is better. The speaker calls it an introductory talk with a small benchmark.
- [07:41] Short background: virtualization boots a full guest system; containers share the host kernel and isolate only processes, which saves memory and gives better performance. He mentions Kubernetes keeps apps up by starting new pods when one dies.
- [10:06] Older isolation ideas (Docker's ecosystem points at 15:13): chroot (on Debian built with debootstrap), BSD jails, language tools like Python venv, and LXC/LXD. He says Docker won because of its ecosystem: layered images, a public registry, versioned images, easy sharing.
- [15:33] Docker layered images let you build in a heavy intermediate image (for example with the GCC compiler) and ship a final image with minimal dependencies.
- [07:00] He says Debian has the widest official hardware support of the distributions he looked at (over 10 kinds) and over 60,000 packages, many of them outdated.
- [18:14] He found over 10,000 Debian images on Docker Hub (quick search, not compared with others). He notes Docker's own apt repository gives newer Docker than Debian's package, including the compose plugin.
- [19:53] The test: the same small Python/Flask page, one built on the Debian "slim" Bookworm Python image and one on Alpine, load-tested with the wrk HTTP tool at different thread, connection and time settings.
- [24:56] Result as he reports it: with few connections Alpine did a little better on delay; with many connections and longer runs Debian showed lower delay, and requests per second were about even. The spoken percentages are confusing, so exact numbers are UNCERTAIN. He admits it is a hello-world app and plans a more real test.
- [30:20] Why Debian anyway: glibc compatibility (his team compiles C++ and must match other containers; Alpine uses musl), stability, 60,000+ packages, runs on servers, embedded and desktop, and the community.
- [34:30] In Q and A: image size was 72 MB for Alpine versus 145 MB for Debian for the same app. A listener points out the test may mostly compare glibc against musl. He has not done profiling or flame graphs.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Prefer Debian slim as the default base for our own Market app images (our note: use the trixie slim image to match our OS, not bookworm as in the talk) | Take | k3s Market apps, our own kits | Talk: glibc compatibility is his main real argument; Debian-native-first and security tracking are our note |
| Do not use the benchmark to make decisions; if size matters on small boxes, measure our own apps (the talk shows Debian roughly twice the size) | Watch | Image size on Pi and old PCs | Toy test, unclear numbers |
| Do not add Docker's own apt repository (our note) | Not for us | Image build, supply chain | Talk's advice is for Docker users; our runtime is k3s with pinned Debian snapshots, and it would add an outside signing key |

## Debian packages, tools and commands named
- debootstrap, chroot
- docker, docker compose plugin, Docker Hub
- lxc, lxd
- python 3.12 slim (Bookworm), flask, cProfile
- wrk (HTTP benchmark tool)
- glibc versus musl, systemd
- GNU Guix (the speaker packages for it), neovim
- Kubernetes (pods)

## One line from the talk
No direct quote used (talk is in Portuguese and the captions are rough); the opening idea is that this is a comparison, not a contest.
