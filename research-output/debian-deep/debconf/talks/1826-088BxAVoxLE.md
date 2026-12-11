<!-- SPDX-License-Identifier: Apache-2.0 -->
# Packaging with version control systems

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=088BxAVoxLE |
| Event and speaker | The archive link in the header names DebConf8 (2008). The host introduces the speaker as Martin Kraft (spelling may be off, UNCERTAIN). |
| Length | 53 minutes |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — useful background on how Debian packages are kept in Git, but a 2008 workflow we will not copy |

## The answer first
The speaker shows how to keep a Debian package in Git, with upstream code, our patches and the debian/ folder on separate branches, then export clean patches. It also explains the new "3.0 (quilt)" source format. OneMind will have a few of its own .deb packages. The lesson is "keep patches small, separate and visible", not the TopGit tool.

## What the talk says
- [01:20] Package upkeep is mostly the same job in every distro. Only the first step (adding the debian/ folder) is Debian-specific. The speaker wants one shared repository per package across Debian, Fedora and Ubuntu.
- [05:37] He started vcs-pkg.org, a cross-distro, tool-neutral effort to agree on a packaging workflow with version control. Git, Mercurial and Bazaar can all do the needed things.
- [10:07] The new source formats (version 3) replace the old "orig tarball plus one big diff". Putting a whole Git or Bazaar repo inside a source package was proposed but drew objections: build machines would need those tools added, and Git might change incompatibly within ten years.
- [13:39] The speaker believes the winner is the "3.0 (quilt)" format. Changes live as separate patch files under debian/patches, and the packaging tool applies them for you. No more hand-written patch rules.
- [16:44] His workflow uses many branches: upstream, upstream-targeted features, Debian-specific changes, a main Debian branch, and a build branch. The tool pristine-tar rebuilds the exact original tarball from the repository.
- [21:03] TopGit (new then) keeps one branch per patch, lets patches depend on each other, and exports a clean patch series. It uses merging, never rebasing, so teams can share it.
- [25:23] A live demo shows creating two feature branches, merging them into a build branch, exporting patches, and moving to a new upstream release with tg update.
- [17:25] pristine-tar stores a small binary diff so anyone can rebuild the exact original tarball (same timestamps and checksum) from the repository.
- [40:00] He prefers keeping the full upstream source in the packaging repository, rather than only the debian/ folder as svn-buildpackage did, because disk is cheap and patching is less error-prone.
- [49:42] The speaker admits the workflow is too complex (about 16 branch groups) and asks for a wrapper tool that works at the level of "fix bug number N".

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Ship our own packages as "3.0 (quilt)" source with patches kept separate from upstream | Adapt | Our own .deb packages | Reviewers see exactly what we changed (our note: this is still the Debian default today) |
| Keep upstream tarballs reproducible and checked | Watch | Pinned snapshot builds | The pristine-tar idea matches our reproducible-build goal (our note) |
| TopGit and the many-branch workflow | Not for us | n/a | Too complex for a small team; the speaker says so himself |

## Debian packages, tools and commands named
- dpkg-source and the source formats "3.0 (quilt)", "3.0 (git)", "3.0 (bzr)"
- quilt, dpatch, debian/patches, debian/rules, debian/control
- git, bzr, mercurial, topgit (tg create, tg export, tg update, tg summary)
- pristine-tar, svn-buildpackage, mr
- git format-patch

## One line from the talk
"You can't rewrite history in two places at the same time." (said about rebasing)
