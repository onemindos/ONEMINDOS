<!-- SPDX-License-Identifier: Apache-2.0 -->
# Project ESSTRA: A software suite to enhance software transparency and traceability in the software supply chain

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=7ucevxFV_AE |
| Event and speaker | DebConf25 (per the archive link; the first speaker calls it his first DebConf). Speakers: Takuya Namae (name as heard, UNCERTAIN spelling), Sony Group Corporation, ESSTRA developer; and Hideki Yamane, a Debian Developer for over ten years who packaged ESSTRA for Debian. |
| Length | 32 minutes |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — sharpens how we think about SBOMs (list what is really compiled in), but the tool only covers GCC-built C/C++, and most of our own code is Go and Python |

## The answer first

ESSTRA is a Sony tool, now packaged in Debian, that records which source files were actually compiled into each binary and stores that list (plus licences) inside the binary itself. Sony found only about 9% of the source files in the packages they checked ended up in the binaries, so licence review can shrink a lot.
For OneMind the idea matters more than the tool: our SBOM should describe what is really inside the image, not every file in every source package. The most useful next step is to try `dwarf2sources` (a Debian tool named in the Q&A that reads debug info, works for Rust and needs no compiler plugin) on our own compiled binaries, and keep Syft for package-level SBOMs.

## What the talk says

- [00:10] Introductions: the ESSTRA developer from Sony (first DebConf) and Hideki Yamane, a long-time Debian Developer.
- [01:46] The Sony speaker leads licence compliance for Sony's Linux-based system software, handling over 500 source packages a year. He moved into compliance after studying the licences in Chromium.
- [02:53] The question: which source files were compiled into a given binary? It matters for licence compliance and security.
- [04:03] SBOMs (Software Bills of Materials, a list of what is inside a piece of software) are now part of the US cybersecurity order and the OpenChain ISO standard. To be accurate they must reflect how open source is really used.
- [05:36] Source packages hold many files never built into the binary: docs, tests, optional features. Treating the whole package as "included" causes extra licence work. What ships should equal what is in the SBOM, which should equal what must meet licence terms.
- [08:16] Real cases: a package under licence X where a scanner also found licences Y and Z, with no way to tell if those files were compiled; and a package whose program and library had different licences, sharing a "common" folder containing both.
- [10:16] ESSTRA stands for Enhancing Software Supply Chain Transparency and Traceability. Its core is a GCC plugin (an add-on loaded into the GNU C compiler), switched on with `-fplugin`. It hooks the compiler's include-file and end-of-unit callbacks, and writes the list of files into a new ELF section (a named data area inside the binary). No source changes are needed.
- [12:03] A Python helper (name heard unclearly, probably the ESSTRA utility script; UNCERTAIN) can add licence data with an update command, show it, or remove it.
- [12:37] Result: on 187 Debian binary packages used in Sony's products, about 350,000 source files existed, but only about 30,000 (8.8%) were compiled in.
- [13:36] Worked OpenSSL example: build and install the plugin, edit GCC's spec file (its default-settings file) so the plugin loads automatically, build OpenSSL normally, see a new `.esstra` section, show the file list as YAML, scan files with FOSSology to get an SPDX tag-value file, then merge licence data into the binary.
- [17:05] Why open source it: help upstream authors spot unintended files in their binaries, and invite feedback. Plans: support LLVM/Clang and CI/CD use. Thanks to a tool author (name heard as "amai hamel", possibly Armijn Hemel, UNCERTAIN) who extended his BANG tool to read it.
- [19:13] Hideki Yamane: ESSTRA is packaged in Debian unstable and synced to Ubuntu. His idea: enable it by default in Debian for licence and security work, putting the metadata in debug packages so normal packages stay small.
- [22:10] Limits: GCC only (no Clang, Rust or Go), known bugs with LTO (link-time optimisation), and today each package's `debian/rules` must be changed. He asks for advice and help with infrastructure for an archive-wide test.
- [24:54] Q&A: the embedded absolute file paths break reproducible builds and should be fixed. A security/LTS team member sees value in finding vendored code (copies of other projects bundled inside a package) and wants Go and Rust support.
- [26:50] An Apertis developer (distribution name heard unclearly, UNCERTAIN) says they read source lists from DWARF debug data instead, which also works for Rust; the tool is `dwarf2sources`, in Debian. Other questions: output is SPDX 2.3, with SPDX 3 under consideration; suggestion to rebuild the whole archive with the plugin via `dpkg-buildflags` or a modified build image, then run autopkgtest.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Try `dwarf2sources` on the compiled binaries in our own .debs (Go daemon, CLI) to get a "files really built in" list | Adapt | SBOM per image, our .debs | Works from debug info, no compiler plugin, and the talk says it handles Rust; Go also emits DWARF (our note, verify). |
| Keep Syft package-level SBOMs (SPDX 2.3) as the main artefact; add file-level detail only for our own code | Take | SBOM, CI | (our note) We already use Syft and SPDX 2.3, as far as the repo shows; file-level data for all Debian packages is overkill for us. |
| Watch ESSTRA if Debian starts shipping its metadata in debug packages | Watch | SBOM, Trivy gate | Then we could pull file-level licence data from Debian for free instead of generating it. |
| Use the 8.8% finding to scope licence review: review what is shipped, not whole source trees | Adapt | licence tracking (DFSG, AGPL flags) | Cuts review work for kits and offline packs. |
| Check any build-time metadata we embed for absolute paths before enabling it | Take | reproducible image build | The talk's Q&A: absolute paths break reproducibility, which our pinned snapshot build depends on. |
| Plan an SPDX 3 move only when Syft, Trivy and Debian tooling support it | Watch | SBOM | The talk shows tools are still on 2.3. |

## Debian packages, tools and commands named

- ESSTRA (package `esstra`, UNCERTAIN exact name) — GCC plugin plus Python utility recording compiled source files — the talk says it is in Debian unstable and synced to Ubuntu.
- GCC (`-fplugin`, spec file) — GNU compiler and its plugin option — in Debian.
- dwarf2sources — lists source files from DWARF debug info — the talk says it is in Debian.
- FOSSology (heard as "Phosphology") — licence scanner producing SPDX files — not stated in the talk whether it is in Debian.
- SPDX 2.3 / SPDX 3 — SBOM file formats.
- BANG — binary analysis tool by a developer heard as "amai hamel" (UNCERTAIN) — extended to read ESSTRA data; Debian status not stated.
- OpenSSL — example package built with ESSTRA.
- dpkg-buildflags — injects compiler flags into Debian builds — in Debian.
- autopkgtest (heard as "auto package tests") — Debian's install-time test system — in Debian.
- debian/rules — the per-package build script.
- A build service heard as "DAPDIN" for archive-wide rebuilds with a modified base image — probably debusine, UNCERTAIN.
- LLVM/Clang, Rust, Go — toolchains not yet supported by ESSTRA.

## Open questions and things to verify

- Exact spelling of the Sony speaker's name and of the ESSTRA utility command name. UNCERTAIN.
- Whether ESSTRA reached Debian 13 "trixie" or only unstable; the talk only says unstable and Ubuntu.
- Whether the absolute-path and LTO problems have been fixed since DebConf25.
- Whether Debian adopted the "metadata in debug packages" idea; it was only a proposal seeking feedback.
- (our note) Does `dwarf2sources` handle Go binaries well, and do our builds keep DWARF data (Go `-ldflags=-w` strips it)?
- The distribution of the `dwarf2sources` speaker was heard as "approaches"; likely Apertis. UNCERTAIN.

## One line from the talk

"What is included in our software is what should be listed in the SBOM."
