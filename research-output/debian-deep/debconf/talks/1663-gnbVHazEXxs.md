<!-- SPDX-License-Identifier: Apache-2.0 -->
# What git-buildpackage (hopefully) can do for you.

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=gnbVHazEXxs |
| Event and speaker | DebConf10 (from the archive link of the recording); the host introduces the speaker as "Guido Gunter" (probably Guido Günther, UNCERTAIN), who talks as the git-buildpackage maintainer (he says he has patches to merge) |
| Length | 40 |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — git-buildpackage is the Debian-native way to keep our rebuilt Debian packages (like the planned llama.cpp backport) in Git; the talk is an old but clear tutorial |

## The answer first
git-buildpackage ("gbp") keeps a Debian source package in Git: upstream code on one branch, Debian packaging on another, and the exact original tarball stored so it can be rebuilt byte for byte.
It can import any package straight from the archive or from snapshot.debian.org, keep patches as Git commits, and write the Debian changelog from commit messages.
That is exactly the workflow we need when we rebuild Debian 14 packages for Debian 13.
Most useful step: put each package we rebuild or patch into its own gbp repository with pristine-tar, and build it in a clean chroot from CI.

## What the talk says
- [00:13] The talk is meant as a tutorial on keeping Debian packages in Git; nearly everyone already used Git, and most already kept Debian packages in version control, so the speaker skips the basics and takes questions along the slides.
- [02:46] Common jobs on a Debian source package: import it, change-build-test, bring in new upstream releases, add or update patches, write the changelog, go back to older versions.
- [03:49] gbp import-dsc takes a .dsc file (the description file of a Debian source package), a URL with a download option, or just a package name (then apt fetches the source). He uses it to review sponsored uploads by diffing against the last version.
- [05:03] The result has an "upstream" branch, a Debian branch (here "master"), tags for each version, and a pristine-tar branch. pristine-tar (by Joey Hess) stores a small binary diff so the original upstream tarball can be recreated exactly.
- [06:23] gbp import-dscs (with an s) imports many versions in order, sorting by Debian version rules. With a debsnap option it downloads every old version from snapshot.debian.org, rebuilding a package's whole history.
- [09:05] gbp dch writes debian/changelog from Git commit messages, so you do not maintain both. A snapshot option marks test builds with a version just below the next release (using a tilde, which sorts lower); a release option turns it into a clean entry.
- [11:22] Building is git-buildpackage itself; a tag option creates a Git tag for the release. gbp import-orig brings in a new upstream tarball, or runs uscan (the tool that checks upstream for new releases) to find and fetch it, then merges it.
- [12:57] He keeps upstream source in Git too: easy to test upstream patches, compare versions, and follow an upstream that already uses Git.
- [14:21] Q&A on upstream Git versus release tarballs: one audience member says you may generate the original tarball from an upstream tag as long as it stays identical every time (pristine-tar helps); another describes a script, used for OpenAFS and Kerberos, that merges the signed release tarball with the upstream tag so PGP signatures can still be checked.
- [18:48] Patches: quilt-style debian/patches is common (source format 3.0 (quilt)). gbp pq imports those patches as commits on a "patch queue" branch, lets you edit or rebase them with normal Git, and exports them back to debian/patches. It is deliberately simple, not a TopGit replacement.
- [21:12] To keep the tree clean after a build: the unapply-patches option in debian/source/local-options, building from the patch-queue branch, or exporting to a separate build directory.
- [22:42] gbp dch reads tags in commit messages such as "Closes:" (bug numbers) and "Thanks:", and can add short commit IDs to changelog lines so anyone can trace a change back to Git via the Vcs-Git field.
- [25:29] Configuration lives in gbp.conf at system, user, repository-local and debian/ levels; it sets branch and tag names, signed tags, pristine-tar use, the build command (for example pbuilder), compression, import filters and pre-build, post-build and post-tag hooks.
- [27:05] Extra tools: gbp-clone and gbp-pull set up branches correctly, a post-tag hook pushes after release, gbp-create-remote-repo makes the remote repository; git-pbuilder (by Russ Allbery) builds in pbuilder; a Git hook marks bugs as pending in the bug tracker.
- [29:22] Weak spots then: multiple upstream tarballs, NMU/backport changelogs, complex patch systems. Q&A adds cowbuilder for enforcing build dependencies, mr (by Joey Hess) for many repositories, and an overlay mode for keeping only debian/ in Git.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep each Debian package we rebuild (llama.cpp, whisper.cpp from Debian 14) in a gbp repository made with gbp import-dsc, with pristine-tar | Take | Local AI engines, our apt repository | Our plan rebuilds Debian's own source on trixie; gbp is the native way to track it (our note) |
| Use gbp pq for any OneMind patch on top of Debian sources, never edit sources in place | Take | Rebuilt packages | Patches stay readable, rebasable onto new Debian versions, and reviewable in PRs (our note) |
| Build with sbuild or pbuilder/cowbuilder as gbp's builder in CI, not on the runner directly | Take | CI, reproducible builds | A clean chroot enforces build dependencies, as the Q&A says (our note: sbuild is Debian's own buildd tool) |
| Use gbp dch with "Closes:" lines and commit IDs so changelogs link back to our Git | Adapt | Rebuilt packages, release notes | Traceability from a running box back to the exact commit (our note) |
| Signed Git tags per package release via gbp.conf | Adapt | Supply chain, SBOM | Ties each built .deb to a signed source state; fits our signing story (our note) |
| Move our own Go/Python components to gbp | Not for us | Go daemon, CLI, gateway | These are our own upstream code built in CI; full Debian source packaging adds work for little gain now (our note) |

## Debian packages, tools and commands named
Names are as heard and corrected; the talk gives no Debian 13 versions. In 2010 the commands were named git-import-dsc, git-dch, gbp-pq and so on; the summary uses today's "gbp" subcommand spelling (our note).
- git-buildpackage (gbp import-dsc, gbp import-dscs, gbp import-orig, gbp dch, gbp pq, gbp-clone, gbp-pull, gbp-create-remote-repo) — keep Debian packages in Git — the speaker's Debian package.
- pristine-tar — recreate exact upstream tarballs from Git — named, by Joey Hess.
- debsnap (devscripts) — fetch old versions from snapshot.debian.org — named.
- uscan (devscripts) — find new upstream releases — named.
- dpkg-source and source format 3.0 (quilt) — Debian source packaging — named, with the unapply-patches option.
- quilt — patch stack tool — named.
- debhelper, CDBS — packaging helpers with quilt support — named.
- pbuilder, cowbuilder, git-pbuilder — clean-chroot builders — named.
- mr — manage many repositories — named, by Joey Hess.
- TopGit, TNT — other patch systems — named as not supported well (TNT UNCERTAIN).
- git-svn, svn-buildpackage — older Subversion workflow — named.

## Open questions and things to verify
- The talk is from 2010. Command names changed since (our note: tools are now "gbp <command>" subcommands, and gbp gained a "buildpackage" subcommand and pq improvements); check the trixie manual before writing scripts.
- Does Debian's own llama.cpp packaging live in Salsa with gbp layout? If yes, cloning it may beat import-dsc (our note).
- Should our CI use sbuild with mmdebstrap-made chroots, matching our image build? Not covered by the talk (our note).
- Where should our gbp repositories live: one repository per package, or a monorepo folder? The Q&A suggests one per package plus mr or submodules (our note).
- Multiple upstream tarballs were unsupported then; verify if any package we rebuild needs them (our note).
- The Kerberos/OpenAFS tarball-plus-tag merge trick: whether it became a gbp feature is not stated; UNCERTAIN.
- Audience names (Russ Allbery, Bdale Garbee, Sam Hartman) were heard through speech-to-text; spellings corrected from context, UNCERTAIN.

## One line from the talk
"There's actually not really a point in maintaining the Debian changelog separately."
