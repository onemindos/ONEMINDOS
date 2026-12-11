<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian Stable Release Management

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=CTvJzgw3E0U |
| Event and speaker | The recording's archive entry places it at DebConf7 (2007). A discussion session (BoF) led by Andreas Barth (heard as "Andy Bart"), one of the two stable release managers. Others who speak or are named: Frans (installer team; likely Frans Pop, UNCERTAIN), Dan of the kernel team (likely Dann Frazier, UNCERTAIN), Luk (heard as "Alouk"), Steve, Wouter, two visitors from Nokia, "Frankie" (formerly of the volatile archive), and Zobel relayed from IRC (likely Martin Zobel-Helas, UNCERTAIN). |
| Length | 54 minutes |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — rambling and dated, but its rules for what goes into a stable update map straight onto our update channels |

## The answer first

This is an open working session on how Debian updates an already-released version (a "point release"). Its useful core is short: every change to stable is judged by risk against benefit, changes wait in a public staging area (proposed-updates) where brave users test them first, and a point release is only clean when every architecture is built. For OneMind, the single most useful thing is to adopt Debian's rule in writing for our A/B updates: the riskier a change, the more serious the problem it must fix, and every update sits in a public "candidate" channel before it reaches everyone.

## What the talk says

- [00:00] The planned talk becomes a BoF (an open discussion) because the stable release team has many open topics. Andreas introduces the team and guests, including two Nokia engineers who came to listen.
- [03:40] How a stable update works: a maintainer first asks the stable release team, then uploads; the upload waits in a holding area where the team accepts, rejects or asks for another try. Accepted packages go to the "proposed-updates" suite, and at each point release they move into stable and the install images are regenerated.
- [04:42] A kernel update usually forces a matching installer update as well.
- [05:04] The policy side: the top goal is that nothing breaks for people running stable. Security fixes may be accepted even if they are unpleasant (a sudo update that broke configurations is the example he did not like). Harmless but helpful fixes, like adding new PCI IDs (hardware identifiers) to the kernel, are fine.
- [06:39] The rule: the higher the risk of a change, the more important the bug it fixes must be. Disagreements go to the debian-release mailing list.
- [07:39] Frans corrects him: the installer now installs whatever kernel the kernel meta-packages (small packages that point to the current kernel) name, so installer and installed system are more independent than in the previous release. Updating the installer with kernel ABI changes is still a good rule, not a hard need.
- [10:01] Frans's main request: make all status information reachable from release.debian.org. After a package is accepted, it is invisible what the build machines are doing with it. Moving the page next to the archive server, and exporting build status for stable suites, are discussed.
- [15:46] Kernel plan: point release r1 has no new hardware support beyond things like new PCI IDs; about a year after etch, a newer kernel may be added as a second option. Unsolved: how the installer would boot that newer kernel without making two parallel "stable" installers.
- [18:19] Install images are huge (20+ CDs, a few DVDs, roughly a tenth of a terabyte by one estimate) and take about a day to sync to mirrors, so every image rebuild has real cost.
- [20:27] To get testing on a new stable kernel, publish it early in proposed-updates, which is public and now moderated, so experienced users can add it to their sources and try it; announce it widely.
- [22:07] Installer testing is hard because it cannot load installer components (udebs) from both stable and proposed-updates; copying stable udebs into proposed-updates would help.
- [23:21] The first point release of etch and the old-stable update were late; old-stable installs were broken. Timing views: first point release about 6-8 weeks after the release, later ones every 2-3 months. At [31:11] Zobel (via IRC) suggests alternating old-stable and stable point releases monthly, but waiting for builds makes that hard.
- [32:28] Update media: someone argues for official "update CDs" because some companies only allow official media into their sites. Old-stable full CD sets were already dropped from mirrors for space.
- [34:03] A participant says release management focuses too much on the archive and leaves things like release notes and their translations unmanaged; Andreas puts release notes at the top of his list and wants a written checklist of release tasks.
- [36:49] Security updates often lack builds on slower architectures (ARM, SPARC, m68k), and accepting an incomplete security update would lead to mismatched builds in two places. A long tangent follows about which build machines are offline and why.
- [49:15] After the session is officially over, a participant (probably the installer maintainer, UNCERTAIN) cannot upload the installer update for old stable (sarge) because several architectures never built his udebs (choose-mirror, base-installer and one more, heard garbled); the cause seems to be build machines not set up for old stable.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Write Debian's stable-update rule into our update policy: risk of the change must match severity of the problem; nothing that breaks running boxes | Take | os/update, release policy | The core of the session, and exactly the question each RAUC bundle raises |
| Publish every update first to a public "candidate" channel (like proposed-updates) and promote the same signed bundle later (our note: we already run a TUF-signed security channel with RAUC health-checked rollback; our update README describes a staged rollout to a small share of boxes first, which is close but not a public candidate channel) | Adapt | RAUC A/B updates, TUF metadata | Debian gets real-world testing this way before users see it |
| Block a release until every architecture we ship (amd64, arm64, RT variant) is built and booted | Take | CI, image build | Incomplete per-architecture builds caused mismatches and stalls in Debian |
| Offer offline update media (a signed update pack on USB) for sites that only accept official media | Adapt | offline packs, recovery kit | Mirrors the "update CD" argument; fits our field boxes with no internet |
| Keep a written, checked list of non-archive release tasks: release notes, translations, docs, website | Take | release process | Release notes were repeatedly left to chance in Debian |
| One status page showing where each update is (built, signed, in candidate, in stable) | Adapt | CI dashboards, docs | Frans's main complaint was invisible status after acceptance |
| Let the installer take the kernel named by Debian's linux-image meta-package rather than a fixed version (our note: check our image build does this) | Watch | installer, kernel | Decouples installer and installed system, as Frans describes |

## Debian packages, tools and commands named

- proposed-updates — staging suite for the next stable point release; Debian archive.
- testing-proposed-updates (TPU) — side path into testing; Debian archive.
- release.debian.org and the debian-release list — release team pages and list; Debian infrastructure.
- wanna-build and buildd — the build queue and build machines; Debian infrastructure.
- dak (heard as "duck console" and "stack-ls", UNCERTAIN) — the archive software; Debian infrastructure.
- Kernel meta-packages (linux-image) — point to the current kernel; in Debian.
- debian-installer, udebs, choose-mirror, base-installer — installer and its component packages; in Debian.
- debian-cd and cdimage — install image builds and their mirror; Debian.
- FAI — Fully Automatic Installation; its kernels are mentioned; in Debian.
- loop-aes — an encrypted loop device module with build failures; in Debian then.
- sudo, samba — named as past stable updates that went wrong; in Debian.
- volatile — the then archive for fast-changing data packages; Debian side archive.

## Open questions and things to verify

- The event year comes from the recording's archive path; the talk discusses etch as the new stable, which fits 2007.
- Many names are garbled; identities above marked UNCERTAIN should be checked before citing.
- What the Nokia visitors worked on was garbled ("MIMO"; maybe Maemo, UNCERTAIN).
- The size figure for install images was a rough guess in the room, not a measurement.
- (our note) Today Debian has stable-updates and point releases roughly every two months, and "volatile" was replaced by stable-updates; check current practice before copying any timing.
- (our note) Our update docs describe a security channel published nightly by CI; whether a slower candidate-then-stable path is wanted next to it is a founder decision, not settled by this talk.

## One line from the talk

"The higher the risk is, the more relevance the bug needs to have."
