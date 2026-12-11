<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian derivatives panel

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=FqOQmnP8qhU |
| Event and speaker | DebConf15 (from the archive link). Panel: Joshua Powers (HLinux, HP), Raphaël Hertzog (Kali Linux), Solveig (Tails), Nolan (Cumulus Linux), Matthias Klumpp (Tanglu), Adrian (Rescatux). Moderator not named. |
| Length | 42 min |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 4 — six real Debian-based distros on why they derive, what they change, and how they keep from flooding Debian with their bugs |

## The answer first
OneMind is a Debian derivative, and this panel is six teams who already walked that road. Most of them say: take Debian as it is and add only a small set of your own packages. Send fixes back upstream. Mark clearly which packages you changed. Kali tests its add-ons every day.
Most useful step: put a OneMind tag in the version of every package we change (only those), and send our users' bug reports to us, not to Debian.

## What the talk says
- [00:00] Introductions. HLinux is HP's cloud derivative with a custom kernel. Kali is a security-testing distro on Debian testing. Tails is a privacy live system. Cumulus runs on network switches. Tanglu is a desktop distro with a fixed time-based release. Rescatux is a point-and-click rescue live CD. Mirantis OpenStack, Proxmox, SteamOS and others are in the audience.
- [02:15] Tanglu says it wants to try new ideas such as atomic upgrades (an update that fully applies or not at all) and a much simpler installer. It also admits that its faster pace means it sometimes does not update copyright files (14:55 to 15:35).
- [04:43] Why Debian: strong quality checks, a tradition of helping derivatives, a clear line between free and non-free licences (HP cites this for customers), support for many CPU types, and packages that fit together well. Kali can then focus on its own small package set.
- [08:01] Kali moved from stable to testing for faster feedback, at the cost of more frequent breakage.
- [09:46] Why a derivative and not just Debian: Tails must be a live system for privacy. Kali ships tools whose licences fail the DFSG (Debian's free software rules) and bundles Ruby gems Debian would not accept, and its sponsor wants a brand. Tanglu wants a time-based release cycle and opinionated defaults.
- [12:54] HLinux tries to consume Debian whole and push fixes back. After a stable release it carries "foreign packages" (newer extra packages) and a newer kernel with drivers. Cumulus is on stable with a three-month release, contributes upstream, and picks fixes up in the next stable.
- [17:45] Architectures and knowing what breaks. Tanglu rebuilds everything from Debian and runs QA tools. Cumulus patches only a few networking packages heavily (Quagga, the kernel, STP), so it can test them all. Kali runs its own britney (the tool that checks dependencies before packages move) and a daily Jenkins job that installs all its meta-packages.
- [22:51] In five years: HLinux wants to stay close to Debian and use the Debian name. Cumulus hopes closed switch software will look as dated as a mainframe. Tanglu hopes to grow and maybe reach phones. Rescatux hopes to become a Debian "blend" (an official Debian flavour). Tails wants more hardening and maybe ARM.
- [27:00] Bug reports: does anyone redirect reportbug (Debian's bug filing tool)? Tails ships no reportbug. Users send encrypted reports with WhisperBack, and the team sorts them and forwards upstream.
- [28:39] HLinux first added its name to every package version. It then kept the tag only on packages it actually changed, so Debian can tell at a glance whose problem a bug is.
- [29:57] Kali: users sometimes file bugs to Debian by mistake. reportbug could read the bug link in the dpkg vendor (origins) file and point users there instead. Nobody has built that yet (our reading).
- [31:17] One derivative (speaker unclear, Cumulus or HLinux, UNCERTAIN) has a support team and its own tracker, sends patches upstream, and carries backports until they land. Tanglu's tracker has an "upstream bug" field linking to Debian's bug.
- [34:19] What Debian could do better. Warn before uploads that break other packages; experimental exists for that. Reproducible builds. Clearer trademark rules so products can say "Debian". A faster path to new features than stable, where backports is the answer. Think twice before removing packages derivatives use. Better communication with derivatives.
- [39:49] Tanglu: Debian's infrastructure tools hard-code suite names, which it patches out. It loves when a maintainer makes a derivative change conditional at build time, so rebuilding on Tanglu gives Tanglu behaviour and Debian keeps the old one.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Add a OneMind version tag only to packages we rebuild or change; ship unchanged Debian packages as they are | Take | Our .deb packages, image build | HLinux's lesson: tag what you touch, so bugs land with the right team |
| Ship a dpkg vendor (origins) file for OneMind with our bug URL, plus BUG_REPORT_URL in os-release (our note) | Take | Base image, rootfs | Lets tools and users find our tracker instead of Debian's; I did not find an origins file in the repo |
| Send user bug reports through our own channel; we forward upstream when it is Debian's bug | Take | Support flow, recovery kit, desktop | Tails and Cumulus both filter reports before Debian sees them |
| Install all our meta-packages and kits from scratch daily in CI | Take | CI, QEMU batteries, Market kits | Kali catches install-script breakage early this way |
| Stay on stable (trixie) and use Debian backports for newer pieces before carrying our own | Adapt — we already pin trixie snapshots | Image base, kernel | Panel shows testing-based derivatives break more often |
| Keep a DFSG/non-free licence line and show it to customers | Take — we already track DFSG and flag AGPL | Licence tracking, SBOM | HP names this a key reason it chose Debian |
| Ask Debian maintainers to make OneMind changes build-time conditional on the vendor (dpkg-vendor) (our note) | Watch | Upstream relations | Lets us drop patches we carry; Tanglu praises this |

## Debian packages, tools and commands named
- dpkg — Debian package tool — in Debian
- dpkg vendor (origins) file — holds a distro's name and bug link — talk says it already exists in dpkg
- reportbug — Debian's bug filing tool — in Debian; no derivative redirect then
- britney — checks dependencies before packages move to testing — Kali runs its own
- jenkins — CI server; Kali installs all meta-packages daily — talk does not say
- WhisperBack — Tails tool for encrypted bug reports
- backports — Debian's newer packages for stable — Debian service
- experimental — Debian suite for risky uploads
- Debian Live (live-build) — tools for live images; Rescatux files improvements there (our reading)
- 3.0 source format — modern Debian source package format; helps automatic rebuilds
- Quagga, STP, kernel — networking packages Cumulus patches
- python-mock, sqlalchemy — packages whose uploads broke OpenStack builds
- UDD/DAK — Debian infrastructure; talk says "Duck", likely dak (UNCERTAIN), has hard-coded suite names

## Open questions and things to verify
- From 2015. Several of these distros (HLinux, Tanglu) have since ended (our note); their lessons still hold.
- Whether reportbug now honours the dpkg origins bug URL for derivatives (our note: check current reportbug).
- Current Debian trademark rules for saying "based on Debian" in a product name (our note).
- The infrastructure tool Tanglu patches is heard as "Duck"; most likely dak, the archive kit (UNCERTAIN).
- Moderator and some surnames are not given; Solveig, Nolan and Adrian are first names only.
- Which of our patched Debian packages could go upstream instead of being carried (our note).
- Whether to register OneMind on the Debian derivatives census so Debian knows which packages we rely on (our note).
- How a daily install test of all kits fits our CI budget (our note).
- Whether any panel member's daily install job tested upgrades or only fresh installs; the talk does not say.

## One line from the talk
"In general Debian is a great upstream so thank you."
