<!-- SPDX-License-Identifier: Apache-2.0 -->
# Rust BoF

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=pMXzr0O7HYw |
| Event and speaker | DebConf20 (2020), per the archive link in the transcript header. A BoF (open discussion) with members of the Debian Rust team, the Go team and the FTP team; individual speakers are only partly identified by first name or nickname in the recording |
| Length | 45 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — good background on why statically linked Go/Rust code is hard to track for security rebuilds; no direct build change for us |

## The answer first
This is a 2020 group discussion about how Debian packages Rust code, and why that was clogging the archive.
The useful lesson for OneMind is about static linking: when a Go or Rust program is built, its libraries are baked in.
A security fix in a library means the program must be rebuilt, and someone has to know which programs used it.
Most useful thing to do: make sure every Go (and any future Rust) binary we ship records exactly which library versions went into it, and that our SBOM and CVE gate read that record.

## What the talk says
- [00:00] The chair sets the agenda: how Cargo crates map to Debian packages, the NEW queue, and static linking in general. Cargo is Rust's own build and package tool; a "crate" is a Rust library. The NEW queue is where Debian's FTP team hand-checks any package name never seen before.

- [03:35] Members of the Go team join because the Go world has the same static-linking problem and want to learn from Rust's approach. Another attendee, heard as "Geeks" (probably Guix, UNCERTAIN), says he packaged Rust mainly to get Firefox building.

- [07:00] The FTP team (archive gatekeepers) explains how trouble began: one Rust package had a "Provides" line (list of virtual names it offers) longer than 256 KB, bigger than the package itself.

- [07:30] Many Rust uploads also land in NEW because the automatic tooling adds a new, essentially empty binary package. The FTP team says it reviews every new binary package for licence, namespace and usefulness, and will not give the Rust team an exemption for now.

- [10:05] The release team has also noticed: tangled Rust dependencies make it hard to move packages into testing, and removing all Rust from testing to let it come back gradually was considered.

- [11:17] Why it is tangled: the release tooling works on source packages. Rust packaging avoids loops between binary packages but creates loops between source packages, which the tooling cannot always resolve in one step.

- [13:05] Root cause: the Debian Cargo tooling makes a separate binary package for each Cargo "feature" (an optional part of a library) that needs an extra dependency. Features that need nothing extra go into the Provides line instead. Upstream uses features partly to break dependency loops.

- [16:12] Proposed fix, not yet built at the time: a per-package setting that collapses many features into one binary package.

- [17:30] The second multiplier is versions. Rust lets two versions of the same crate live in one program; Debian usually allows only one or two. The team tries to get upstreams to move to the newest version, but doing this by hand is a lot of work for a small team.

- [21:40] The Go team asks the key operational question: when a library gets a security fix, how do you find and rebuild everything that baked it in? The Rust answer: library packages hold source code only, so only the "leaf" packages with real programs need rebuilding. No one in the room knows of a tool that finds those automatically.

- [25:05] The Go team says the FTP team asked them to stop using the Built-Using field (a control-file field naming the source packages compiled into a binary), so they are looking at a Rust-style "X-Cargo-Built-Using" field. They plan a tool to submit binNMUs (rebuild-only uploads) and note that Architecture: all packages cannot be binNMUed.

- [26:24] Haskell in Debian has a working rebuild system, but its problem differs: it must rebuild the whole library chain from the compiler up. Debian's design assumed C-style dynamic linking, where rebuilds are rare; static languages break that assumption.

- [28:44] Security question: if three versions of a crate are in the archive, which one gets fixes? Answer: Rust upstreams usually accept updates quickly and follow semantic versioning (version numbers that signal breaking changes), so one current version is the goal.

- [30:24] Go avoids the explosion because it does not map features and usually keeps one version, with a separately named source package in rare cases such as old and new protobuf bindings.

- [34:30] The FTP team's real objection is not reviewer effort. Asked whether metadata or patterns could fast-track review, the FTP representative says review is not the problem; they simply do not want the archive in a state where binary packages multiply this way.

- [41:48] People problem: several Rust contributors had nearly stopped because of the blockage. A viewer's chat note says .buildinfo files (Debian's record of the exact build environment) can show which crate versions built a binary.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Record the exact Go module versions inside each of our Go binaries (Go embeds this; read it with `go version -m`) and feed it into the per-image SBOM (our note) | Adapt | Go daemon and CLI, SBOM, Trivy CVE gate | Static linking hides libraries from the Debian package list; a CVE scan of .deb names alone misses them |
| Keep the .buildinfo file for every .deb we build ourselves and store it with the release (our note) | Take | Our own .deb packages, reproducible build | The talk names .buildinfo as the fallback record of what went into a binary |
| When a Go or Rust library CVE appears, rebuild only our leaf programs (the ones that ship binaries) and re-run the image build | Adapt | Release process, CI | The talk explains only leaf packages need rebuilding in static languages |
| Prefer Debian-packaged Go/Rust programs over vendoring our own where Debian has them, so Debian's security team owns the rebuild (our note) | Take | Image package list, house rule "Debian native first" | Debian does the rebuild tracking work for packages it ships |
| Track the Debian Rust and Go team tooling (debcargo, dh-golang) and whether Built-Using or a newer field is the current practice (our note) | Watch | Packaging guidelines | The talk is from 2020; practice may have moved on |
| Splitting crates into many feature packages, as Debian's Rust team does | Not for us | Packaging | We do not package Rust libraries; that is Debian's job |

## Debian packages, tools and commands named
- cargo — Rust's build and package manager — talk discusses mapping it into Debian packages
- debcargo — Debian Rust team tool that turns a Cargo.toml into Debian package sources — used by the Debian Rust team (heard as "depth cargo")
- Built-Using — Debian control field naming sources compiled into a binary — standard Debian field; Go team was asked to stop using it
- X-Cargo-Built-Using — Rust team's own control field for the same purpose — used by the Rust team (exact spelling UNCERTAIN)
- binNMU — rebuild-only upload of a package without source changes — Debian mechanism
- .buildinfo files — record of build environment and versions — Debian mechanism, mentioned in chat
- dh-golang — Debian Go helper ("golang helper" in the recording) — Debian Go team tool
- NEW queue, testing auto-removal after 60 days — Debian archive processes
- Debian bug 901827 — a request that dpkg support depending on several versions of a package (number as heard; UNCERTAIN)

## Open questions and things to verify
- This is a 2020 discussion. Whether the FTP team later relaxed NEW review for Rust, or debcargo got feature collapsing, is not covered (our note: check the Debian Rust team pages).
- Whether Debian's Go team now uses Built-Using, X-Go-Built-Using or something else is not settled in the talk.
- No tool for automatically finding which leaf packages to rebuild after a library fix was known at the time.
- Speaker names are partly misheard ("Silwold/Silvol", "Zimmin/Zimine", "Wookiee"); the chat contributor is given as kpcyrd. Treat all names as UNCERTAIN.
- The 256 KB Provides line figure and bug number are as heard; UNCERTAIN.

## One line from the talk
"quite good at solving the general case"
