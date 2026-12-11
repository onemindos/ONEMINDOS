<!-- SPDX-License-Identifier: Apache-2.0 -->
# Looking Forward to Reproducible Builds

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=3jvAkpGpHMU |
| Event and speaker | DebConf21 (from the recording's archive path; the speaker greets "DebConf"); Vagrant Cascadian, Debian developer working on Reproducible Builds |
| Length | 24 min |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 4 — names the exact weak spots of rebuilding from snapshot.debian.org, which our image build depends on |

## The answer first
Reproducible builds means anyone can rebuild a package from source and get the very same bytes, so nobody has to trust the builder.
The talk (from the Debian 12 "bookworm" cycle) says the missing pieces for checking Debian's real archive were: getting .buildinfo files, getting old package versions from snapshot.debian.org reliably, and a tool to verify.
For OneMind the key warning: snapshot.debian.org was slow and dropped connections. Our image is built straight from it. Keep a local cache or mirror of every package our pinned snapshot uses, so a build never depends on that server being up.

## What the talk says
- [01:26] Reproducible builds: a way to check the path from source code to the binary you run, by getting bit-for-bit identical results.
- [01:55] The big hope for the bookworm cycle: "verification builds", which rebuild and compare against the packages Debian actually ships. Until then the test system built each package twice and compared, which does not prove the archive copy matches.
- [03:04] Arch Linux already does this: build info is inside its package format, it keeps an archive of old packages (with a fallback to archive.org), and has a simple user tool to verify.
- [04:08] Blocker one, .buildinfo files (a record of the exact build environment). The archive first threw them away, then kept them where only Debian developers could reach them. Now buildinfos.debian.net mirrors them in the archive's pool layout, but long-term-support and possibly security buildinfos may be missing.
- [05:49] Blocker two, snapshot.debian.org (the archive of every package version Debian ever shipped). Connections drop, bandwidth seems limited, and a build's timestamp only roughly tells which snapshot it used.
- [06:55] metasnap.debian.net helps: give it a .buildinfo file and it returns a suitable snapshot date, so fewer calls go to snapshot.debian.org. Even so, rebuilding is slow the first time. A caching proxy helps only after the first fetch.
- [08:03] A new mirror service was being built; at the time it held all amd64 binaries needed to reproduce buster-era packages from about 2017, with a public copy planned, possibly as snapshot.reproducible-builds.org. The people thanked are heard as three names; most likely Johannes Schauer Marin Rodrigues and Frédéric Pierret (UNCERTAIN).
- [09:54] Verification tool: debrebuild, with a newer Python version and an older Perl one in devscripts. The speaker dreams of an rsync mirror holding only packages that rebuilt successfully.
- [10:42] dpkg's "fixfilepath" build flag is now on by default. It tells the compiler to strip build paths from binaries, but the compiler command line itself often still gets embedded. A better fix reads the path from an environment variable instead.
- [12:09] Nearly the whole Essential set (the packages every Debian system must have) is reproducible; only Perl was left, with a patched upload planned. Most of build-essential (the packages assumed present to build anything) is reproducible too.
- [13:24] Remaining problems: binutils and GCC ship test log files inside their .debs, which breaks reproducibility. The speaker suggests shipping such data as side metadata, like debug symbols. Linux kernel documentation is not reproducible, though the kernel images are.
- [15:13] About 350 packages that build-essential depends on fail to build reproducibly or fail to build at all; he sent patches for at least 30.
- [16:28] Debian Live images: Roland Clobus made most variants reproducible, with tests on jenkins.debian.net. The night before the talk many were failing again: you can only prove something is not reproducible, so it needs constant monitoring.
- [17:22] Outside Debian: NixOS reached 100% for its minimal image (then slid back), F-Droid and Maven Central made progress. Bootstrappable builds (building the compiler from a tiny auditable seed) helps defend against "trusting trust" attacks, where a compiler hides malware in what it builds.
- [19:44] Q&A: maintainers can see their package's result on tracker.debian.org with diffoscope output (a tool that shows exactly how two builds differ). Help on toolchains like GCC matters most. PDFs from TeX Live need an extra variable alongside SOURCE_DATE_EPOCH (a fixed build time) to respect it.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Cache or mirror every .deb our pinned snapshot uses (for example apt-cacher-ng in CI, or a stored copy per release) | Take | Image build (mmdebstrap from snapshot.debian.org) | The talk reports dropped connections and bandwidth limits. (our note) Our base build fetches straight from snapshot.debian.org with no cache today |
| Keep the double-build byte comparison and run it on every release | Take — we already do this (rootfs repro check) | CI, image build | The talk stresses reproducibility slips back unless checked all the time |
| Use diffoscope when our repro check fails | Take | CI | Shows exactly which bytes differ, faster than reading tar listings |
| Record the build environment of our own .debs (a .buildinfo file) and publish it with each release | Adapt | Our .deb packages, SBOM | Lets others verify our builds the way the talk wants for Debian |
| Try debrebuild on a few Debian packages in our image to check they match the archive | Watch | Supply-chain checks | Shows whether "verify against the archive" works today; (our note) it is in devscripts |
| Keep SOURCE_DATE_EPOCH set for every tool, including docs and PDF builds | Take | Image build, docs | The talk shows some tools need extra settings to respect it |
| Follow bootstrappable builds | Watch | Long-term trust story | Interesting for sovereignty pitch, far from our needs now |

## Debian packages, tools and commands named
- .buildinfo files — record of a package's build environment — Debian archive stores them
- buildinfos.debian.net, buildinfo.debian.net — services that publish buildinfo files — Debian services
- snapshot.debian.org — archive of all past Debian packages — Debian service
- metasnap.debian.net — maps a buildinfo to a snapshot date — Debian service
- debrebuild — rebuilds a package from its buildinfo — Perl version in devscripts, newer Python version
- devscripts — Debian developer helper scripts — Debian package
- dpkg (fixfilepath build flag) — Debian's package tool — on by default per the talk
- diffoscope — shows differences between builds — linked from tracker.debian.org
- tracker.debian.org, tests.reproducible-builds.org, jenkins.debian.net — Debian web services
- perl, binutils, gcc — core toolchain packages with reproducibility issues
- live images (Debian Live) — being made reproducible
- TeX Live and SOURCE_DATE_EPOCH — PDF tool and fixed-time variable
- Arch Linux, NixOS, F-Droid, Maven Central, GNU Guix — other projects named, not Debian

## Open questions and things to verify
- Given in 2021: snapshot.debian.org's reliability and the planned reproducible-builds snapshot mirror may have changed. (our note) Check the current state before deciding how much to cache.
- Whether LTS and security buildinfo files now reach buildinfos.debian.net; the speaker was unsure himself.
- Whether Debian 13 now runs verification builds against the archive. (our note) Check reproduce.debian.net or similar; not stated in the talk.
- The TeX Live extra variable is heard as "force source date equals one"; (our note) likely FORCE_SOURCE_DATE=1. UNCERTAIN.
- The thanked names are heard as "Johanna Schauer, Maren Rodriguez, Frederic Perrier". (our note) Probably two people, Johannes Schauer Marin Rodrigues and Frédéric Pierret. UNCERTAIN.
- The "fix file path" feature name is heard loosely; (our note) the dpkg feature is fixfilepath, part of the reproducible feature area.

## One line from the talk
"It's not a destination. It's a continual re-evaluated process."
