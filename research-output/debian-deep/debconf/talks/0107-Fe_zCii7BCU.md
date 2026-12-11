<!-- SPDX-License-Identifier: Apache-2.0 -->
# State of the javascript

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=Fe_zCii7BCU |
| Event and speaker | MiniDebConf Toulouse 2024 (from the recording archive name); Bastien Roucariès ("Rouca"), Debian developer working on ImageMagick and JavaScript (name spelling from speech-to-text) |
| Length | 21 |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — explains why Debian's JavaScript packages are few and hard to keep secure; mostly a warning for our bundled web UIs, not something we build on |

## The answer first
Packaging JavaScript in Debian is hard: thousands of tiny npm modules, bundlers that act like static linking, and C libraries compiled into the browser.
The Debian JavaScript team (the speaker says only three people) handles this with special tooling, but security tracking stays weak.
For OneMind: do not expect Debian packages to cover our web front ends. Treat every bundled JavaScript UI as a static binary: lock its dependencies, list them in the SBOM, and scan them with Trivy.
This talk pairs with the DebConf25 talk on static linking by the same speaker.

## What the talk says
- [00:36] Opens with the classic npm absurdity: a package that only checks whether a number is odd, with about half a million weekly uses (he says "popcorn", probably downloads or popularity, UNCERTAIN), seven versions in three major lines, and a dependency on a separate is-number package. The Debian archive team (FTP master) noted the metadata was bigger than the code. About 1,000 packages depended on such modules.
- [02:01] Patching each package did not scale. The fix (credited to Raphaël, UNCERTAIN) was "multiple upstream tarballs", a dpkg source feature used mainly for LibreOffice (code, docs and translations in one source package). It was made for one version per part, so it had to be adapted to carry many small modules with different versions.
- [02:43] Versioning trouble: the bundled modules have their own versions, so the team joined versions with "+~". That hit path length limits (ISO 9660 Rock Ridge/Joliet), crashed dak (Debian's archive software) on a rarely used path, then hit the 255-character file name limit.
- [04:25] Final scheme: main version plus "+~" plus a number computed from all components' major/minor/patch versions by a function that always grows when any part grows (the function's name is garbled in the transcript, UNCERTAIN; he works an example by hand). uscan (Debian's upstream-version watcher) supports it. He asks for volunteers to put it in Debian Policy.
- [06:01] Open issues: the checksum cannot express "+dfsg" (repacked for free-software rules) or git-snapshot versions. Debian versioning in general is under-specified; he notes security backport version strings only work by luck in some cases, and he filed a bug against the Developer's Reference about an undocumented version suffix (heard as plus-ready, probably +really, UNCERTAIN).
- [08:18] Building 10 to 20 components per package: a bash loop did not scale, so pkg-js-tools (a thin Perl layer over debhelper by Yadd, UNCERTAIN) builds and tests each component in order, and gives each a virtual "Provides" so others can depend on it. Breaks does not work against virtual provides.
- [10:11] Modern JavaScript is compiled from TypeScript and bundled with rollup or webpack, which he compares to GCC targeting a virtual CPU: he jokes about a new architecture triplet for ES2023, with older ECMAScript versions as sub-architectures, and credits Helmut's cross-compiling work. In Debian they patch packages to import libraries rather than bundle them.
- [12:11] New trend: C libraries (his examples: a regex library, zlib) compiled to JavaScript or WebAssembly (WASM, a portable binary format run in the browser), usually by copying the C source into a JavaScript repo. The security team may not know these copies exist.
- [13:36] His plan: use multiple upstream tarballs to add the JavaScript glue to the C library's own Debian package, so one source is used. This is static linking, so it needs Built-Using and binNMU (rebuild) support for architecture-independent packages, which Debian policy and process lack.
- [15:02] Progress: Salsa CI now rebuilds and tests all reverse dependencies automatically (shown for a TypeScript major bump), with help from a person named Josh (UNCERTAIN). Rust and other teams are interested; autopkgtest on Salsa may follow.
- [15:57] CommonJS versus ES modules (two incompatible JavaScript module systems): a thin wrapper converts one to the other so only one source version is kept.
- [16:52] Hard cases: WASM blobs in major projects whose source is lost; cryptography written in JavaScript for browser wallets, which he refuses because timing side channels cannot be proven absent in a virtual machine; a forked package with a new name; tool chains that need themselves to build (bootstrap loops).
- [19:07] Conclusion: JavaScript is unavoidable (taxes, school meal choice). The team is small and wants help; long-term goal is building Firefox and Chromium fully from Debian sources.
- [20:03] Q&A: Helmut points out the Go team's split between Built-Using (licence reasons) and Static-Built-Using (security reasons) and suggests the JavaScript team use the latter.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Treat each bundled web UI (desktop, gateway, Market front ends) as a static binary: lockfile in git, listed in the image SBOM, scanned by Trivy | Take | Web UIs, SBOM, CVE gate | Bundlers copy library code in; apt updates will never fix it (our note) |
| Rebuild front-end bundles when a scanned npm dependency gets a fix | Take | CI, release pipeline | Same rebuild rule as for static Go binaries (our note) |
| Use Debian's node-* packages only where they exist and fit; do not block on Debian packaging all of npm | Adapt | House rule "Debian native first" | The talk shows Debian's JavaScript coverage is limited by a tiny team (our note) |
| Refuse JavaScript or WASM blobs without source in our kits and Market apps | Take | Kits, Market review, licence tracking | The talk calls out WASM blobs whose source is lost; treating them as a licence (DFSG) and security risk is our note |
| Do not do cryptography in browser JavaScript; keep signing and keys in the gateway or YubiKey | Take | Capability gateway, key handling | Speaker's point about timing attacks in a VM (our note on where keys live) |
| Use Static-Built-Using in any of our own .debs that embed other code | Adapt | Our .deb packages | Debian's field for security tracking of embedded copies |
| Run reverse-dependency rebuild tests in CI when a shared library of ours changes | Watch | CI on GitHub Actions | Mirrors the Salsa CI reverse-dependency idea from the talk |

## Debian packages, tools and commands named
- multiple upstream tarballs (MUT) — dpkg source format feature for several upstream parts — in Debian
- pkg-js-tools — debhelper add-on for JavaScript packages (name heard as "package.js tools") — in Debian
- uscan — upstream version checker — in Debian, supports the checksum scheme per talk
- dak — Debian archive software — Debian infrastructure
- Salsa CI — Debian's GitLab CI pipeline — Debian infrastructure
- autopkgtest — package test runner — mentioned for Salsa
- Built-Using, Static-Built-Using — control fields for embedded code — Debian fields (Static-Built-Using from the Go team)
- binNMU — binary-only rebuild — Debian practice; missing for arch:all per the talk
- Debian Policy, Developer's Reference — Debian rule documents
- webpack, rollup, TypeScript, Node.js, WebAssembly — JavaScript tools; Debian status not stated
- zlib, ImageMagick, LibreOffice — examples

## Open questions and things to verify
- The talk is from 2024 (before Debian 13 was released); team size, tooling and policy may have changed since.
- How much of our own front-end code would be affected depends on which npm packages we bundle; check the lockfiles (our note).
- The C library examples ("extended regex library") are not named precisely in the talk; UNCERTAIN.
- Credited people ("Raphaël", "Yadd", "Capoe", "Josh", "Helmut") are heard only by first name or nickname; full names are not stated in the talk. UNCERTAIN spellings.
- The exact checksum versioning rule should be checked in the pkg-js-tools or uscan documentation before reuse.
- Whether Salsa CI reverse-dependency testing was merged upstream after this 2024 talk is unknown.
- Whether binNMUs for arch:all packages became possible in Debian since then: not stated (our note).
- The npm package in the opening example is "is-odd" by common knowledge; the talk does not spell it (UNCERTAIN).

## One line from the talk
"Help is welcome."
