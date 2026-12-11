<!-- SPDX-License-Identifier: Apache-2.0 -->
# Forking Debian every day

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=bFbJADrBk9U |
| Event and speaker | DebConf7, 2007 (from the archive link in the transcript header); two speakers who give only the first names Martin and Manoj; surnames not stated in the talk |
| Length | 102 min |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — Good method for keeping our patches on top of Debian sources, shown with tools (Arch, early Git) that are outdated; the idea is what lasts. |

## The answer first
The talk shows how to keep a Debian package in version control as separate branches: one for upstream code, one per feature, one for the Debian packaging, and one "integration" branch that you build from. This is "keep your fork small and replayable", which fits our Debian-native rule and pinned builds. The commands are old; the branch layout is still widely used today (our note: for example in git-buildpackage, which the talk does not name).

## What the talk says
- [00:10] Code in a package comes from three places: upstream, features or patches not yet accepted upstream, and your own packaging (the debian/ directory, rules file, maintainer scripts). Packaging looks alike across packages.
- [03:40] Everyday jobs to support: add new upstream releases, carry two major versions at once, drop patches once upstream takes them, keep a frozen branch for stable.
- [07:00] Older version control (CVS, SVN) stores snapshots and merges badly when one change reaches a branch by two paths. Distributed tools track the set of changes, so such merges just work.
- [21:00] Live demo with Git: put the upstream tarball on an "upstream" branch, packaging on a "debian directory" branch, and merge all into an "integration" branch. A Debian policy change gets its own small branch merged in when needed.
- [31:50] When upstream releases a new version, commit it on the upstream branch and merge into integration (or start a new integration branch for a big jump, about 36:15).
- [41:50] A throwaway "sloppy" branch is used to try changes; good ones are fed back to the proper feature or packaging branch.
- [37:55] Compared with patch tools (dpatch, quilt): patches stay as readable files, but a new upstream often forces edits to every patch. Branches merge instead.
- [44:50] Problem: the final source package is one big diff, so the branches are lost. Ideas: a future dpkg format ("dpackage 2") that allows subdirectories, so the git history could ride along, or per-feature patches generated automatically (a Canonical tool, name garbled in the transcript, UNCERTAIN).
- [48:50] The second speaker uses Arch (tla/baz): one category per package (about 51:40), branches per feature, scripted upgrades. Every branch can be built on its own straight from the repository (about 54:14). At about 55:52 he replays one change (adding md5sums files) across his 34 packages in one command. A "grab file" (about 71:16) lets anyone rebuild the same layout.
- [46:17] Problem for reproducible builds: re-tarring an upstream tag gives a different tarball each time. Answers from the floor: fetch the original tarball from the Debian archive, or commit the tarballs into the repository (Kerberos team, about 47:58).
- [42:36] Merging debian/changelog between branches is still messy; the speaker has no clean answer (about 43:00).

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep upstream, packaging and our patches on separate branches, built from one integration branch | Adapt | Our own .deb packages | Each patch can be dropped when Debian takes it, so our fork stays small (our note: git-buildpackage and quilt format 3.0 are the modern tools) |
| Carry patches as a clean series against pinned snapshot sources | Adapt | Reproducible image build | The talk wants one clean, tested patch per feature against the latest upload (about 55:05); fit with snapshot.debian.org pins is our note |
| Apply a rule change to all packages in one scripted step | Adapt | CI and package repo | Same idea as the "replay one change across 34 packages" example |
| Arch (tla/baz) tooling itself | Not for us | None | Abandoned (our note); Git is the tool today |

## Debian packages, tools and commands named
- git, tla and baz (GNU Arch), svn, cvs, svk, darcs ("Darks" in the transcript), mercurial, bzr, monotone
- dpatch, quilt, dpkg-source, debian/rules, debian/changelog, debcommit
- pbuilder (clean build chroot)
- a future dpkg source format with subdirectories (called "dpackage 2" in the talk, UNCERTAIN; our guess: closest to what later became source format 3.0)
- vcs-pkg mailing list, Debian maintainer scripts (postinst)

## One line from the talk
"There is one branch for every downstream distinct feature."
