<!-- SPDX-License-Identifier: Apache-2.0 -->
# Kali Linux's Experience of a Derivative Tracking Debian Testing

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=E-rs7OXH7Ls |
| Event and speaker | DebConf16 (from the archive link in the transcript header). Speaker introduced as Raphaël Hertzog (heard as "Raphael Hatzog"), a long-time Debian developer who works as a consultant for the company behind Kali |
| Length | 49 minutes |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 4 — a full, honest map of how a small team runs a Debian-based OS: which packages they had to change, how they test, and what hurts |

## The answer first

Kali is a Debian-based OS made by a small team, like ours. This talk lists exactly what they built: their own package repository, about 400 packages of their own, a short list of Debian packages they had to change, and four kinds of automated tests.
The most useful thing for OneMind is the checklist of "what a derivative must touch" and the four tests. We should compare both with what we do.
One big difference: Kali follows Debian "testing" (changes every day) and suffers for it. We follow Debian 13 stable from pinned snapshots, which avoids most of the pain described in the second half.

## What the talk says

- [01:10] Kali is a Debian derivative (an OS built on top of Debian) created in 2013 for security testing. It replaced an earlier, less clean system called BackTrack. A security company funds it as both its toolbox and its marketing.
- [02:40] Each image release gets over 100,000 downloads. Many makers of security tools develop on Kali, so their tools tend to work there. It shows that Debian testing can be given to ordinary users.
- [05:40] Infrastructure: one private machine holds the package repository, a public copy feeds the mirrors, and a redirector (MirrorBrain) sends each user to a nearby working mirror. Four build servers, one test server, one management server.
- [07:20] Servers are set up with SaltStack (a tool that configures machines from recipes). Its event feature lets one machine tell another that something finished, for example that the daily image is ready to download.
- [09:30] The repository is managed with reprepro. Builds are handed to rebuildd, a very simple build queue with one builder per processor type. That is enough because Debian's ready-built packages are used unchanged and only about 400 packages are Kali's own.
- [15:20] Images are built with live-build, both daily and for releases. Kali promised to keep live-build alive in Debian because its replacement lacked features.
- [17:20] How a release is made: Kali's own packages go into "kali-dev-only". That is combined with a plain copy of Debian testing, with Kali's version winning. Then Britney (Debian's tool that only lets through a set of packages that can all be installed together) produces "kali-rolling", the version users get.
- [18:45] Metapackages (empty packages that only pull in a list of others) define the default system and topic sets. One metapackage pulls in everything and is used for testing.
- [21:40] Kali-only packages: default settings, a menu, root login tweaks, the metapackages, and the key that signs the repository.
- [23:00] Debian packages they had to change: base-files (so the system identifies as Kali), desktop-base and the installer theme (branding), a few GNOME pieces, the kernel (one wireless patch), init-system-helpers (so services are off by default), the Debian installer (a built-in answers file, the right signing key, the default host name), debootstrap and a data package heard as "Debian series" (UNCERTAIN, probably distro-info-data) so tools know the Kali release name, and live-build (UEFI boot; the patch was sent to Debian but never applied).
- [25:00] The cleaner way to keep services off by default is systemd "preset" files. Kali helped make Debian's packaging helper honour presets, but it only works for packages that ship systemd units.
- [27:40] Packaging is done in git with git-buildpackage. For a changed Debian package they keep an untouched "debian" branch and merge it into the "kali" branch.
- [29:45] Four test jobs run in Jenkins: install every metapackage in a minimal system; upgrade from the last snapshot to today; build the image; install from the image (described as a shallow test). They would like autopkgtest (Debian's per-package test system) results to block bad packages, but that was not in place.
- [30:05] The metapackage install test is the one that breaks most often, usually because a Kali package needs a rebuild or Debian removed a package. Although Kali is a rolling release, it takes a snapshot every four to six months, and the upgrade test starts from the last one.
- [32:30] Tool pain: reprepro cannot take Britney's output directly, cannot keep deleted files for a few days (mirrors then return errors), and cannot cope when Kali and Debian ship different files for the same upstream version.
- [36:15] Kali sometimes has to package a new upstream version before Debian does, mostly because the Debian maintainer is inactive. Part of their answer is to do that work inside Debian, in a new team (pkg-security), so the fork is not needed.
- [37:00] Pain from following testing: packages Kali depends on get removed from testing (serious bugs left unfixed, quality clean-ups, or to finish a large change). Half-finished changes leave combinations nobody tested. New kernels bring regressions.
- [42:20] Wishes: Debian developers and the release team should treat testing as something real users run; a way to see whether a Debian-wide change affects Kali; a container-style bundle format for messy applications; more volunteers for the new pkg-security team.
- [46:50] From the audience: wallpaper and installer pictures can be changed without changing desktop-base, as Debian Edu does. Only Ubuntu shows on Debian's package tracker because no other derivative supplied data; Kali runs its own tracker to compare its packages with Debian's.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Stay on pinned Debian 13 stable snapshots; do not follow testing | Take (we already do this) | Image build (snapshot.debian.org pins) | Nearly every problem in the second half comes from following testing. A small team should not carry that. |
| Write our own "what we change from Debian" list and compare with Kali's | Adapt | os/ image layers, own .deb packages | Kali's list is a ready checklist: system identity, branding, service defaults, signing key, kernel. Each item should be a setting or our own package, not a changed Debian package. |
| Use systemd preset files to decide which services start by default | Take | Image layers, role profiles (hub, worker, leaf) | Debian-native and declarative. (our note) Confirm how our image enables services today and move any hand-made links to a preset file. |
| Add an "upgrade from the last release" test to the boot battery if it is not there | Take | QEMU battery (T1–T5), RAUC updates | Kali treats it as one of four core tests. For us: install the previous signed release, update, check health. (our note) Confirm what the battery already covers. |
| Use one metapackage per role and an "everything" metapackage for tests | Adapt | Own .deb packages, kits | One place lists what a role contains; the "everything" set catches conflicts early. |
| If we host our own package repository, know reprepro's limits; consider keeping removed files for a few days | Watch | Kit and package repository | Kali needed workarounds for deleted files and for clashing source files. (our note) aptly is the other Debian-native choice; compare before choosing. |
| Brand without changing Debian packages (the Debian Edu artwork method) | Take | Wayland desktop, greetd, installer look | The audience pointed out no changed package is needed. |
| Britney, MirrorBrain, rebuildd, SaltStack mirror network | Not for us | — | These solve a daily-changing public distribution with world-wide mirrors. We ship signed images through RAUC and TUF. |

## Debian packages, tools and commands named

- reprepro — manages a package repository — in Debian
- britney — picks a set of packages that install together; used for Debian testing — Debian infrastructure tool
- rebuildd — simple build queue — described as a Debian package
- sbuild, schroot, debootstrap — build packages in clean minimal systems — Debian tools
- live-build — builds live and installer images — in Debian; live-wrapper was its lighter replacement at the time
- git-buildpackage, pristine-tar, dpkg-mergechangelogs, debhelper (`dh`) — the packaging workflow — Debian tools
- SaltStack — configuration management — used by Kali; Debian status not stated
- MirrorBrain — mirror redirector (Apache module with PostgreSQL) — said to be not yet in Debian
- ftpsync / archvsync — Debian's mirror sync scripts — Debian tool
- Jenkins — test job runner — Debian status not stated
- autopkgtest — per-package tests — Debian tool; wished for, not yet used by Kali
- how-can-i-help — lists packages needing help, including ones about to be removed — Debian tool
- reportbug — Debian's bug reporting tool; sends reports to Debian even on a derivative
- base-files, desktop-base, rootskel-gtk, init-system-helpers (update-rc.d), debian-installer, debootstrap, live-build, linux, and probably distro-info-data (UNCERTAIN) — Debian packages Kali changes
- nginx, rsync — serve and copy the archive
- Mantis — public bug tracker used by Kali (UNCERTAIN, heard as "Montice")
- Flatpak, Snappy and a third heard as "Sunstorm" (UNCERTAIN, probably Sandstorm) — bundle formats named as a wish

## Open questions and things to verify

- How does our image set the system identity (`/etc/os-release`) and service defaults today — by settings, or by touching Debian files? (our note)
- Does our battery include an update from the previous release, and a test that every role's package set installs cleanly? (our note)
- The talk is from 2016. (our note) Britney has since gained autopkgtest gating in Debian, and live-build is maintained again; verify before quoting the talk's state.
- UNCERTAIN: the speaker's own company name was garbled in the transcript.
- UNCERTAIN: two installer components were named; one heard as "net-retriever", the second not clearly heard.
- UNCERTAIN: the number of ARM build servers; the transcript says four build servers in total.

## One line from the talk

"what we would like is that Debian, in general, cares more about testing"
