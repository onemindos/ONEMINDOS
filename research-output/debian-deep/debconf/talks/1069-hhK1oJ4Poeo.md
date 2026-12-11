<!-- SPDX-License-Identifier: Apache-2.0 -->
# Scaling piuparts.debian.org to multiple architectures

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=hhK1oJ4Poeo |
| Event and speaker | The speaker is the long-time maintainer of the piuparts service. The name is not stated in the talk. Another developer is named as doing most of the code work. The event is not stated in the talk (the archive link in the header points to DebConf17). |
| Length | 14 min |
| Area | test |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — piuparts is a ready Debian tool for checking our own .deb packages; the arm64 point matters for our boards |

## The answer first
piuparts installs a package into a clean chroot, then upgrades, removes and purges it, and checks the system is left clean. Debian runs it on every package, but only on amd64. OneMind can run the same tool on our own .debs, and should do so on arm64 as well.

## What the talk says
- [00:24] The speaker's view: Debian policy should be followed strictly. A package that needs to be "special" is probably buggy. Of about 20,000 source packages, only 30-50 are truly special.
- [01:12] The service started in 2009 (the tool itself in 2007). It holds almost 700,000 logs from 54,000 packages in 28 suites at the end of 2016, and now 47 suites. About 10 million tests ran in five years.
- [02:32] What it is: a test of install, upgrade, removal and purge, checking the system is the same afterwards. It uses only apt-get (not aptitude) and only chroots, not full systems. Bugs are filed by hand from templates. The code is a small Python code base.
- [03:47] It tests many suite combinations: stable to testing to unstable upgrades, backports, proposed updates. All of this runs on amd64 only, and has for ten years.
- [04:21] Multi-architecture support in the master was wanted for ten years but never built. The new idea: just run two masters, each with its own workers, on real i386, armhf or similar machines. Pages would be duplicated without links between them at first. The speaker would favour testing arm64 or armhf first.
- [06:00] Scale limits: the report job takes 12 hours and runs twice a day (the speaker then says "once a day"; UNCERTAIN which), and it renders 700,000 web pages. Ideas: split the report into parallel parts, skip very old suites, and store results in a database so pages are built on demand.
- [07:25] Missing isolation: tests run in a chroot with network and host process access, and have killed the host's backup job. Namespaces or KVM would fix it.
- [09:03] The release team uses the results to block testing migration, but only for regressions and only for the testing suite. Failures are reported as bug reports. Upgrades from stable to testing to unstable are tested too [10:04].
- [12:27] Asked about other architectures: the speaker expects mostly the same source-level problems, plus some install failures from broken builds or missing dependencies. [12:50] Multi-arch installs are not tested yet; co-installability can be checked with other tools.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Run piuparts on every .deb we build (install, upgrade, remove, purge) as a CI gate | Take | Our own .deb packages, CI | It is Debian-native and tests install, upgrade, remove and purge. (our note) That should also catch leftover files that would trouble A/B updates and clean removal. |
| Run the same piuparts check on an arm64 runner or QEMU arm64, not only amd64 | Adapt | Raspberry Pi 5 and Jetson images | The talk says Debian's own piuparts service has run only on amd64 for ten years, so (our note) we would find our own arm64 gaps. |
| Run piuparts inside a throwaway VM or namespace, not a bare chroot | Adapt | Self-hosted runners | The talk shows chroot tests can disturb the host. |

## Debian packages, tools and commands named
- piuparts (and piuparts report, piuparts master and slaves)
- apt-get (aptitude named as not used)
- chroot, kernel namespaces, KVM
- britney (testing migration; spelling UNCERTAIN)
- dose tools (co-installability checks; spelling UNCERTAIN)
- reproducible builds (mentioned in questions)
- Nagios (the admins' alerts)

## One line from the talk
"If any package is a special snowflake, it's probably buggy and needs to be fixed."
