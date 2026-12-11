<!-- SPDX-License-Identifier: Apache-2.0 -->
# Bootstrappable Debian BoF

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=ZZh_h2eZfk4 |
| Event and speaker | DebConf19 (2019), per the archive link in the transcript header; speaker not stated in the talk |
| Length | 41 |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — good background on "trusting trust" and why reproducible builds matter; little we can act on directly |

## The answer first
This BoF (an open discussion session) explains why Debian cannot be rebuilt from source alone: you always need existing binaries to compile new ones.
That leaves room for a hidden compiler backdoor (the "trusting trust" attack).
For OneMind, the practical takeaway is not to bootstrap Debian ourselves. It is to keep building from pinned snapshot packages,
keep our image builds reproducible, and check our own .deb packages for reproducibility, so a second rebuild can confirm the first.

## What the talk says
- [02:13] The speaker uses a yogurt analogy: you need yogurt to make yogurt. In the same way, Debian needs binary packages (compiled programs) to build binary packages from source.
- [03:48] So Debian is "not bootstrappable": from source packages alone, with no compiled tools, you cannot rebuild the distribution.
- [04:03] Reason one is freedom. Free software means you can study and change the source, so the source should be the real root of the system.
- [05:09] Reason two is security. He explains Ken Thompson's "trusting trust" attack: a tampered compiler can plant a bug in programs and copy itself into every new compiler build, so the bug never shows up in any source code.
- [07:24] Reason three is practical. Bootstrapping a new CPU architecture or a self-hosting language is painful, and embedded builders who cross-compile (build on one CPU type for another) feel this most.
- [08:38] Statically linked programs (programs that copy a library inside themselves) are not rebuilt when the library changes. Their binaries can then carry old, insecure code, and the exact source used may no longer be shipped, which is also a licence problem.
- [09:44] His goal: rebuild all of Debian from its sources plus a tiny, auditable binary seed. Combined with reproducible builds (same source gives the same bytes), the rebuild would prove the archive matches its sources.
- [11:26] He proposes four stages, from no kernel or tools at all up to a full Debian. The middle stage is roughly "only essential plus build-essential installed".
- [15:19] GNU Guix (a separate distribution) already builds everything in order from a small starting set, with no dependency loops. Its related Mes project tries to shrink that seed to a very simple C compiler. (Name heard as "MESS"; Mes is our correction.)
- [17:53] Debian cannot do that step today, because build dependencies form loops. The tool botch, by Johannes Schauer (name misheard), analyses the build-dependency graph to find where those loops could be cut.
- [18:42] Build profiles (a Debian feature for building a reduced version of a package with fewer dependencies) are how those loops are cut in practice. Results appear on bootstrap.debian.net, which he says is under-documented.
- [20:12] rebootstrap, by Helmut Grohne (name misheard), starts from one complete architecture such as amd64 and cross-builds the essential packages for another, such as arm64. It runs regularly in CI (automatic testing) with mixed results.
- [21:44] His own project "nbs" starts from a chroot (a minimal, separate root folder) holding only TCC (Tiny C Compiler) and musl libc. He is trying to compile dash, make, m4, flex and bison from there.
- [23:09] His other project, asmc, boots straight from a bootloader with no kernel. [25:49] Its seed is under 6 KiB of i386 code, mostly a compiler for "G", a stripped-down C-like language (reverse Polish expressions, one 32-bit int type, tokens split on spaces) built to make the compiler tiny. He has tested it on real hardware as well as in a virtual machine [23:58].
- [07:00] He says that in principle the trusting-trust problem applies to Debian too: today's compilers were built by yesterday's, back to some old bootstrap. He is not claiming it has happened.
- [12:42] A seed of only a few kilobytes could be disassembled and audited by hand, which is why he wants the starting binary as small as possible. Source code is always assumed to be open to audit; the worry is binaries nobody can check.
- [39:14] He shows a CI run: asmc builds a weak C compiler, uses it to build TinyCC, and gets as far as a patched iPXE (network-boot firmware). It cannot build Linux yet.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep building only from pinned snapshot.debian.org packages and record the exact package set in the SBOM | Take (we already pin snapshots) | Image build | It gives a fixed, checkable set of binaries to trust, which is the realistic answer to this talk's worry (our note) |
| Check that a second, independent image build gives the same bytes | Adapt | Image build, CI | Reproducibility is the property the speaker relies on to compare two rebuilds (our note) |
| Make our own .deb packages reproducible and check them with reprotest or diffoscope | Take | Our .deb packages | We control these sources, so we can prove our binaries match them (our note) |
| Watch for statically linked or vendored code in our Go daemon and Market images, and rebuild when a library CVE lands | Adapt | Go daemon, k3s apps, Trivy gate | The talk's static-library point applies directly to Go binaries (our note) |
| Use rebootstrap or cross-building to bring up a new architecture | Not for us | arm64 support | Debian already ships arm64, so we never need to bootstrap it ourselves |
| Follow Debian's full-source bootstrap work (Mes, live-bootstrap style projects) | Watch | Supply-chain trust | It may become something Debian offers later, but it is far from usable today |

## Debian packages, tools and commands named
- botch — build-dependency graph analysis tools for bootstrapping — the talk names it as a Debian tool; it does not say whether it is packaged
- build profiles — Debian feature for reduced builds with fewer dependencies — part of Debian, per the talk
- bootstrap.debian.net — web pages generated from botch — Debian-related service
- rebootstrap — scripts to cross-bootstrap a new architecture from an existing one — tested in Debian CI, per the talk
- build-essential — the minimal set of build tools — Debian package
- dpkg, dpkg-dev — Debian package tools — Debian packages
- GNU Guix and Mes — a separate distribution and its tiny-seed bootstrap project — not Debian
- tcc (Tiny C Compiler), musl — small compiler and small C library used as the seed in nbs — the talk does not say whether they come from Debian
- dash, make, m4, flex, bison — early tools nbs tries to build — not discussed as Debian packages
- iPXE — network-boot firmware that asmc can compile — not discussed as a Debian package
- nbs, asmc, G language — the speaker's own experimental projects — not in Debian

## Open questions and things to verify
- The speaker is not named. Speech-to-text heard the helpers' names as "Ioannis Schauer" and "Helmut Kohnner"; we read these as Johannes Schauer and Helmut Grohne, but treat that as UNCERTAIN.
- "MESS" is taken to be GNU Mes; "SMC"/"ASMC" is taken to be asmc (UNCERTAIN spelling).
- The talk is from 2019. Since then, full-source bootstrap work in Guix and live-bootstrap has moved forward a lot (our note); check where it stands now before citing it.
- Is bootstrap.debian.net still maintained? Check before relying on it.
- How reproducible are the Debian 13 packages we pin today? Check the reproducible-builds status (our note).
- Does any Debian 13 tooling (for example reproducible-builds rebuilders) let us check our pinned snapshot binaries against an independent rebuild? (our note)
- Which of our Go binaries embed libraries statically, and how do we trigger rebuilds when those libraries get CVEs? (our note)
- The audience asked about Forth and C compilers in assembly; the speaker's size figure for those ("tenths of kilobytes") is as heard (UNCERTAIN).

## One line from the talk
"In this sense, Debian is not bootstrappable."
