<!-- SPDX-License-Identifier: Apache-2.0 -->
# Automating Debian Packaging

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=f2a0VYIPtAQ |
| Event and speaker | Debian Reunion Hamburg 2022 (from the archive link); speaker introduces himself as "Jelma Vernoy" (likely Jelmer Vernooij, UNCERTAIN spelling), who works on the Debian Janitor |
| Length | 32 |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — handy tools to start and tidy our own .deb packages, but experimental and aimed at Debian maintainers |

## The answer first
The talk shows tools that write and fix Debian packaging automatically: lintian-brush fixes common lint warnings, deb-fix-build finds missing build dependencies by reading build logs, and debianize creates a first package from an upstream project.
They work best for simple Python, Node and Rust projects and give a starting point, not a finished package.
For OneMind, the useful part is: run lintian and lintian-brush on our own .deb packages in CI, and use debianize only as a first draft when we package a new Python or Rust component.

## What the talk says
- [00:28] The Debian Janitor is a bot that opens merge requests, mostly on Salsa (Debian's GitLab), to fix small packaging issues.
- [01:26] The Janitor is very conservative: if it cannot verify a change, it does nothing. The tools also have a bolder mode.
- [01:55] lintian-brush has a "YOLO" mode that makes as many changes as it can, some possibly wrong or opinionated.
- [02:11] Goal is not full automation, but to automate the easy work so humans can do the hard parts. Most upstreams lack the structured data for a high-quality package; Rust is an exception.
- [03:20] Targets simple packages, not big ones like glibc or LibreOffice.
- [03:37] What made this possible: nearly all packaging is now in Git, Vcs-Git fields point to the repo, autopkgtest (package tests run after build) is widely used, and debhelper (the standard build helper) is nearly everywhere and needs little configuration.
- [05:27] debian/upstream/metadata is a proposed (not accepted) standard holding the upstream repo and bug tracker URLs. A Janitor tool (likely guess-upstream-metadata, UNCERTAIN) fills it from setup.py, the README and more.
- [07:46] lintian-brush runs the fixes that Lintian (Debian's package checker) suggests. About 150 scripts fix roughly 200 kinds of issues, such as switching the homepage to HTTPS after checking it works. It respects Lintian overrides.
- [09:11] A build-log scanner uses regular expressions to find the line that explains a failure (for example a missing pkg-config file) and turns it into a generic error.
- [10:03] deb-fix-build loop: build in sbuild, scan the log, turn the error into a requirement, find the Debian package that provides it with apt-file, add it to Build-Depends, rebuild. If several packages match, pick by popularity. Stop on success or an unknown error. Slow, needs many regexes, only finds dependencies that break the build.
- [13:17] debianize combines this: find the latest upstream release in Git, detect the build system, read metadata, check for WNPP bugs (packaging requests), pick a name, write changelog, control, rules (with debhelper; pybuild for Python), use decopy for the copyright file, and a watch file.
- [16:09] Supported ecosystems: Python, Maven, Perl, Node, Go, R, Octave, Cargo, and plain configure/make. Runtime dependencies are still a gap.
- [17:00] Live demo on a Python project: debianize builds, finds setuptools missing, adds python3-setuptools, rebuilds successfully. Lintian still complains (no man pages, fonts in the wrong place, incomplete copyright).
- [17:41] The YOLO option was not yet in unstable; an "--uncertain" style flag did the same (UNCERTAIN wording).
- [20:48] "debianize -r" goes recursive: for a missing dependency not in Debian, find its upstream (for example via PyPI), debianize it, put it in a local apt repo, and continue. Works mostly for Python and Rust; he packaged five or six Rust crates in a row.
- [30:40] He calls the code prototype-like: tests exist for the edges of debianize but not much for debianize itself.
- [23:25] Q&A: the generated rules file is just a call to dh with the right build system; no multi-binary packages or install files yet. deb-new-upstream plus deb-fix-build handles new upstream versions. Python is the most tested; Python, Node and Rust most mature. Very experimental; bug reports welcome.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Run lintian on every OneMind .deb in CI and fail on errors | Take | Our own packages, CI | Cheap quality gate; Debian's own checker (our note) |
| Run lintian-brush (conservative mode) to auto-fix lint issues before review | Take | Our own packages | Fixes routine issues automatically, respects overrides |
| Keep our packaging minimal: debhelper with a plain dh rules file, plus autopkgtest | Take | Packaging standard | The talk shows this makes packages easy to automate and test |
| Use debianize to draft packaging for new Python or Rust parts (our note: for example the gateway; not the Go daemon) | Adapt | Packaging of new components | Saves first-draft time; must be reviewed by a human |
| Use deb-fix-build when a package fails on missing build dependencies | Adapt | Our build pipeline | Turns long logs into a concrete missing package |
| Do not use YOLO or recursive auto-packaging for anything we ship | Not for us | Release, licence tracking | Auto-made packages may have incomplete copyright files, which breaks our DFSG/AGPL licence tracking (our note) |
| Fill debian/upstream/metadata in our packages | Watch | Package metadata, SBOM | Helps tools find upstream repo and bug tracker; was not a formal standard then |

## Debian packages, tools and commands named
- Debian Janitor — bot that proposes packaging fixes — Debian service
- lintian-brush — auto-fixes Lintian issues — talk implies packaged in Debian (YOLO option not yet in unstable)
- lintian — Debian package checker — in Debian
- deb-fix-build — adds missing build dependencies from build logs — from the Janitor tooling (packaging status not stated)
- debianize (with -r recursive) — creates a first Debian package from upstream — experimental, from the same tooling
- deb-new-upstream — imports a new upstream version — same tooling (name UNCERTAIN)
- guess-upstream-metadata — fills debian/upstream/metadata — UNCERTAIN name
- debhelper / dh, pybuild — standard build helpers — in Debian
- sbuild — clean-chroot builder — in Debian
- apt-file — finds which package contains a file — in Debian
- decopy — drafts debian/copyright — Debian status not stated
- autopkgtest — post-build package tests — in Debian
- uscan (heard as "you scan", UNCERTAIN), vcswatch — find new upstream versions — Debian tools
- debcargo (heard "dep-cargo") — Rust crate packaging — mentioned, not used by debianize
- trends.debian.net — Debian packaging statistics site

## Open questions and things to verify
- Exact tool names and which Debian package holds them (likely the "ognibuild" and "lintian-brush" source packages, our note, UNCERTAIN). Verify what exists in Debian 13.
- Whether the Janitor and these tools are still active after 2022 (our note: verify).
- Go support was listed, but our Go daemon may need dh-golang and vendored modules; not discussed.
- "--uncertain" flag name is UNCERTAIN.
- Runtime dependency detection was a known gap.

## One line from the talk
"It's set up in such a way that it's really, really conservative."
