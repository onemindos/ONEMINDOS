<!-- SPDX-License-Identifier: Apache-2.0 -->
# Git and Debian Packaging

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=XwdAaGGmAzY |
| Event and speaker | DebConf12 (2012, per the archive link in the transcript header); a panel discussion (BoF) with panelists introduced by first name only as Ansgar, Joey and David, plus audience members |
| Length | 46 |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — useful principles for keeping our own .deb packaging in git, but a 2012 debate about a format Debian never adopted |

## The answer first
This is an open discussion about keeping Debian packages in git. It opens with a demo of the
experimental "3.0 (git)" source format, where the source package is a single git bundle.
The format worked but was not allowed in the Debian archive, mainly because full git histories are too big to review.
The lasting lesson for OneMind: anyone should be able to clone one of our package repositories and build it
with one standard command, with no hidden scripts. Either the checkout is ready to build, or debian/rules
regenerates what is missing.

## What the talk says
- [00:00] Panel format, no slides, shared notes in a Gobby document. The moderator admits the demo is of no practical use in Debian itself, because the archive refuses the format.
- [03:00] Demo: fetch a Perl team package with debcheckout, change debian/source/format to "3.0 (git)", commit, and build. The source package (.dsc) then lists just one file: a git bundle (git's single-file export of a repository).
- [05:44] dpkg treats it like a native package because there is no separate upstream tarball. Unpacking with dpkg-source -x simply clones the bundle. Shallow-history options exist to include less history.
- [11:10] A git bundle is a git pack file with a small header; it is a documented format readable by several git implementations, and as far as the speaker knows it holds no links to outside repositories (hedged).
- [12:03] Main weakness: the bundle carries the whole history. Even a smallish package had about a thousand commits; many projects have tens of thousands. No FTP master (archive reviewer) can review that.
- [15:04] An audience member notes full histories already live on Alioth (Debian's code hosting then). A panelist suggests bundling only one snapshot per recent Debian release and fetching deeper history from the hosting site; not implemented, and seen as the blocker.
- [17:36] Can you regenerate the upstream tarball (pristine-tar)? Yes, it is just a git repository, but many upstreams now publish only git with signed tags, so tarballs matter less. Others value Debian mirroring upstream releases worldwide; signed tags could serve that role.
- [21:03] A key practical problem: package git trees often cannot be built straight away because autoconf-generated files are missing. There is no standard for what a "Debian package in version control" must contain.
- [24:01] Agreed rule (credited to Ian in the room): either the checkout already contains the generated files, or debian/rules regenerates them. README.source notes are not enough; it must be automatic. Debhelper's autoreconf add-on (dh-autoreconf) handles this; several prefer regenerating, since old shipped autotools carry bugs.
- [28:37] Devil's advocate: needing git to read a source package is a barrier, for example on other Unix systems, or if git is replaced in ten years. Reply: Debian source packages were never meant for other systems; the real pain is git's user interface, so it must be hidden behind dpkg-source.
- [31:41] A participant says dpkg-dev itself should handle any archive source format transparently, as it does for "3.0 (quilt)".
- [33:01] Licensing and access: an audience member says the GPL means non-Debian users must get source easily, and git is not easy on non-Unix platforms. The panel replies that nearly any common format meets the legal need, and git.debian.org gives access. An IRC participant adds that other distributions need to see Debian's patches without learning a different version control tool each time.
- [34:55] A panelist (apparently Ian, UNCERTAIN) argues the Debian archive is effectively a very bad version control system: going from a package name to a building, changed, uploaded package can take an hour or more.
- [41:54] The same panelist wants git users and dpkg users each to keep their workflow, with standard automatic tools, including building the source package from a git push, which did not exist yet.
- [38:14] A derivative distribution (heard as "Kanaima", likely Canaima, UNCERTAIN) says it tracks all packages in git and uses git-dch for changelogs. A self-described git critic still accepts a git format, since other developers would keep using plain dpkg tools.
- [43:01] A participant warns about packages that cannot be built twice in a row because the build changes files in place.
- [44:02] Last question: import tarballs with debian/ on top, or use the real upstream repository plus a Debian branch? The panelist does both; the upstream repository makes cherry-picking upstream fixes easy, at some disk cost.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Rule for every OneMind .deb repo: clone, then one standard build command (dpkg-buildpackage or gbp buildpackage) works with no extra scripts | Take | Our .deb packages | The talk's central lesson; also helps reproducible builds |
| Keep packaging in git with git-buildpackage, upstream repo plus a Debian branch where upstream uses git (our note: DEP-14 branch naming) | Adapt | Our .deb packages / Debian 14 rebuilds | Easy cherry-picking of upstream fixes, as the panel says |
| Regenerate autotools output at build time (dh-autoreconf, default in debhelper compat 10+, our note) | Take | Our .deb packages | Avoids stale generated files; makes git checkouts buildable |
| Use standard 3.0 (quilt) or 3.0 (native) source formats, never 3.0 (git) | Take | Our apt repo | 3.0 (git) is not accepted by Debian (per the talk); few tools expect it (our note) |
| CI check: build each package twice in a row, and from a clean clone | Adapt | CI | Catches "cannot build twice" and missing-file problems raised in the talk |
| Look at dgit for working with Debian's packages as git (our note: grew from the push-to-build wish in this talk) | Watch | Rebuilds of Debian packages | Could simplify rebuilding Debian 14 sources on trixie |

## Debian packages, tools and commands named
- dpkg-dev / dpkg-source / dpkg-buildpackage — build and unpack Debian source packages — in Debian
- 3.0 (git) source format — source package as a git bundle — supported by dpkg-source but not accepted in the archive (per the talk)
- 3.0 (quilt) — the usual source format — in Debian
- git, git bundle — version control — in Debian
- debcheckout — fetch a package's packaging repository — in Debian (devscripts)
- git-buildpackage — packaging workflow on git — named as in wider use
- git-dch — changelog from git commits (part of git-buildpackage) — named (heard as "GIVDCH")
- pristine-tar — regenerate exact upstream tarballs from git — named
- quilt — patch manager — named
- debhelper, dh_auto_configure, dh-autoreconf / autoreconf — build helpers and autotools regeneration — named
- Gobby — shared live text editor used for notes — named
- Alioth / git.debian.org — Debian's code hosting at the time — named

## Open questions and things to verify
- The talk is from 2012. Alioth was replaced by Salsa (GitLab), and dgit later delivered much of the "build from git push" wish (our note; verify current status).
- Is 3.0 (git) still unaccepted in the archive today? (our note: believed so; verify.)
- Panelists' surnames are not stated; "Kanaima" (Canaima), "Bernhard Link" and "Jaroslav" are heard names, UNCERTAIN.
- The panel gave no conclusion on shallow histories; nothing was decided.
- Does our repo already have a "clone and build" check for every OneMind .deb? (our note; check when the apt repo task starts)
- How do generated files from other build systems (meson, cmake, Go vendoring) fit the "ready to go or rules regenerates" rule? Not covered.

## One line from the talk
"it needs to be automatic"
