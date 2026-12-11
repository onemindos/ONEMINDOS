<!-- SPDX-License-Identifier: Apache-2.0 -->
# OpenSSL/Debian debacle

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=ur__EvPCfow |
| Event and speaker | The recording's archive link places it at DebConf8 (2008). The host introduces the speaker as Luciano; the surname is misheard (likely Luciano Bello, UNCERTAIN). It is a BoF (open discussion session), so most of the talking is from the audience, whose names are mostly not clear. |
| Length | 56 minutes |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — an old but sharp lesson on how a distribution should record and review its changes to other people's code; applies directly to any patch we carry |

## The answer first

In 2008 a Debian-only change to OpenSSL broke key generation, so many keys made on Debian could be guessed. This session asks how Debian should stop that from happening again. There is no single answer and the room disagreed on many points, but several speakers backed these ideas. Every change a distribution makes to upstream code should be a separate, documented patch. It should sit in a public place where upstream, other distributions and security people can see it. And security-critical code needs more than one pair of eyes.

The single most useful thing for OneMind: every change we make to someone else's code (a Debian package we rebuild, or upstream code inside our own .debs) must be a separate patch file with a short header saying what it does, why, and who checked it.

## What the talk says

- [00:29] The session follows the previous day's OpenSSL talk. It is a BoF (birds-of-a-feather, an open discussion) about what Debian can learn. The speaker says he is not a regular reader of the developer mailing list.
- [02:42] His starting point: a distribution must patch software. Its goals can differ from upstream (the original authors), upstream can be slow, dead or unreachable, and nobody can audit all code by hand. The aim is better software, not finding someone to blame.
- [04:15] He summarises the mailing-list ideas: better visibility; public version control for packaging; the new source package format ("3.0", heard as "B3") that makes Debian's changes obvious; standard headers for patches; a site like patches.debian.org; and tracking each difference from upstream as a bug.
- [05:27] What went well: Debian shipped a tool with the advisory so admins could check for weak keys. The maintainer had discussed the change in the bug tracker, asked upstream, and published it in a public repository.
- [06:20] What went badly: the package had no separate patch files (no debian/patches folder), so the guilty line was hard to find. In practice one person did the heavy work, and a request for help had been open for years.
- [07:03] Another gap: the fix was uploaded to unstable a few days before the public advisory. Anyone comparing versions could have spotted and used the hole first.
- [08:43] Sorting packages by importance (security-critical or not) was discussed on the list. He finds it hard: no clear rule, and a lot of human effort. He cites an old cron problem as a package nobody would have called security-related.
- [09:03] Audience debate: one side says a difference from upstream is not a bug and the bug tracker is being misused. They point to version control for packaging (vcs-pkg, a cross-distribution effort) instead. Another side says the bug tracker is really an issue tracker and can be configured to say "issue" instead of "bug".
- [12:02] An audience member argues that the method matters less than giving critical areas (crypto libraries, compiler, browser) targeted peer review. He expects outside security people to watch distributions more from now on.
- [16:08] Others warn that one bug per patch does not scale (one package would need about 400). [17:38] They say the real goal is being a good citizen: show upstream what you changed in a simple, machine-readable way.
- [20:23] A middle proposal: use the bug tracker for real bugs fixed by a patch, tag them, and build patches.debian.org from those tags plus minor patches. The point is to reuse discussion already in the tracker. A counter-view: track patches in version control and link to bugs from there.
- [25:29] Code review is raised. One proposal is a mailing list that receives every commit to security-critical packages, so volunteers can flag fishy changes. The Debian Audit project is mentioned as existing but inactive.
- [31:01] Counterpoints: any program that reads untrusted input is security-relevant, so a short "critical" list will not work. Team maintenance, where members read each other's commit mails, is offered as a realistic middle step. Someone notes that the harmful OpenSSL change looked harmless in isolation.
- [42:30] One speaker says Debian is trying to do two things at once: ship on a regular schedule and rely on volunteers to produce secure software. He says it must pick a priority (secure first like OpenBSD, or release every 18 months and do its best). Another adds that even the strictest review will not stop every flaw. Others note barriers reduce volunteer motivation.
- [45:52] A speaker asks that packages with one huge diff move to debian/patches now, not wait for the new format (expected in the release after Lenny).
- [34:27] An audience member points out that OpenBSD audits its code and FreeBSD sends every commit to a public list. Others reply that Debian is far bigger.
- [36:43] A proposal for "upload certificates": per-package checks that must pass before an upload is accepted (lintian clean, built from source, reviewed by several developers, security audit for key packages). Stricter checks for libc or OpenSSL than for small packages. Pushback: it will not scale with volunteers. Another suggestion is to limit security support to a smaller set of packages.
- [44:29] Patch documentation: the OpenSSL change was buried in one big diff. The new dpkg source format 3.0 would force changes into debian/patches. Lintian warnings about undocumented patches already got people documenting. Kernel-style "Signed-off-by" lines are suggested; others say the changelog should already cover that.
- [49:55] A quick show of hands on bug-tracker versus patch/version-control tracking; the result is not clear in the recording. The session ends with the idea of a patches.debian.org that exports from version control and keeps history, using snapshot.debian.org to compare uploads.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Any Debian package we rebuild or modify uses source format "3.0 (quilt)", with each change as its own file in debian/patches (our note) | Take | Our own .deb packages, kits | The 2008 change was hidden in one big diff; separate patches make every change easy to find |
| Give every patch a DEP-3 header (Description, Origin, Forwarded, Author, Reviewed-by) (our note: DEP-3 is the standard that grew out of this debate) | Take | Packaging, licence and SBOM tracking | Says what, why and who checked it; tools and upstream can read it |
| Run lintian in CI on every .deb we build and fail on patch-header and missing-documentation tags (our note) | Adapt | CI on GitHub Actions | The talk notes that lintian warnings changed behaviour in practice |
| (our note) Require a second reviewer on any change to crypto, boot, update, key or gateway code | Take | Secure Boot and key tooling, RAUC/TUF update path, capability gateway | The talk notes OpenSSL had one active maintainer and many speakers asked for more eyes on critical code |
| Do not publish a security fix (image, kit or public branch) before its advisory is ready; ship fix and advisory together (our note) | Take | Release and update signing process | Early upload in 2008 could have revealed the hole before users were warned |
| Ship a check tool with any key-related advisory (for example "is my box's key affected") | Adapt | Recovery kit, Go CLI | Debian's weak-key checker was the part that went well |
| Pin and keep old package versions so we can diff any two builds (we already pin snapshot.debian.org) | Take (we already do this) | Image build | The talk relies on snapshot archives to compare uploads |

## Debian packages, tools and commands named

- openssl — the crypto library at the centre of the incident — Debian package, discussed as such
- debian/patches and the dpkg source format 3.0 (heard as "B3" / "versus three") — the folder and format that keep each change as a separate patch — described as coming to Debian
- lintian — Debian's package checker — Debian tool, said to warn on undocumented patches
- debcommit (heard as "dev commit") — commit helper from devscripts that knows which bugs a change closes — Debian tool
- BTS (bugs.debian.org) — Debian's bug tracker — Debian service
- PTS — Debian's package tracking pages — Debian service
- snapshot.debian.org — archive of every past package version — Debian service
- patches.debian.org — proposed site listing all Debian patches — an idea in the talk, not existing then
- vcs-pkg — cross-distribution effort on packaging with version control — not a Debian package
- Debian Audit — security audit project — said to be inactive
- cron — job scheduler, cited as an unexpected security case
- Perforce — commercial version control, cited for required approvals — not Debian

## Open questions and things to verify

- The speaker's surname is misheard ("Vesho"); the host's aside suggests Luciano Bello (UNCERTAIN, our note).
- The vote result on how to track differences from upstream is not audible in the transcript.
- What happened later (our note, to verify): DEP-3 patch headers and source format 3.0 (quilt) became standard practice; patches.debian.org did not become the main route, while sources.debian.net and Salsa took on much of the "show our changes" role. Check current status before citing it.
- Does OneMind currently carry any patches against Debian source packages? A quick search did not find a debian/patches tree in the repo; confirm before writing a rule.
- "Upload certificates" and per-package mandatory review were proposals, not adopted Debian policy at the time.

## One line from the talk

"Debian needs patches."
