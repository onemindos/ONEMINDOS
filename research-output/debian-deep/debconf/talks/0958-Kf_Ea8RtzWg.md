<!-- SPDX-License-Identifier: Apache-2.0 -->
# Autodeb: Automatic Packages for Everything

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=Kf_Ea8RtzWg |
| Event and speaker | DebConf18 (from the archive link in the transcript header); speaker gives his first name as Alexandre and says it is a Google Summer of Code project with a mentor named Luca |
| Length | 28 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a good pattern (auto-build, auto-test before upload) for our own package CI, but the service itself was an early student project |

## The answer first
Autodeb is a service that automatically builds backports and new-upstream versions of Debian packages, runs their tests, and offers an upload queue that tests your package before it reaches the real archive. OneMind cannot rely on the service, but the idea is worth copying in our CI: build every own .deb in a clean room and run its autopkgtest before anything is published.

## What the talk says
- [00:40] Updating or backporting a package is often simple and repetitive: fetch the new version with uscan, refresh patches, build, upload. Most of it can be automated. A backport means rebuilding a newer package for the stable release.
- [01:16] People update slower because things can break after upload: failed builds on other architectures or broken reverse dependencies (packages that use yours). Some teams already have tools such as "rebuild all the things" and autopkgtest on reverse dependencies [01:52-02:07].
- [03:14] Backporting everything would copy all of testing, which is not wanted. Backports must stay a small set that works together and does not break a stable install [03:19-03:49].
- [05:09] Autodeb has two goals: generate and publish backports and new-upstream packages, and let maintainers test their package and its reverse dependencies before every upload.
- [06:36] Backport candidates come from the archive tool's web API, about 17,000 at the time, including many with unmeetable build needs. New-upstream candidates come from the public Ultimate Debian Database, about 6,000, based on watch files [09:11].
- [08:06] Every build runs autopkgtest, and a failing test counts as a build failure. Only amd64 for now; all release architectures are the goal. Results are published in a repository, so one can pull a single package using apt pinning [09:36].
- [10:05] Success rates on 1,000 each: 45% of backports and 31% of upgrades built. Top cause: patches not yet refreshed automatically; others were unmeetable dependencies and the tool's own bugs [10:26-11:16].
- [12:04] The upload queue accepts only source uploads, builds, runs tests and forwards to the real archive queue if it passes. It gives instant feedback and a REST API. Q and A: it will never upload to the main archive itself, since unverified upstream code could slip in [20:48-21:06]. Automatic pull requests on Salsa are planned, starting with the Go team, but nothing is committed to the maintainer's git today [19:35-20:12]; dgit-style git workflows were discussed but source packages are the only universal standard [22:46-23:44].
- [14:16] Runs on Debian's Amazon Web Services account at auto.debian.net, wiped weekly while in development [14:31]. Code is Go with Ansible for the infrastructure [18:39-18:47]. Login is through a Salsa account plus the maintainer's PGP key, so uploads are tied to a person [16:08-16:34].
- [26:53] For every package built, a one-package repository is created so even non-technical users can try it. A Salsa or GitLab CI job can call the REST API to test a change [26:09-27:03].
- [24:30] The speaker thinks the value is the information (it builds, here is the log, you can install it), not the patch itself [24:37-25:11].

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Gate every own .deb on a clean build plus autopkgtest before publishing | Adapt (our note) | CI on GitHub Actions, our own .deb packages | Same idea as the upload queue, using Debian-native tools |
| Rebuild reverse dependencies of a changed own package | Adapt (our note) | Image build, SBOM | Catches breakage before the image build fails |
| Use Autodeb's public repository for backports | Not for us | Pinned snapshot image | (our note) The packages are built by a robot, not reviewed by people, and the speaker calls them unverified; we pin to exact snapshots |
| Watch for similar automatic "new upstream" signals | Watch (our note) | CVE gate | Could feed our update planning |

## Debian packages, tools and commands named
- uscan, debian/watch
- autopkgtest
- dput and dput-ng (patched to show HTTP errors on failed uploads)
- Debian Archive Kit (dak) web API, Ultimate Debian Database (UDD)
- dgit, git-import-orig, quilt patches
- Salsa (Debian GitLab), backports repository, apt pinning

## One line from the talk
"detect as much issues as possible as early as possible"
