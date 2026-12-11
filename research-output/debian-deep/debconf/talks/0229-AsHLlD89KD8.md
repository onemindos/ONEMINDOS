<!-- SPDX-License-Identifier: Apache-2.0 -->
# De-vendoring Gnulib in Debian

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=AsHLlD89KD8 |
| Event and speaker | MiniDebConf Berlin 2024 (from the archive link in the transcript header). The chair calls the speaker Simon; no surname is spoken. |
| Length | 26 min |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — a good, concrete supply-chain lesson after the xz backdoor; it shapes how we judge source tarballs and our own .deb builds, but needs no big work from us |

## The answer first
Many core Debian packages ship their own old copy of Gnulib (shared C helper code) plus generated build files. That made the xz backdoor hard to spot. The speaker shows how to build from a stripped-down source tree and fetch one pinned Gnulib copy instead. For OneMind this is a rule of thumb for our own packages, not a new feature.

## What the talk says
- [00:12] Gnulib is a pile of reusable C, M4 and shell code. Core tools such as coreutils, grep, gzip, wget and nano each copy a different version of it into their release tarballs ("vendoring").
- [01:55] After the xz incident, it was clear that comparing a release tarball with the upstream git tree is hard, partly because of these copied and pre-generated files (he says the malicious code sat in such pre-generated files, and regenerating them would have dropped it [10:18]).
- [02:45] Debian already has a gnulib package, but nobody uses it to build other packages. If Gnulib had a security bug, every package would need its own manual patch.
- [03:12] Vendored files also have to be checked for licence and copyright on every release; not shipping them removes that chore.
- [04:21] A common belief is that running autoreconf regenerates every generated file. The speaker says that is wrong; it was never meant to, and it has only worked by luck.
- [05:04] The simple fix, a build-dependency on gnulib plus the upstream bootstrap script, has three problems: Gnulib has no releases, so the Debian copy may not match what upstream used; some files are not regenerated; and security fixes cannot be applied centrally.
- [08:27] His answer to the first problem: ship the whole Gnulib git history as a git bundle in Debian, and let each package pin the exact commit upstream used.
- [10:36] For the second: filter the release tarball to remove copied and pre-generated files before building. If it still builds, the package really is built from source. Upstreams could ship a plain git-archive instead.
- [13:58] For the third: a small helper, dh-gnulib-patch, applies a folder of fixes to the cloned Gnulib before use, working across many commits. The pattern was demonstrated on libntlm.
- [16:47] Recipe for a package: turn off the dh autoreconf step, clone Gnulib at the pinned commit, pull it in with the project's bootstrap script, apply the patches, then run the script's generate step.
- [20:25] Open issues: a new build dependency on git (the speaker was told git is multi-arch foreign, so cross builds are fine), and whether the pattern fits GNOME, Go and Rust packages. The Q&A asks why Gnulib works as copied code at all; the answer is portability and the cost of tiny shared libraries.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| For our own .deb packages, build from a git-archive style source tree and regenerate build files, never trust pre-built ones | Take | Our .deb packages, CVE gate | (our note) The talk argues this for Debian packages; applying it to our own .debs is our extension |
| Record in the SBOM when a package vendors a copy of other code (Gnulib or similar) | Adapt | SBOM, licence tracking | (our note) The talk raises legal audit of vendored files; scanner blind spots are our inference |
| Follow Debian's work on dh-gnulib-patch; do not build it ourselves | Watch | Image build | Debian native first; the fix belongs in Debian's own packages |

## Debian packages, tools and commands named
- gnulib (and its bootstrap script, with --pull and --gen), autoreconf, dh_autoreconf, debhelper
- dh-gnulib-patch (name as spoken, UNCERTAIN), git bundle, git archive
- libntlm, inetutils, coreutils, grep, gzip, wget, nano, bison
- Debian copyright file, FTP masters review

## One line from the talk
"Running autoreconf regenerates all files" is, he says, a basic misunderstanding.
