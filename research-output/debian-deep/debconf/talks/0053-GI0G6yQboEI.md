<!-- SPDX-License-Identifier: Apache-2.0 -->
# Optimizing the Debian packaging workflow for easier collaboration and fewer burnouts

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=GI0G6yQboEI |
| Event and speaker | DebConf25 (from the archive link); speaker introduced as Otto (surname not stated in the talk) |
| Length | 21 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — a clear map of the packaging workflow and a tool (debcraft) that could build our own .debs in clean containers |

## The answer first
Debian packaging is hard to learn and stressful, and that keeps the number of Debian developers flat. The
speaker shows the workflow he teaches (Salsa forks, git-buildpackage, merge requests, Salsa CI) and a new tool,
debcraft, that wraps build, test, release and fix-up steps in throwaway, network-free containers. For OneMind the
most useful thing is to try debcraft (or the sbuild it imitates) for our own .deb packages, so every package is
built hermetically and tested the same way each time (autopkgtest is our reading of his "test" command).

## What the talk says
- [00:42] The number of Debian developers (people who can upload) has stayed around a thousand for ten years;
  he gives about 1030 today. Not a crisis, but growth would keep Debian relevant.
- [01:33] His guesses at the causes (he says it is brainstorming, not research): mobile and web work, Flatpak,
  AppImage and Snap, containers, the cloud (fewer long-lived machines), and newer distros with other ideas.
- [03:35] Practical barriers: upstream authors cannot easily run Debian tools without running Debian; the many
  declarative files in `debian/` are hard to understand (which tool reads which file).
- [04:23] Example: Nokia's early Debian-based phones (heard as "Miamo", probably Maemo; UNCERTAIN). Developers
  struggled with Debian packaging, and the follow-up project with Intel (heard as "Mego", probably MeeGo) moved to
  RPM spec files, which are one file but less predictable.
- [05:26] Thirty years of documentation, much of it outdated; Debian Policy and the Developer's Reference do not
  walk you through packaging start to finish.
- [06:07] Social gap: newcomers expect chat and GitHub-style tools; Debian runs on email (the bug tracker is
  email-only) and IRC. It can feel lonely. And there are many overlapping tools with no single recommendation.
- [07:41] A listener adds: language package managers (pip, Cargo, Go tooling) make Debian packaging look like
  extra friction.
- [08:36] The core jobs a packager must learn: find and read bugs, check the archive-wide state (tracker page),
  get and build the source, update to a new upstream version or make a Debian-only fix, build and test
  repeatedly, publish, get review, get it merged and shipped, then verify. For new packages also: check
  RFP/ITP bugs (request/intent to package) and base the packaging on upstream git.
- [11:07] Burnout sources: surprise breakage, rabbit holes where small fixes need many other fixes, tedious
  manual steps, long waits for approval. Together they make people feel out of control.
- [14:00] What he teaches mentees: use tracker.debian.org, fork on Salsa (Debian's GitLab) so no special rights
  are needed, use git-buildpackage (gbp clone, then build once to confirm a clean baseline), gitk and
  git difftool with meld to see changes, open a merge request and tag the previous maintainer, use Salsa CI,
  gbp patch queues and gbp to manage the changelog.
- [16:57] His new tool, debcraft: `debcraft build` works in a source checkout or on a package name, reads the
  changelog and gbp config, and builds in a fresh container with no network. He says results match sbuild
  (Debian's official clean-build tool) for most purposes, and caching makes it fast.
- [18:01] It keeps logs of every build, shows before/after comparisons with debdiff and diffoscope, and prints
  links to Debian docs as it goes. Other commands: test (runs the package's own tests; heard as "out of package test", probably autopkgtest, UNCERTAIN), release (upload to the archive or a
  PPA), shell (debug a failed build), improve (runs lintian-brush and similar auto-fixers), and a planned update
  (fetch new upstream version).
- [19:11] debcraft is already in Debian, but he recommends the newer version from Salsa.
- [19:52] Q&A: overlap with dgit and tag2upload? He would like to use tag2upload but says it does not fully
  support git-buildpackage or pristine-tar.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Build our own .debs in a clean, network-free environment (sbuild, or debcraft on top of containers) | Adapt | Our own .deb packages, CI | Hermetic builds catch missing build-dependencies and fit our reproducible image goal. (our note) Today our CLI .deb is assembled by a custom script with dpkg-deb. |
| Run autopkgtest on each of our packages before it enters an image | Take | Package CI, image gate | The talk says debcraft has a test command that runs the package's tests (autopkgtest is our reading). (our note) autopkgtest tests the installed package. |
| Compare each package build with the last one using debdiff and diffoscope | Take | Reproducibility checks, SBOM | The talk says debcraft has debdiff and diffoscope built in. (our note) diffoscope is the usual reproducible-builds tool. |
| Run lintian (and lintian-brush for auto-fixes) on our packages | Take | Our own .deb packages | The talk says debcraft improve runs lintian-brush. (our note) lintian is a cheap quality gate matching Debian's own checks. |
| Write one short, current packaging guide for our team and keep old docs deleted | Adapt | docs/ | The talk names outdated, scattered docs as one barrier for new packagers. (our note) We can avoid that from day one. |
| Track tag2upload and dgit | Watch | Release signing | Signed-git-tag uploads may matter if we ever publish packages to Debian itself. |

## Debian packages, tools and commands named
- debcraft — container-based build/test/release helper — the talk says it is in Debian.
- sbuild — Debian's clean-room package builder — named as the reference debcraft matches.
- git-buildpackage (gbp clone, gbp pq, gbp dch) — git workflow for Debian packages.
- Salsa / Salsa CI — Debian's GitLab and its CI pipeline.
- tracker.debian.org — package status pages across the archive.
- Debian BTS — the email-driven bug tracker; RFP/ITP bugs for new packages.
- gitk — graphical git history viewer.
- git difftool with meld — graphical diff viewer.
- debdiff (devscripts) — compares two package versions.
- diffoscope — deep file comparison, used for reproducible builds.
- autopkgtest — probably what the transcript's "out of package test" means; UNCERTAIN.
- lintian-brush — automatic fixer for lintian findings.
- dgit, tag2upload — git-based upload paths, raised in Q&A.
- pristine-tar — exact upstream tarball storage in git.
- Debian Policy, Developer's Reference — the official reference documents.
- Flatpak, AppImage, Snap, pip, Cargo — named as competing ways to ship software, not Debian tools.

## Open questions and things to verify
- Which debcraft version is in Debian 13, and how far it lags the Salsa version; the talk gives no version.
- Which container engine debcraft uses (Podman or Docker); not stated in the talk. (our note) Check before
  putting it on our self-hosted runners.
- "debcraft update" and Debusine PPA upload were described as future work; check whether they exist now.
- The ~1030 developer figure is the speaker's number at the time.
- The claim that tag2upload lacks full gbp and pristine-tar support may have changed.
- (our note) Whether sbuild with the unshare backend is simpler for us than debcraft, given we already
  use mmdebstrap-style builds.

## One line from the talk
"it creates an ephemeral container that's hermetic has no network access"
