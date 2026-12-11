<!-- SPDX-License-Identifier: Apache-2.0 -->
# De-vendor orig.tar.gz: gnulib and more

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=PUvmfy6XCpc |
| Event and speaker | DebConf24 (from the archive link in the transcript header); speaker introduced as Simon (surname not stated; he says he maintains the gnulib package) |
| Length | 18 min |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — good supply-chain background that matches our "build from source" stance |

## The answer first
Many Debian packages ship copies of gnulib (shared C helper code) hidden inside upstream tarballs, with generated files nobody reviews. The xz attack used exactly this gap. The speaker proposes rebuilding from clean git source plus a pinned gnulib. For OneMind it is a useful pattern for our own packages.

## What the talk says
- [00:25] gnulib is a pile of reusable C, m4 and shell code used by many popular packages. Upstream authors copy it in with a bootstrap script and ship the result in the release tarball.
- [01:41] So every package carries a different gnulib version. The copy exists in the tarball but not in upstream git, and layouts differ, so reviewing it is hard.
- [03:04] The xz incident hid its malicious file among such derived files, because people rarely read them.
- [03:49] A security bug in gnulib would mean patching every package separately.
- [04:25] Tarballs also hold generated build files. Debian is meant to regenerate them, but this is fragile. [05:00] He says autoreconf was never meant for that job.
- [05:50] Proposal: build from upstream git, run the bootstrap script to regenerate gnulib files, and use the exact gnulib commit upstream used, taken from a git bundle shipped in the Debian gnulib package.
- [07:49] Filter the tarball (Files-Excluded) so only files that are in upstream git remain. [09:17] A patch helper (named dh-gnulib-patch as heard, UNCERTAIN) would let Debian fix gnulib bugs centrally.
- [06:19] Catch: a pinned-from-git gnulib may differ from the version upstream used, and gnulib promises no API or ABI stability, so the exact upstream commit must be reproduced.
- [13:30] Idea for Go packaging: ship a git bundle of a Go library so dependents can pick any commit, instead of packaging every version.
- [11:50] Open issues: some maintainers find repacking not worth it, git becomes a build dependency (bootstrap concern for new architectures). He tried it on his small libntlm package. [16:15] From Q&A: shallow clones work for many packages but break those that read git tags or the git log.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Build our own .debs from git tags, not unreviewed tarballs | Adapt | Our .deb packages, reproducible image | Same trust goal as the talk; fewer unseen generated files (our note) |
| Prefer Debian-built packages over our own vendoring | Take | House rule, SBOM | One shared gnulib copy in Debian is easier to patch than many in our code (our note) |
| Add vendored-code detection to licence/SBOM checks | Watch | SBOM, Trivy gate | Hidden copies like gnulib escape CVE scanners (our note) |

## Debian packages, tools and commands named
- gnulib, autoconf, autoreconf
- debhelper (dh) and debian/rules
- autopkgtest
- git, git bundle
- Files-Excluded (debian/copyright; used with uscan, our note)
- inetutils, libntlm, xz-utils (the incident)

## One line from the talk
"Debian is tarball centric"
