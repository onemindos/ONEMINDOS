<!-- SPDX-License-Identifier: Apache-2.0 -->
# Bastidores Debian - Entenda como a distribuição funciona (Debian behind the scenes: how the distribution works)

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=E_uPfFIA81I |
| Event and speaker | MiniDebConf Belo Horizonte 2024 (from the archive link in the transcript header); speaker not stated in the talk |
| Length | 54 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible). The talk is in Portuguese; this summary is in English. About five minutes in the middle (about 28:00 to 33:30) are lost to caption noise. |
| Worth for OneMind | 2 — a friendly beginner tour of how Debian releases and package flow work; good background, no new technique (score checked and kept) |

## The answer first
This is an introduction to Debian for a mixed audience: history, release names, the stable/testing/unstable pipeline, the four archive sections and some usage statistics. It gives OneMind a clear mental model of why a Debian 13 base is calm and why we should pin it. It teaches nothing new about building or updating images.

## What the talk says
- [00:41] Debian was started on 16 August 1993 by one founder, with about six early developers. Today the speaker counts roughly 1,000 official developers and about 2,000 people working directly, plus many unseen helpers who report bugs.
- [03:21] In the current year up to the talk date, about 18,000 package uploads came from 795 people, of whom 463 are official Debian Developers. There are 21 architectures in total (9 official, the rest unofficial). The speaker says RISC-V (riscv64) moved between the official and unofficial lists last year and is still maturing; the transcript does not make clear in which direction (UNCERTAIN). The FreeBSD kernel port was dropped because nobody maintained it.
- [06:07] Debian has no fixed release date. It ships when it is ready: free of known security problems, mature and tested. A plan of 18 months per release was tried and took 24, so releases now come roughly every two years, usually in the first half of odd years. The speaker expects Debian 13 (trixie) in the first half of 2025 and the next one around 2027.
- [15:43] Multiarch arrived with Debian 7: on a system of one architecture you can install and run binaries of another (for example 32-bit programs on a 64-bit machine). The speaker calls Debian the first operating system to do this.
- [18:38] The three suites that matter: unstable (sid), testing, stable. New uploads land only in unstable. After 2 to 5 days without problems they move to testing. When a new stable is cut, testing becomes stable. A package with a critical or security bug is pulled from testing and can stay out for a long time (the speaker saw two years).
- [20:22] Unstable has no security repository; stable has one. Stable takes no new programs, only security updates and fixes for critical bugs.
- [21:11] The speaker warns that unstable and testing are not meant for new, inexperienced users: a package removed from testing for a security bug stays on your machine until you remove it yourself. He uses stable only.
- [23:09] Stable philosophy: do not touch it. Security fixes are taken from upstream and applied as small patches to the version already in stable, never by shipping the new upstream version. Backports exist for newer software, advised for desktops rather than network servers, but they change stable's character.
- [26:16] Archive sections: main (fully free software), contrib, non-free and non-free-firmware. Since the Debian 12 installer, non-free-firmware is offered by default, because most laptops need firmware blobs to work.
- [36:44] Package life: a first-time package waits in a queue checked by the FTP masters (licence review), then a roughly six-hour incoming queue, then unstable. Before a release there is a freeze of 3 to 4 months where moves into testing need the release team's approval.
- [40:52] Build robots (all with women's names) take each uploaded source and build it for every architecture, so the developer does not build and upload every binary.
- [41:46] Statistics: about 127 active derivative distributions come from Debian, far more than any other base. Debian has about 38,000 source packages and roughly 75,000 binary packages across sections. Ubuntu syncs most packages from Debian unchanged. Debian is said to run on the space station, on Google desktops and on lunar rovers, but the speaker calls the rover item unofficial news.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Stay on stable (trixie) for every box, pull security fixes only through Debian's own updates, and avoid testing/unstable in images | Take | Image build, pinned snapshot packages | The talk confirms stable gets only small back-ported fixes, which suits a read-only, reproducible root |
| Enable non-free-firmware in the image build deliberately, and record it in the licence report | Adapt | Hardware support, licence tracking | The talk says Debian 12 and later offer it by default because laptops need it; that our old PCs and Pi boards need it and that it must show in the SBOM is (our note) |
| Do not rebuild every package ourselves; trust Debian's per-architecture build robots and use our own .deb only when Debian has no package | Take | Our own .deb packages, house rule | The talk shows the build-farm work Debian already does for 21 architectures |
| Use the freeze period (3 to 4 months before a release) as the signal to test our image against the coming stable | Watch | Next-major-release plan | The freeze shows when testing is nearly the next stable; using it as our trigger is (our note) |

## Debian packages, tools and commands named
- dpkg (base package installer, from the mid-1990s) and apt (front end, appeared in 1999)
- apt install (binary) and apt source (fetch source code)
- Archive suites: unstable (sid), testing, stable, backports
- Sections: main, contrib, non-free, non-free-firmware
- FTP masters (new-package review), incoming queue, release team
- Debian Edu, Debian Med (examples of derivative flavours)
- UNCERTAIN: the build robots are named with women's names (the buildd system); the transcript renders the name oddly

## One line from the talk
"Ele fica pronto quando ele está pronto." (It is ready when it is ready.)
