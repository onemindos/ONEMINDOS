<!-- SPDX-License-Identifier: Apache-2.0 -->
# Static linking pitfalls, harms and challenges

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=bIf9naMIjQ0 |
| Event and speaker | DebConf25; Bastien Roucariès (says he works at a research lab at a Paris-area university; lab and university names are garbled by speech-to-text, UNCERTAIN; his own name spelling is also from speech-to-text) |
| Length | 22 |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 4 — our Go daemon, Go/Rust apps (k3s, NATS, Headscale, restic) and bundled web UIs are exactly the "static" code our CVE gate can miss |

## The answer first
Static linking means a program carries its own copy of a library instead of sharing the system one.
When that library gets a security fix, every program holding a copy must be rebuilt, and nobody tracks all the copies.
For OneMind this matters because much of our box (k3s, NATS, Headscale, restic, our own Go daemon) is Go, which Debian links statically.
The most useful step: make our SBOM and Trivy gate record what each Go/Rust binary embeds (Debian's Static-Built-Using field, Go build info), and rebuild our own binaries when an embedded library gets a fix.

## What the talk says
- [00:20] Static linking is a heavy burden for a distribution. It eats volunteer time, and Rust and Go in Debian stable lack proper security support because of it. The speaker calls the copies problem the "clone attack".
- [01:19] Why static linking happens, part one: some languages lack a stable ABI (the binary contract that lets a shared library be swapped). Go and Rust have none, so Debian links them statically. OCaml and Free Pascal can now link dynamically; the Debian wiki is out of date on this.
- [02:32] Part two, "vendoring" (copying another project's source into your own tree, also called bundling). Reasons: technical debt (LibreOffice needing a very old library copy), laziness (Dart downloading its dependencies at build time), and working around ABI mismatches.
- [03:42] A worked example: Node.js copied a C library (libuv, UNCERTAIN from audio) into its tree. A build-flag mismatch for large files on 32-bit made the shared version corrupt memory, a remotely triggerable bug, so upstream simply bundled.
- [04:37] Part three, JavaScript bundling (browserify, webpack): browsers have no file system, so everything is packed into one file, now even C libraries compiled to JavaScript. Government sites and GitLab ship this.
- [05:43] Part four, inlining: header-only C++ libraries such as Boost, and link-time optimisation, scatter a library's code into every program. A bug there means rebuilding every dependent, even indirect ones. He cites an ImageMagick overflow in inline code.
- [06:37] "Attack of the clones": near-identical code copies across many programs. No tool tracks them, so each is patched and rebuilt by hand. He says an academic study from about four years earlier found around 100 days to fix all dependents and a median of 11 days, and that it is getting worse. Hardening flags do not help.
- [07:58] What Debian has today: an "embedded code copies" file in the security tracker, filled in by hand, and a Static-Built-Using field (records which source packages were baked into a binary; the transcript says "dependency tracker", probably the package control data, UNCERTAIN), filled from an automatic build variable. Go and Rust use their own variants; there is no common helper, so entries are filled by hand.
- [08:46] binNMU (a rebuild of a package with no source change) is the best tool for refreshing static copies, but dependency versioning around it is messy, and it cannot clean up inlined code without several rebuild passes.
- [09:51] Detection: he wrote a static checker for minified or browserified JavaScript that ships without source (regex based, does not scale; the talk does not name the tool, probably lintian, UNCERTAIN). He mentions an EU-funded, AI-based academic tool that spots bundled patterns in binaries (name UNCERTAIN, sounds like "Mantia").
- [10:50] Reproducible builds help: they keep secure code secure and insecure code insecure. While moving from insecure to secure code, he suggests rebuilding in passes until the result is reproducible, like bootstrapping a compiler.
- [11:55] Debug symbols (DWARF, which Debian distributes) record which functions were inlined. A new tool (name UNCERTAIN) builds an SBOM from them, which could find vulnerable copies across the archive.
- [12:54] For JavaScript he needs a binNMU that works for architecture-independent packages (the phrase is garbled in the transcript, UNCERTAIN) so a whole ecosystem can be rebuilt after a security fix. JavaScript and Java teams also lack soname-bump style release tracking, so fixes break other packages.
- [13:41] His manual trick: take a security patch, keep only the removed lines, and search Debian code search for them (heard as code.search.debian.org, probably codesearch.debian.net, UNCERTAIN) to find copy-pasted vulnerable code. He suggests automating this with fuzzy code search.
- [14:51] Proposal: a "transiently stable ABI", frozen only for the life of one stable release, would let Go and Rust link dynamically in stable. an ABI checking tool (he calls it ABI Tracker, UNCERTAIN; it compares binaries and debug symbols, and he says it is packaged for Debian) could decide when a soname bump is needed; he wants a web service around it.
- [16:29] "Leaf static linking": let intermediate packages stay dynamic and bundle only at the final program, so he guesses about 80 percent of packages could stay dynamic and only the other 20 percent need rebuilds. It may also work for other interpreted languages.
- [17:35] Conclusion: avoid static linking, also on energy grounds (rebuild farms burn power). He wants some checks added to debusine (Debian's new build and QA service, heard as "debusing"), because Salsa CI forgets earlier runs.
- [19:17] Q&A: DWARF data is easier to use than binary similarity search, but he wants both, DWARF first.
- [20:26] Q&A: why modern languages go static: language researchers optimise for speed with whole-program builds, and the hidden cost falls on everyone else; he compares it to dumping your garbage in the neighbourhood.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Make sure the Trivy gate scans Go binaries' embedded module list, not only dpkg package versions | Adapt | os/update scan gate, SBOM | We already run a Trivy-based scan gate; static Go code (k3s, NATS, Headscale, our daemon) hides CVEs from a dpkg-only view (our note) |
| Fill Static-Built-Using (via dh-golang / dh-cargo variables) in our own .deb packages | Take | Our .deb packages, Go daemon and CLI | Debian's own field for recording baked-in sources; gives the SBOM real data. The talk only says the field is filled from an automatic variable; which helpers do it is our note |
| Rebuild our Go daemon and CLI whenever the Go toolchain or a module gets a security fix | Take | Image build, CI | Static binaries do not pick up fixes from apt; a rebuild trigger is the only fix (our note) |
| Prefer dynamically linked Debian packages over vendored copies when Debian ships both | Take | Image package list, house rule | Follows "Debian native first"; one library update fixes every user (our note) |
| Ship debug symbols (dbgsym) metadata for our own binaries to CI artifacts | Watch | SBOM, CI | The talk suggests DWARF-based SBOMs; tooling is still emerging |
| Use the "removed lines" codesearch trick when a big CVE lands | Adapt | Security response runbook | Cheap way to check whether our own repos carry the vulnerable copy |
| Bundled JavaScript in our web UIs: keep source maps and lockfiles in the SBOM | Adapt | Desktop and gateway web UI, Market apps | Browser bundles are static linking too |

## Debian packages, tools and commands named
- Static-Built-Using — Debian control field naming sources baked into a static binary — described as existing in Debian
- embedded-code-copies — hand-kept file in the Debian security tracker — in Debian infrastructure
- binNMU — binary-only rebuild of a package — Debian practice
- lintian — Debian package checker; the talk only says "static checker", so the link to lintian is UNCERTAIN — in Debian
- codesearch.debian.net — search across all Debian source — Debian service (the talk's spelling is garbled)
- ABI Tracker (as heard; may be abi-compliance-checker, UNCERTAIN) — ABI comparison using binaries and debug symbols — talk says packaged for Debian but no web service
- reproducible builds — bit-for-bit repeatable builds — Debian project
- debusine — Debian's new build/QA platform — Debian project
- Salsa CI, piuparts, autopkgtest — Debian CI and test tools — in Debian
- webpack, browserify — JavaScript bundlers — mentioned, Debian status not stated
- Go, Rust, OCaml, Free Pascal, Node.js, libuv, Boost, ImageMagick, LibreOffice — examples

## Open questions and things to verify
- Exact names of the AI binary-pattern tool ("Mantia") and the DWARF-to-SBOM tool ("Estra"): UNCERTAIN, both misheard.
- The "100 days / median 11 days" study is cited without a reference; verify before quoting.
- Does our Trivy configuration read Go build info from binaries inside our image and in Market container images? Check os/update scan gate (our note).
- Do dh-golang and dh-cargo in Debian 13 fill Static-Built-Using automatically for our own packages? Verify (our note).
- The "transiently stable ABI" is a proposal, not something Debian has adopted.
- The Node.js library name in the example (libuv vs libev) is UNCERTAIN from the audio.

## One line from the talk
"They propose to change the whole car."
