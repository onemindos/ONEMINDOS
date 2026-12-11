<!-- SPDX-License-Identifier: Apache-2.0 -->
# Meet the Release Team

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=XQF5ohyFQ2M |
| Event and speaker | MiniDebConf Cambridge 2024 (from the archive link). Speaker introduced as Paul Gevers (heard as "Hevers"), of the Debian release team. |
| Length | 47 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — explains how packages reach stable and point releases, which our pinned snapshots depend on; little to build |

## The answer first
The talk explains what Debian's release team does: it decides what enters testing, runs point releases of stable, manages transitions and freezes, and decides which CPU architectures are supported.
For OneMind this is the "supply side" of our image: we pin snapshot.debian.org, so we inherit their gates (piuparts, autopkgtest, build checks) and their point-release rhythm.
The single most useful thing: line up our base-image refresh with Debian 13 point releases, and treat amd64 and arm64 as the only "first class" architectures, because Debian itself tests those hardest.

## What the talk says
- [00:50] The release team is a group delegated by the DPL (Debian Project Leader). It owns what goes into testing, stable and oldstable while supported. The speaker says nobody new has joined in about four years and invites helpers.
- [02:04] For stable, the main work is point releases (regular bug-fix updates of stable). Maintainers file a request as a bug against the release team's pseudo-package; the team reviews it, approves it, and it flows into the next point release. Making the release needs date-picking, several teams present, testing, and signing.
- [03:39] The team also picks release code names, which the speaker calls the most fun part.
- [04:00] For testing, the rules are coded into the migration software (Britney). A package waits a few days, must pass piuparts (install/remove tests), autopkgtest runs on its reverse dependencies, must be built on the build daemons, and must stay installable.
- [05:47] Transitions are any change that needs many other packages rebuilt or changed: library soname bumps and language versions (Python, Ruby, Perl). The team coordinates and schedules the rebuilds.
- [06:55] Before release comes the freeze. The team plans how to get from "anyone uploads" to a releasable state, and also owns the release notes.
- [07:27] Architecture qualification: adding a new architecture is easier than dropping an old one.
- [08:53] On trixie: what is in testing looks like what will release, but no guarantee. The team hopes for one new release architecture, still to be confirmed (see [34:12]: RISC-V "has a high chance", subject to the security team and DSA (Debian system admins) views; another candidate architecture is not in the team's focus).
- [09:39] The reproducible-builds team has started rebuilding the archive independently. About a third was tried, and about 25 percent of the archive was shown reproducible outside Debian's own builders. The release team plans to block migrations that regress reproducibility once an interface exists, hopefully before trixie.
- [12:42] Q&A on the freeze: the speaker wants freezes as short as possible because they drain energy. At [14:35]-[17:50] the idea comes up that upload tools (dput, dgit, tag2upload) should warn when uploading during a freeze or into a transition; the speaker asks for a wishlist bug against dgit.
- [18:50] On more QA gates (code coverage, static analysis): fine as opt-in services, not as project-wide blockers. Linters do not belong in autopkgtest because a better linter then "breaks" many packages. Watch the false-positive rate and the cost versus benefit.
- [26:54] Flaky tests: the speaker's rough limit is about one failure in five to eight runs; beyond that he treats it as release-critical. Better to skip the one bad test inside a suite than mark the whole autopkgtest flaky, since results are only pass, fail or neutral.
- [29:56] Architectures: a participant says Debian has no middle tier between full release architecture and "ports" (the speaker agrees ports have no releases). armel is losing GNOME [37:11]. At [35:40] a participant notes i386 has lost its kernel and installer builds. At [36:18] the speaker says arch-all packages are only install-checked on amd64 and arm64, and a failing autopkgtest is officially release-critical only on those two (not enforced yet).
- [38:45] i386 is two user groups: old-hardware users (want a low baseline and 64-bit time) and people running old 32-bit programs like Steam (only need the lower stack). The suggested path for old hardware is a new separate port, not i386.
- [38:45] A Rust team member notes the i386 port is built without SSE2, which gives subtly different floating-point results from every other architecture; the release team says the baseline is the port's matter, neither for nor against raising it. Old-hardware users also want 64-bit time so old machines keep working into the 2040s.
- [43:16] Source-only uploads for new packages: blocked on documenting edge cases for the FTP masters.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Refresh the pinned snapshot date after each Debian 13 point release, then run T1-T5 | Adapt | Image build (snapshot pin), RAUC update train | Point releases are reviewed bug-fix bundles that the team signs and publishes at a chosen date. (our note) aligning with them gives tested fixes at a known rhythm. |
| Treat amd64 and arm64 as our only supported CPU families; no i386 | Take | Hardware support policy, docs | Debian tests arch-all and autopkgtest hardest on those two; i386 has no kernel or installer. "Old PCs" must be 64-bit. |
| Watch riscv64 as a possible future board target | Watch | Hardware roadmap | The talk says it looked likely for trixie. (our note) verify it shipped as a release arch. |
| Use Debian's reproducibility data when choosing what we pin | Watch | SBOM / reproducible image | Debian planned to gate migrations on reproducible-build regressions; our reproducible image goal benefits. |
| Run autopkgtest for our own .deb packages in CI on amd64 and arm64 | Adapt | Our .deb packages, GitHub Actions | Same gate Debian uses; catches breakage before a kit ships. |
| Fix or narrowly skip one flaky test, never mark a whole suite flaky | Adapt | Test batteries and CI | Matches the talk's advice and our house rule never to weaken tests: a narrow, documented skip with a tracking issue only. |

## Debian packages, tools and commands named
- britney — the testing migration software — Debian infrastructure.
- piuparts — install/upgrade/remove test tool — used as a migration gate.
- autopkgtest — runs package test suites, incl. reverse dependencies — used as a migration gate.
- dput, dgit, tag2upload — upload tools; suggested places for freeze warnings.
- dak — Debian archive kit used by FTP masters (heard as "dock") — UNCERTAIN spelling in transcript.
- mini-dak — archive software used by ports (heard as "mini duck") — UNCERTAIN.
- Salsa — Debian's GitLab, runs pre-upload CI.
- Debian BTS (bug tracker) and the package tracker — used for requests and freeze notices.
- reproducible builds rebuild service — the archive-wide independent rebuild effort.
- GNOME, GTK, mesa, libxml2, the Mozilla JavaScript engine (mozjs) — named in architecture discussions.

## Open questions and things to verify
- Did the reproducible-builds migration gate go live before or after trixie? The talk only hoped for it.
- Did riscv64 become an official trixie release architecture? (our note: verify against the trixie release notes.)
- The "one in five to eight" flaky limit is the speaker's personal rule, not a written policy.
- Status of i386 in trixie (our note: check the release notes for what is still built).
- Names heard: "Poghu, Sebastian, Graham, Adam, Jonathan, IFO" as team members are UNCERTAIN and not needed here. "PU parts" is piuparts; "Twixie" is trixie; "RMHL/RML" is armel.
- Point-release date process is not described in detail.
- The talk says failing autopkgtest is officially release-critical on amd64 and arm64 but was not enforced then; check current policy.
- The idea of release tiers for ports (releases and security updates for older architectures) was only a proposal; no outcome given.
- (our note) If we ever support 32-bit boards (armhf), check how long Debian keeps them as release architectures.
- (our note) Freeze timing matters for us only at the next Debian major release (forky); plan our rebase then.

## One line from the talk
"Distribution without a release is nothing" (an audience member).
