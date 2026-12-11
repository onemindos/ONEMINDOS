<!-- SPDX-License-Identifier: Apache-2.0 -->
# Live packaging workshop

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=AH3_ODbp6yI |
| Event and speaker | DebConf23 (from the archive link). Speaker introduced only as "Andreas", a Debian developer of 25 years who runs the Debian Med team |
| Length | 113 minutes |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — a clear, hands-on picture of the standard Debian packaging workflow; useful for our own .deb files, but no new technique |

## The answer first
This is a live, unscripted session where a veteran Debian developer turns an upstream project (GNOME Kiosk) into a Debian package and hits real errors along the way. It does not finish the package. For OneMind it is a good map of the "normal" Debian toolchain: debhelper, a debian/ folder, a watch file, a clean build chroot, lintian and a machine-readable copyright file. The single most useful thing: our own .deb files are built by a custom script today, so we should at least run lintian on them and build them in a clean chroot, the way Debian does.

## What the talk says
- [00:47] The workshop is about doing packaging live and solving the problems that come up, not reading docs aloud. Helpful background: Makefiles, diff/patch (wrapped by quilt, a patch-stack tool), git, debhelper (the helper that does most of the build work) and lintian (a checker that flags packaging mistakes).
- [01:58] Debian runs as a "do-ocracy": the person who does the work decides. An ITP (Intent To Package bug) works; an RFP (Request For Packaging) usually does not, because nobody else has time.
- [03:04] Manuals: the Debian Med team policy, the Developers Reference, the New Maintainer Guide. For help: the debian-mentors mailing list and IRC channel; he also offers mentoring and sponsoring (uploading for non-developers).
- [05:54] Tools to install: dh-make (makes a package skeleton), debhelper, devscripts, fakeroot (pretends to be root during builds), gnupg (signing), lintian, and pbuilder or cowbuilder (build inside a minimal clean chroot with only the declared build dependencies). sbuild is the alternative many others use. Optional: cme (config model editor that tidies metadata), build-essential, git-buildpackage.
- [09:28] The audience suggests projects. He picks GNOME Kiosk (a stable 44.0 release, tagged, active upstream). A Go project is set aside mainly because he wants a package that gives more trouble to show (the Go team has a helper that makes a near-ready package); Haskell is set aside as unfamiliar.
- [19:45] First checks before starting: `apt search` to see if it is already packaged, then Salsa (Debian's GitLab) to see if someone has started. He strongly recommends working in a team space on Salsa, with the team as Maintainer and yourself as Uploader.
- [25:16] A source package is upstream code plus a debian/ folder: changelog, control, copyright, rules, watch. He copies the folder from an existing GNOME team package (Balsa, name as transcribed) as a template. The first changelog entry just says "Initial release" and targets UNRELEASED; the skeleton from dh_make (at 46:29) also adds a line that closes the ITP bug once the package is accepted.
- [31:53] The watch file tells uscan (a tool) where to look for new upstream releases. He insists on writing it first so you are always told about new versions. His attempt fails (wrong GitLab host), so he downloads the tarball by hand.
- [40:51] dh_make builds a skeleton. Classic beginner mistake shown live: the tarball must be renamed to name_version.orig.tar.gz. He deletes most of dh_make's example files as noise.
- [48:27] The control file explained: Section, Priority optional, Maintainer, Rules-Requires-Root: no, Build-Depends, Standards-Version (the Debian Policy version, 4.6.2 at the time), Homepage, Vcs-Browser/Vcs-Git, Architecture any/all, Multi-Arch, Depends with ${shlibs:Depends} and ${misc:Depends}, Recommends and Suggests, short and long Description rules.
- [59:00] Architecture field: `any` builds on every Debian architecture, `all` is for arch-independent files (shipped without rebuilding), or you list architectures by name. There is no "any except arm" option, so excluding one architecture means naming all the others and editing the file when new ones appear. A big data-only part is split into an `all` package to save mirror space.
- [62:53] Dependencies: Depends is what must be installed; Recommends is installed by default unless the user turns recommends off; Suggests is optional. `${shlibs:Depends}` and `${misc:Depends}` are filled in by debhelper.
- [56:05] Audience question: tools to turn upstream dependency lists into Build-Depends exist per language (he names dh-r for R and a Go helper); ask the language team.
- [68:41] debian/rules is a Makefile that usually just calls `dh`. Hardening flags (compiler security options) should be on if the build works. Meson is the upstream build system here.
- [71:42] Salsa CI runs the build, autopkgtest (Debian's installed-package test runner) and lintian on every push.
- [73:34] Building with pbuilder fails step by step: missing dh sequence for GNOME, then a team-specific debian/control.in file that overrides control, then missing libmutter, libsystemd, cmake, gnome-desktop and dconf build deps. He uses `apt-file search` to find which package holds a missing file. Extra build deps only waste time; missing ones break the build.
- [89:33] Audience asks how to build one package for both Debian 11 and 12; he answers only "join the matching team" (here, Debian Python).
- [99:06] debian/copyright: use the machine-readable format, state Source, Upstream-Contact, license per file group (here GPL-2+), and point to /usr/share/common-licenses. Use `grep -ri copyright` to find files with other authors.
- [106:19] Next steps he did not reach: finish build deps, fix the watch file, push to Salsa with CI, file the ITP with reportbug, then find a sponsor in the team.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Run lintian on every .deb we produce (the onemind CLI .deb and our own packages) and fail CI on errors | Take | CI, our own .deb packages | Our CLI .deb is assembled by a custom script and only smoke-tested; lintian catches policy mistakes for free (our note) |
| Build our .deb packages in a clean chroot (sbuild or pbuilder) against the pinned snapshot, not on the runner host | Adapt | Image build, reproducibility | Proves the declared build dependencies are complete, same idea as the talk's pbuilder use |
| Write a machine-readable debian/copyright for every package we ship | Take | Licence tracking, SBOM | The talk recommends the machine-readable format; it is parseable and fits our DFSG/AGPL licence gate (our note; whether our CLI .deb already ships one was not checked) |
| Keep a debian/watch (uscan) for any upstream we package ourselves | Adapt | Our own packages, CVE scanning | The talk says uscan warns when upstream has a new version; that would feed our update and CVE work (our note) |
| Use apt-file search when a build says a file is missing | Take | Developer practice | Cheapest way to map a missing header or library to a Debian package |
| Look at Debian's GNOME Kiosk work before building our own kiosk session | Watch | Wayland desktop, kiosk mode | House rule: Debian native first; check whether gnome-kiosk is now packaged in Debian 13 (our note, not verified) |
| Upstream-style Debian team workflow (ITP, sponsors, Salsa team spaces) | Not for us (yet) | Community | Only matters if we later push our packages into Debian itself |

## Debian packages, tools and commands named
- debhelper / dh — main packaging helper — talk says it is the standard Debian tool
- dh-make (dh_make) — creates a package skeleton — installed from Debian in the talk
- dh-r — R package helper — mentioned as the speaker's own R tool
- devscripts — collection of packaging scripts — Debian package
- fakeroot — fakes root during builds — Debian package
- gnupg — signing — Debian package
- lintian — policy checker — Debian package
- pbuilder / cowbuilder — clean-chroot builders — Debian packages
- sbuild — alternative clean-chroot builder — Debian package
- cme — config model editor for packaging metadata — optional tool
- build-essential — metapackage with compiler basics — Debian package
- git-buildpackage — git wrapper for packaging — Debian package
- quilt — patch manager — named as how Debian wraps diff/patch
- uscan with debian/watch — checks for new upstream releases — in devscripts
- apt search, apt show, apt policy, apt-file search — package lookup commands
- debian-policy — the Policy manual package (version 4.6.2 at the time)
- autopkgtest — runtime tests, run by Salsa CI
- Salsa CI — Debian's GitLab CI pipeline
- reportbug / WNPP — filing ITP bugs
- meson, cmake — upstream build systems seen in the build
- libmutter, libsystemd, gnome-desktop, dconf — build dependencies hit during the demo (exact -dev package names UNCERTAIN)

## Open questions and things to verify
- The speaker is only named "Andreas"; given Debian Med and 25 years it is very likely Andreas Tille, but the talk does not say the surname (UNCERTAIN).
- The package was never finished in the session; whether gnome-kiosk later entered Debian is not covered (our note: check `apt show gnome-kiosk` on trixie).
- Standards-Version 4.6.2 was current in 2023; Debian 13 likely uses a newer policy version (our note, not checked).
- The Go helper's name is never said (likely dh-make-golang, UNCERTAIN). The Python tool he could not name is also unknown.
- He mentions Salsa can enable CI without a debian/salsa-ci.yml file but does not say how.
- The Debian 11 plus 12 question (one .deb for two releases) got no technical answer; for us this matters if kits must install across releases.

## One line from the talk
"Every Debian developer has made this mistake, as I did it now."
