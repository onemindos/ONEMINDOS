<!-- SPDX-License-Identifier: Apache-2.0 -->
# Testing Migration

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=DtmFKkMmGOY |
| Event and speaker | The recording's archive link places it at DebConf7 (2007). The speaker says only that he is one of the release managers; his name is not stated in the talk. |
| Length | 22 minutes |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible; the start of the recording is cut) |
| Worth for OneMind | 3 — clear background on how Debian decides a package is ready to move from unstable to testing; the same gates are a good model for promoting our own builds between update channels |

## The answer first

New Debian packages go to "unstable" first. A program (britney) moves them to "testing" only when several gates pass. The package has waited enough days, is built on every release architecture, adds no new release-critical bugs, and breaks no other package's installation. The release team can add manual "hints" to block, unblock, force or group packages.

The single most useful thing for OneMind: use the same gates before a build moves from our test channel to the channel boxes install from. That means a minimum age, built for every board, no new blocking bugs, and an installability check of the whole image, not just the changed part.

## What the talk says

- [00:15] The basics: maintainers upload to unstable. Packages not ready for release go to experimental instead. After some testing in unstable they move to testing, and testing is later declared stable, which is a release.
- [01:14] A package is only considered for testing after a waiting period. Being considered does not mean it will move.
- [01:26] It must be in sync on all release architectures. He lists them at the time: arm, amd64, mips, mipsel, powerpc, sparc, s390, i386, ia64, and a last one that is garbled in the transcript (maybe hppa, UNCERTAIN). The names amd64 and mipsel are our reading of garbled text.
- [01:48] It should not have more release-critical (RC, serious enough to block a release) bugs in unstable than in testing. The team was thinking of tightening this to "no new RC bug at all".
- [02:07] A lesser-known gate: moving it must not break any package in testing. "Break" means something becomes uninstallable, through a new conflict or a needed newer version.
- [02:50] Moving from testing-proposed-updates (fixes aimed straight at testing) needs manual approval by the release team. Even approved, it will not move if it breaks installability. Urgency does not count there.
- [03:53] Urgency set by the maintainer controls the wait: normal is 10 days, high 2 days, critical 0 days. Medium is described only as faster than normal; its number is not stated. Critical is for very rare cases.
- [04:35] "In sync" means built, uploaded and actually installed into the archive on every architecture. An upload rejected or stuck before reaching the archive does not count.
- [06:12] A package entering testing for the first time must have no RC bugs at all.
- [06:42] A common mistake: a package that both depends on and conflicts with another package (often a metapackage trying to force out an old version). It cannot be installed from scratch, so it never migrates.
- [07:24] Library transitions: when a library changes its soname (the version in its file name), all packages rebuilt against it must move together.
- [08:05] Release team hints: remove a package from testing, block it (for example during a freeze), unblock it, or force it in regardless of the gates. They can also set a custom age in days.
- [09:13] Why hints are needed: britney checks each package on its own. Two packages that depend on each other can never move alone, so a hint makes them move as a group.
- [10:47] Pain points: several library transitions at once, packages failing to build from source, and slow build daemons on some architectures. Sometimes a package is removed from testing so many others can enter. A status page by Bjorn (surname not stated) shows what is stuck and why.
- [13:11] Library transitions are best avoided, so maintainers should warn the release team before uploading one. If they do not, the team falls back to binNMUs (binary-only rebuilds, heard as "banana"). He says this is no longer the worst case, because so many uncoordinated uploads make it common.
- [13:36] Requests to maintainers: do not upload non-release-quality packages to unstable, use experimental; check migration status before uploading, because a new upload resets the wait for packages almost ready to move.
- [15:03] Q&A: maintainers should ask the release team for exceptions rather than misuse urgency; misuse may get a longer wait (the exact words are garbled, UNCERTAIN). [17:25] binNMUs are welcome when only a rebuild is needed (urgency does not matter for them, so the wait is shorter). For build retries on rarer architectures ("give back"), mail the release team or the build daemon maintainers. Maintainers should check more often why their package is not migrating.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| (our note) Define written promotion gates from our test channel to the security/stable channel: minimum soak time, built for every board, QEMU T1-T5 passed, no open blocking bug | Adapt | Update pipeline, RAUC/TUF channels | Same structure as britney's gates; makes "ready to ship" a rule, not a feeling |
| Write down which boards must pass before a release ships (our note: keep a written rule for which boards must pass before any release ships) | Adapt | Image build for x86, Raspberry Pi 5, Jetson | Mirrors "in sync on all release architectures": a written rule for which builds must be ready |
| Check that every package in a candidate image installs together, not only the changed ones (our note: our image build already resolves the full set from a pinned snapshot) | Take (we largely already do this) | mmdebstrap-style image build | Installability of the whole set is Debian's key hidden gate |
| Allow a documented, logged "force" path for urgent security fixes that skips the soak time | Adapt | Security channel | Like urgency=critical and force hints: speed when needed, but visible and rare |
| Never have our own packages both depend on and conflict with the same package; use Breaks/Replaces properly (our note) | Take | Our own .deb packages and metapackages | The talk names this as a common cause of uninstallable packages |
| Track testing migration ourselves | Not for us | none | We build from Debian 13 stable snapshots, not testing; this is background only |

## Debian packages, tools and commands named

- unstable, testing, stable, experimental, testing-proposed-updates — Debian archive suites — Debian
- britney (heard as "Brittany") — the program that decides migrations to testing — Debian release tool
- urgency field (low/medium/high/critical) — set in the package changelog — Debian
- hints (remove, block, unblock, force, age) — release team overrides to britney — Debian
- binNMU (heard as "banana", "WinMMU") — binary-only rebuild without a source change — Debian practice
- buildd (build daemons) and "give back" — Debian's per-architecture build machines and retrying a failed build — Debian
- soname — the version part of a library file name — general term
- Bjorn's migration status page — a page showing why packages are stuck — surname not stated

## Open questions and things to verify

- The speaker's name is not given in the recording; the first seconds appear cut.
- The wait time for medium urgency is not stated, and the last architecture in the list is garbled (UNCERTAIN).
- Much has changed since 2007 (our note, to verify): autopkgtest results now feed into britney, the RC bug rule is "no new RC bugs", the default wait has changed in later years, and the architecture list is very different. Check the current release team pages before quoting numbers.
- "Bjorn's page": likely a migration-status tool of that era; name and current replacement not verified (our note: today the Debian tracker and qa pages show "excuses").

## One line from the talk

"They shouldn't break packages in testing."
