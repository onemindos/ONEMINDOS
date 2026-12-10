<!-- SPDX-License-Identifier: Apache-2.0 -->
# Reproducible Buster and beyond

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=F8_wUWibrO8 |
| Event and speaker | DebConf18 (per the archive link in the transcript header); the Reproducible Builds team, introduced as Benjamin Hof, Chris Lamb, Holger Levsen, Steven Chamberlain and Vagrant Cascadian (spellings corrected from the speech-to-text, UNCERTAIN) |
| Length | 45 min |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 4 — the clearest case for why our image must rebuild bit-for-bit, plus the exact causes of drift and the tool (diffoscope) to find them |

## The answer first

A reproducible build means anyone who builds the same source gets the exact same file, byte for byte. That lets a second party prove a released image was not tampered with on the build machine.
OneMind already builds its root file system twice and compares hashes. This talk tells us how to go further: vary the build environment on purpose, use diffoscope to explain any difference, and have a second, independent machine rebuild each release.
The most useful thing to do: add diffoscope to the reproducibility check so a failed comparison says why, not only that it failed.

## What the talk says

- [00:49] Three stories show the risk. A developer is forced to publish binaries that do not match her public source. A distribution's build servers are compromised through an admin's laptop. A laptop is tampered with in a hotel room. In each case the source looks clean and the binaries are not.
- [05:21] The gap: people can audit source, but nearly everyone installs ready-built binaries. Nothing proves the two match.
- [06:02] The fix: everyone starts from the same source, the build always gives the same output, and people compare checksums (short fingerprints of a file). One builder with a different result is a signal to investigate.
- [08:45] This also removes the reason to attack a builder at all, because the change would be caught quickly.
- [09:28] "Reproducible" here means identical bytes. It does not mean pinned dependency versions or a build that works offline.
- [10:16] Why builds differ today: unordered hash tables, parallel build steps, timestamps (the biggest cause), build directory paths, the order the file system lists files, and the user, group or umask of the builder.
- [12:59] Other gains: a security patch changes only what it should in the binary, build caches hit more often (saving time and energy), unused build dependencies show up, and many ordinary bugs surface.
- [15:30] Debian's test since 2014 builds each package twice while changing as much as possible: clock (some machines run in the future), host name, file system, time zone, language, user ID, kernel and CPU. A new idea from the conference: also build twice in the same environment to find a different class of bug.
- [17:02] Results: 24 packages were reproducible in the first manual test in 2013; about 93 percent at the time of the talk when the build path is kept fixed, and lower (around 86 to 88 percent) in unstable where the path is varied and after the move to GCC 8.
- [19:18] diffoscope compares two files in depth. It unpacks archives inside archives until it reaches something readable and shows a layered difference, also as HTML. It supports many formats through plug-ins, and a web service exists for those who do not want its many dependencies. No difference shown does not prove a package is reproducible.
- [24:39] News since the year before: infrastructure moved to Salsa (Debian's GitLab), a sprint in Berlin, a project logo and its own website because the effort is wider than Debian.
- [27:02] Build paths: GCC writes the build directory into binaries, which also leaks private information. A new GCC option rewrites that path to a fixed value. Other tools (PDF generators, Cython, OCaml, Erlang, Go) embed paths too.
- [29:45] Others: Arch Linux about 80 percent, openSUSE about 93 percent, NetBSD and FreeBSD have shown their base systems (not the ports) can be 100 percent reproducible, though the infrastructure to do it routinely was not in place. Tails ships fully reproducible ISO images even though some packages inside are not reproducible. OpenWrt and coreboot reach 100 percent for some targets.
- [31:14] Next step for users: a public append-only log server (like certificate transparency) plus checks in apt, so every installation sees the same archive even if the signing key is stolen, and any outsider can run a monitor. This was a prototype aimed at the release after buster. in-toto is named as related work.
- [34:42] What was still missing: Debian policy only says packages "should" be reproducible; installer images are not; packages are not yet compared against the real archive; .buildinfo files (the record of the exact build environment) are not public or mirrored; binary-only rebuilds (binNMUs) cause clashes; funding for people had run out.
- [37:10] The 93 percent figure measures test rebuilds of source, not the binaries Debian actually ships. Closing that gap needs other Debian teams.
- [39:37] The warning from the previous release: stretch shipped a dpkg able to build reproducibly, but the packages were not rebuilt with it, so stretch was less reproducible than it could have been. A capable tool is not enough; everything has to be rebuilt and checked.
- [41:20] The goal for .buildinfo files: publish the official one for each package on the mirrors, signed, so third parties can rebuild and publish signed statements that they got the same result.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Build the image twice and compare hashes in CI | Take (we already do this) | Image build (`make repro-check`) | The repo builds the root file system twice with a fixed SOURCE_DATE_EPOCH and compares. That is the core of the talk. |
| Run diffoscope when the two builds differ and attach its HTML report to the CI run | Take | Image build, CI | Today a mismatch prints the first differing entries. diffoscope explains the cause down to the file inside the archive. It is in Debian. (our note) |
| Vary the environment between the two builds: host name, time zone, locale, user ID, build path, and a different runner | Adapt | CI, self-hosted runners | Debian finds most bugs by changing these on purpose. Two builds on the same runner hide path and host leaks. |
| Rebuild each release on a second, independent machine (lab server) and publish both hashes with the release | Adapt | Release process, TUF metadata, SBOM | This is the talk's whole point: a single compromised builder gets caught. One cloud runner plus the lab box gives us two witnesses. (our note) |
| Publish a build record per image: snapshot date, package list, tool versions | Adapt | SBOM, release notes | Debian's .buildinfo idea. Our pinned snapshot plus SBOM is most of it; make it enough for an outsider to rebuild. |
| Make our own .deb packages and kits reproducible: fixed timestamps, sorted file lists, path rewriting in Go and C builds | Take | Our .deb packages, kits, Go daemon | The talk's list of causes is a checklist. Go and GCC both embed build paths unless told not to. (our note) |
| Extend the check to the full disk image and the installer image, not only the root file system | Adapt | Installer image, RAUC bundle | Debian's installer images were not reproducible at the time, while Tails showed a whole ISO can be; ours should be measured too. Signatures must be compared apart from content. (our note) |
| A public transparency log for releases | Watch | Update system | A prototype in the talk. TUF already limits a stolen key; a log would add public proof later. |

## Debian packages, tools and commands named

- diffoscope — deep comparison of files, archives and images — in Debian (formerly called debbindiff).
- dpkg — produces .buildinfo files; a clash on source uploads was an open bug — in Debian.
- sbuild — Debian's package build tool — in Debian.
- .buildinfo files — record of the environment used for a build — Debian format.
- binNMU — binary-only rebuild of a package — Debian process.
- GCC — the C compiler; new path-rewriting option (the talk does not spell it; likely `-ffile-prefix-map`, UNCERTAIN) — in Debian, patch present for GCC 7 and missing for GCC 8 at the time.
- apt — would gain verification against a log server — in Debian; the change was a prototype.
- Salsa — Debian's GitLab service — infrastructure.
- tests.reproducible-builds.org and buildinfo.debian.net — public test results and a build-record store — services.
- in-toto — framework for proving how software was built — named as related work.
- Tails, OpenWrt, coreboot, Arch Linux, openSUSE, NetBSD, FreeBSD, Yocto — other projects doing the same work — named for comparison.
- sha1sum, sha256sum, cmp — plain tools for comparing files — named.

## Open questions and things to verify

- All numbers are from the time of the talk. Debian's current reproducibility rate and whether .buildinfo files are now public should be checked before quoting. (our note)
- Our check covers the root file system. Is the signed installer image and the RAUC bundle also compared, with signatures set aside? (our note)
- Does our second build run on a different machine with a different path and user? If not, some drift is invisible. (our note)
- Packages we take from Debian are only as trustworthy as Debian's builders. The talk says shipped binaries were not yet checked against rebuilds. Watch Debian's rebuilder work. (our note)
- The exact percentages for unstable were spoken loosely ("88 or 86") and are UNCERTAIN.
- The name of the person who wrote the GCC patch was garbled (UNCERTAIN), as were the hardware sponsors' names ("Profit Bricks", "CodeSync"; likely ProfitBricks and Codethink).

## One line from the talk

"Most users are basically installing pre-compiled software."
