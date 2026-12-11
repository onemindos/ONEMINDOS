<!-- SPDX-License-Identifier: Apache-2.0 -->
# Modernized packaging tutorial and practical challenge of DEP-5

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=vanb-dSUEDE |
| Event and speaker | Osamu Aoki, who maintains the Debian maintainer documentation and input-method packages. Event not stated in the talk; the recording sits in the DebConf17 archive. |
| Length | 19 minutes |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — useful background on debmake and machine-readable copyright files for our own .debs; little else for us |

## The answer first

The speaker rewrote the beginner packaging guide around his tool debmake and explains the pain of DEP-5, the machine-readable `debian/copyright` format. His key point: tools can scan source files and draft the copyright file, but humans edit it, nobody re-checks it on later uploads, and licences drift.

Most useful thing for OneMind: when we package our own .debs, generate `debian/copyright` with a tool, keep the machine draft next to it, and re-check it in CI so licence changes are caught. This feeds our licence tracking.

## What the talk says

- [00:30] History: the original New Maintainers' Guide began in 1999 on debhelper 2 and dh_make. He took it over and patched it over about 12 years as debhelper changed versions, adding multi-arch, symbols files and library naming notes, until it became messy.
- [01:55] debhelper 7 brought the short `dh` command style. He also moved the docs off the old debiandoc SGML format and uses po4a for translations.
- [03:21] Problem: the packaging tools themselves were poorly documented. He rewrote the uscan manual (uscan finds and downloads new upstream releases) and added features; he wants better signature and Git repository support.
- [04:14] Modern packaging needs to cover dh 9/10, Autotools and CMake builds, gettext, multiple upstream tarballs (dpkg source format 3), and several binary packages from one source. dh_make did not handle these well.
- [06:23] So he wrote debmake (heard as "DevMake"/"DEVMAKE"), released for Debian stretch after a delay caused by adding a DEP-5 copyright template generator.
- [07:28] DEP-5 benefit: less about machines, more that a human reviewer can see every file's licence in one place. It became expected for new packages to be accepted.
- [08:33] Problems: no enforcement on later uploads. He saw a package change licence while its copyright file kept the old one, and it was still accepted. Nothing on the archive side checks it automatically.
- [09:32] Format limits: MIT-style licences come in many variants, each with a company name. The X.Org server's old-style copyright file lists around 60 MIT-like variants. His test suite has 75 MIT variants and 180 licence templates.
- [12:02] Autotools files carry many small licence exceptions that nobody copies by hand. His tool can emit them, but its default skips them.
- [13:05] licensecheck has improved and is widely used. He saw a tool or build system (he says CDBS, then "GDBC or something"; UNCERTAIN) store machine-generated copyright output under the debian folder, an idea he wants to copy.
- [13:44] Other DEP-5 generators exist: his own (generator plus verifier), a Python one in python-debian, and a Ruby one.
- [14:05] Method difference: licensecheck matches parts of the text; debmake takes the top comment block of each file, groups identical blocks, then does strict-to-loose full-text matching, and can verify a copyright file against the source.
- [17:36] The new tutorial is built around debmake with a small custom sample source, so learners can try every variation on a tiny package. It targets dh 10. He asks for feedback, perhaps a font package example.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Use DEP-5 format for `debian/copyright` in every OneMind .deb | Take | Our own .deb packages, licence tracking | The talk says DEP-5 is expected for new packages and easy for reviewers; (our note) it also feeds our DFSG/AGPL flags and SBOM |
| Run licensecheck (or debmake's verify mode) in CI and fail if source licences differ from `debian/copyright` | Adapt | CI, licence tracking | The talk's main gap is that nobody re-checks after the first upload; running it in CI is (our note) |
| Keep the machine-generated licence scan as a file beside the human-edited copyright file | Adapt | Our own .deb packages | Lets us see what a human changed, as the talk suggests |
| Use dh (debhelper) short style and debmake or dh_make to start new packages | Take | Our own .deb packages | Standard Debian route; follows our Debian-native-first rule |
| Use uscan with signature checking for any upstream we package | Watch | Kits, offline packs | Verifies upstream tarballs; talk says signature support was being improved |
| Follow the tutorial's version numbers (dh 10) as-is | Not for us | — | Outdated; current debhelper compat levels are much higher (our note) |

## Debian packages, tools and commands named

- debhelper / `dh` — helper suite for building packages — in Debian.
- dh-make (dh_make) — older package skeleton generator — in Debian.
- debmake — newer skeleton and DEP-5 copyright generator — talk says released for stretch.
- uscan (in devscripts) — watches for new upstream releases — in Debian.
- licensecheck — scans source files for licences — in Debian, widely used per the talk.
- python-debian — Python library with a DEP-5 generator — in Debian.
- CDBS — older build system — named as using stored machine output.
- po4a — translation tool for documentation — in Debian.
- debiandoc-sgml — old documentation format he moved away from.
- dpkg source format 3.0 — allows multiple upstream tarballs.

## Open questions and things to verify

- Which DEP-5 generator the talk calls the Ruby one is not named (UNCERTAIN).
- The CDBS example package name is unclear ("GDBC or something"; UNCERTAIN).
- Whether Debian's archive now checks copyright files automatically; the talk says it did not then (our note: lintian checks some things; verify).
- How this fits SPDX-based SBOMs we produce; the talk does not cover SPDX (our note).
- The talk's tool versions (dh 10, stretch) are old; check debmake's current state and whether it is still maintained before adopting it.
- "DevMake" in the transcript is read here as debmake; the context strongly supports this.

## One line from the talk

"The biggest advantage is human reviewer friendly."
