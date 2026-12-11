<!-- SPDX-License-Identifier: Apache-2.0 -->
# ACC for abi breaks

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=hn_v4-lDngs |
| Event and speaker | DebConf14 (named in the transcript header); speaker's name not stated in the talk (only a contact handle at the end, spelling UNCERTAIN) |
| Length | 40 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 - a clear explanation of library ABI checks, but our own code is mostly Go and Python; it matters only for the few native libraries we package |

## The answer first
The talk shows how to catch a shared-library "ABI break" (a change that makes old programs crash against a new library) before upload, using the ABI Compliance Checker. It is a Debian maintainer's tool. For us it is background: it helps only if we ship our own C or C++ libraries in .deb packages.

## What the talk says
- [00:30] Libraries break compatibility by changing or removing symbols. The standard Debian guard is the symbols file checked by dpkg-gensymbols. It catches removed C symbols but not changed argument types or struct sizes (the ACC tool does see those).
- [01:20] For C++, symbol names carry more detail, but changes inside templates still slip past a symbols file. The ABI Compliance Checker (ACC) can see those.
- [01:37] Loose version ranges in dependencies make it worse: a package that is really broken can still be installed and then fail at run time.
- [02:26] Today breaks are usually found late: someone rebuilds many packages, builds fail, people complain. The speaker wants to find them earlier.
- [03:08] ACC has modes: compare a library against a saved dump, dump a whole chroot (for example an old release) and test whether a binary would run there without running it, and use headers or binary-only. Related tools named: ABI Dumper, a sanity checker (UNCERTAIN name) and, from the audience at 26:30, libabigail.
- [04:31] The speaker added a Debian helper (dhacc, spelling UNCERTAIN) that makes dumps at build time and fails the build if the new ABI is incompatible. It is set up like a symbols file: first upload, collect dumps per architecture, commit them.
- [06:03] Pain points: not every header compiles alone, so some must be excluded; the exclusion needs an XML file, which people dislike. Uptake in the archive is very low.
- [09:00] Open questions: where to keep dumps (in the source package, or on a central service), run as autopkgtest or at build time, and size (one architecture dump can be about a megabyte). Several attendees dislike big files in source packages; glibc maintainers rely on upstream symbol versioning instead.
- [34:50] A real hidden break example: GnuTLS 26 and 28 had clashing symbols, so a program that pulled in both indirectly crashed at run time. The speaker asks how such a clash could be detected.
- [22:22] The speaker prefers a build-time check because Debian builds on every architecture while autopkgtest then ran only on amd64 and i386. This matters for our arm64 images (our note).
- [10:10] For upstreams, a public tracker site scans every released version of a library and shows which versions broke the ABI.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep symbols files and tight shlibs dependencies for any C library we package | Adapt | Our own .deb packages | Cheap protection against silent breakage on A/B updates |
| Idea: dump a release chroot and test whether our binaries still fit, without running them | Watch | Update checks, kit compatibility | Could help check a "kit" against a new base image (our note) |
| Full ACC build-time gate | Not for us | CI | Our native library count is small; not worth the setup (our note) |

## Debian packages, tools and commands named
- dpkg-gensymbols, symbols files
- abi-compliance-checker, abi-dumper, libabigail, an "api sanity checker" style tool (UNCERTAIN)
- autopkgtest, debhelper add-on for ACC (name UNCERTAIN)
- debootstrap-style chroots, Debian CI, multiarch

## One line from the talk
"Why are you not using it?"
