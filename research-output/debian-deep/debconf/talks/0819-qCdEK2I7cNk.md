<!-- SPDX-License-Identifier: Apache-2.0 -->
# Building Medical Devices with Debian

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=qCdEK2I7cNk |
| Event and speaker | DebConf19 (from the archive link). Andre Roth and Lars Schmoll (spelling UNCERTAIN), software architects at Roche Diagnostics. |
| Length | 39 |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 4 — a real company shipping long-life, offline, field-upgradable devices on pure Debian; close to our box and full of habits we can copy |

## The answer first
Roche builds medical instruments on Debian and must be able to rebuild the exact same software 15 years later,
update devices in the field (sometimes offline), and hand regulators a full record of what is inside. They built
a tool, Molior, around sbuild, aptly and debootstrap, and released it as open source at this talk. For OneMind
the value is the playbook, not the tool: frozen local mirrors, our own packages in our own APT repository,
configuration done through packages (not hand edits), an offline upgrade archive, and a "regulatory bundle"
per image. The single most useful thing: produce, for every OneMind image, a bundle like theirs (package list
with versions, licences, kernel config, security scan, dependency tree), which maps straight onto our SBOM work.

## What the talk says
- [02:01] Medical devices take years to build and live a long time. Software must be reproducible, and devices
  must be upgradable in the field for cybersecurity.
- [02:33] Devices run 32-bit Intel (older), 64-bit Intel and ARM (newer), on Debian releases from wheezy to buster.
- [03:22] In the past: a stock Debian root filesystem plus their app on top, and every update was a full
  reinstall. Now they build the whole product as Debian packages, so APT can do partial updates.
- [04:43] Building for several architectures needs a build node per architecture (so unit tests run natively).
  Architecture "all" packages (like header packages) build once. Each Debian release needs its own chroot
  (an isolated build root) and its own APT repository.
- [06:24] Their build system, Molior, automates sbuild (builds a package in a clean minimal chroot with only its
  build dependencies), uses aptly (manages APT repositories, mirrors, snapshots, signing) and debootstrap
  (creates a minimal Debian root) for deployments. It was announced as open source here.
- [07:36] Molior turns Git repositories into Debian packages and APT repositories, and makes upgradable
  deployments. The speakers stress it does not hide complexity; Debian knowledge is needed.
- [11:16] Step one is always a local mirror: they cannot trust internet repositories to stay the same for 15
  years. A stretch amd64 mirror took about 70 GB and one to two hours. GPG keys verify the source mirror.
- [13:43] Molior also publishes ready-made debootstrap minbase roots and sbuild chroots so each build does not
  redo debootstrap.
- [16:14] The product is one top-level Debian package whose dependencies pull in everything. Its postinst
  (script run after install) adds users and settings. debconf answers (preset install questions, here the
  locale) are set in the preinst of a second package that the main one pre-depends on.
- [19:45] A molior-tools "create release" step writes signed Git commits into debian/changelog and tags the
  version; the build then makes a source package, the build node checks its signature and runs sbuild, and the
  result is signed into the APT repository.
- [21:54] A deploy config file sets disk layout and filesystems; "molior deploy" builds an ISO installer in
  minutes. Other outputs: SD card images (for example Raspberry Pi), VirtualBox, LXD and Docker containers,
  a plain rootfs directory, and an offline upgrade archive that holds only changed packages and acts as an APT source.
- [24:23] To change system files they use Debian packaging tricks: divert/"displace" and "hide" (from
  config-package-dev, our reading), debian/links and debian/dirs. Goal: no modified files on the device, checked
  with debsums, so unattended field upgrades stay safe.
- [25:35] Real example: one ARM core, 256 MB RAM, 512 MB flash; 40 developers in 5 teams on 3 sites. Mirrors:
  stretch, Debian LTS, the project, proprietary extras such as Mono. Deployments include Docker images for
  suppliers, dev/test/production SD images and a migration archive.
- [28:54] The regulatory bundle: installed package list with versions, changelogs and licence info, kernel
  config, a Debian security scan, a dependency tree made with debtree, and the full rootfs for analysis.
- [29:33] Scale: about 24,000 packages built in a year; about 20 mirrors, including point releases like 9.3 and
  9.4, because their C++ code might stop working between point releases.
- [26:58] Their device mixes Debian with proprietary packages (printer drivers, security and connectivity parts)
  and device-specific kernel, u-boot and drivers. Contract work cannot always be released; they push for open
  source where they can and funded improvements to aptly (said at 33:14).
- [31:36] Q&A: FAI (Fully Automatic Installation) was suggested; they needed offline devices. They mirror
  backports too, and say snap or Flatpak outputs are possible via plugins.
- [37:34] Debian buster had Qt 5.11 but they needed the long-term 5.12, so they packaged it themselves, partly
  from Debian experimental; Molior lets them do that.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Freeze inputs to a fixed point in time | Take | Image build | We already do this with pinned snapshot.debian.org (our note); Roche shows why it matters (they say code could break between point releases) |
| Ship a per-image "evidence bundle": package list, licences, kernel config, debsecan report, debtree graph | Adapt | SBOM, licence gate, release | The talk lists a "Debian security scan"; we already make an SBOM and a debsecan report (our note); add kernel config and dependency graph to the same bundle |
| Build our own .debs with sbuild in clean chroots and publish via one signed APT repo | Take | Our .deb packages | Our plan already names a reprepro repo; sbuild gives clean, repeatable builds (our note) |
| Offline upgrade archive (only changed packages, usable as an APT source) | Adapt | Offline packs, kits | Same idea as our offline packs; for the base OS we use RAUC images instead (our note) |
| Configure through packages (postinst, debconf preseed via a pre-depended package, dpkg-divert) not hand edits | Take | Our config packages | Keeps upgrades clean; read-only root already blocks hand edits on the box (our note) |
| Use debsums in CI to prove no shipped file differs from its package | Take | Image build, CVE gate | Cheap integrity check; debsums is already in our native plan (our note) |
| Mirror third-party APT repos we depend on | Watch | Market, kits | Outside repos vanish or change; local copies keep builds possible |
| Adopt Molior itself | Not for us | — | The speakers say it is not a finished product and Debian knowledge is required; its web UI and build nodes are more than we need (our note) |

## Debian packages, tools and commands named
- Molior and molior-tools — Roche's Debian build and deploy system — open-sourced at the talk; Debian status not stated
- sbuild — clean-chroot package builder — Debian tool
- schroot ("secure change route") — chroot manager used by sbuild — Debian tool
- aptly — APT repository and mirror manager with snapshots and signing — Debian tool
- apt-cacher-ng — caching APT proxy — Debian tool
- debootstrap (minbase variant) — builds a minimal Debian root — Debian tool
- dpkg-buildpackage — builds source and binary packages — Debian tool
- debconf, debconf-set-selections — install-question answers — Debian tools
- debsums — checks installed files against package checksums — Debian tool
- debtree — draws package dependency graphs — Debian tool
- config-package-dev "displace"/"hide" — UNCERTAIN; the talk only says "displace" and "hide"
- figlet, lolcat — text art tools used in the demo — Debian packages
- FAI — Fully Automatic Installation — Debian tool (suggested in Q&A)
- Qt 5.12, protobuf, googletest/googlemock, Mono, u-boot — other software named

## Open questions and things to verify
- Is Molior still maintained today, and is any of it packaged in Debian? Not stated (talk is 2019).
- "Displace" and "hide" most likely come from config-package-dev; the talk does not name the package. UNCERTAIN.
- How they handle signing keys and secure boot is not covered at all.
- Their offline upgrade uses APT on a writable system; our root is read-only with A/B images, so only the
  idea transfers to kits and packs, not the mechanism (our note).
- Speaker surname spelling (Schmoll/Schmal) and the town (Rotkreuz) are UNCERTAIN.

## One line from the talk
"in 15 years we can still build the same software" (the reason for local mirrors).
