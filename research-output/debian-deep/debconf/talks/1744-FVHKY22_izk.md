<!-- SPDX-License-Identifier: Apache-2.0 -->
# vcs-pkg.org

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=FVHKY22_izk |
| Event and speaker | DebConf9 (2009, per the archive link in the transcript header). A discussion session (BoF) led by the founder of the vcs-pkg effort, who is not named in the recording; many audience members speak |
| Length | 102 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a long open discussion on tracking package patches in version control; no decisions, mostly 2009 tool debates |

## The answer first
This is an open discussion about using distributed version control (Git, Bzr, Mercurial) to maintain Debian packages and share patches with other distributions. It ends with agreement on principles, not on tools. For OneMind it supports one habit: keep our own packages and changes to Debian packages as clean, tracked patches.

## What the talk says
- [00:31] The vcs-pkg effort began because package maintainers used very different, sometimes extreme, version-control set-ups. The goal is a shared way to keep packaging changes under version control, across Debian, Ubuntu, Fedora and others [05:09].
- [06:13] The vision: a fix made in another distribution should be one click to pull, stay tracked for years, and stay linked to later changes, instead of being a patch copied by email.
- [10:06] Early worry: putting upstream sources into the packaging repository could keep unlicensed files in the history forever. Others argued nobody had yet been forced to rewrite history, and that it can be done if a legal demand arrives [14:07, 19:29]; one participant said it had already happened to an upstream of a Debian games package [12:25].
- [21:02] Main agreement: standardise the interfaces and the concepts (what a patch is, where it goes), not one workflow or one tool. Debian's build command is already a shared interface [23:42, 24:47].
- [29:12] Open design questions: should each patch stand alone or be a series that depends on the previous ones; how to name branches (for example a "debian/" or "upstream/" prefix) [45:46]; and what metadata (bug number, description) a patch should carry [53:00].
- [54:05] Pull, not push: each distribution publishes its patches; others choose whom to follow and get notified when a patch changes. A central approval step was rejected [56:25]. Distribution-specific patches (branding) should be marked so others can skip them [61:46].
- [70:19] Pain point: doing a one-off fix to someone else's package means first learning that package's patch system (quilt, dpatch, or hand edits). People want one easy way to make a change, ideally the same as upstream developers already use [87:11, 93:09].
- [76:25] Within Debian, one uniform way of changing packages would help teams such as security, who touch many packages [76:42].
- [85:00] The Debian system administrators were said to plan a source tree of all packages with patches applied, ideally in Git and tied to the snapshot archive [85:33].
- [84:14] Wish: an archive of unpacked sources with all patches applied, so code scanners can run on it; the new source format 3.0 helps a little [84:54].

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Package our own .debs with source format 3.0 (quilt) and keep packaging in Git with git-buildpackage (our note) | Take | Our own .deb packages, CI | Gives tracked, reviewable patches without inventing a workflow. |
| Keep every change to a Debian package as one small named patch with a reason and bug link | Adapt | Debian-native-first rule, patched packages | Matches the talk's call for patches that carry metadata and can be dropped when Debian fixes it. |
| Do not build a cross-distribution patch tracker | Not for us | none | The talk shows this is a large unsolved community problem. |

## Debian packages, tools and commands named
- git-buildpackage (git-build-package in the transcript)
- quilt, dpatch (patch systems), cdbs
- Debian source format 3.0
- dpkg-buildpackage, debian/rules
- mr (multi-repository tool by Joey Hess)
- bzr, git, darcs, mercurial, svn, cvs (version control)
- bugs-everywhere (in-repository bug tracking), Launchpad Harvest, Debian BTS and PTS
- Lintian lab, Debian snapshot archive
- Gitorious (hosting, named in passing)

## One line from the talk
"We should standardize the interfaces."
