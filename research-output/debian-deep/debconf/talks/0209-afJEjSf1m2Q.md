<!-- SPDX-License-Identifier: Apache-2.0 -->
# Reproducible Builds: The First Eleven Years

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=afJEjSf1m2Q |
| Event and speaker | The transcript header's archive link points to DebConf24 (2024). The speaker is introduced as Holger Levsen (heard as "Levson"), who says he has focused on reproducible builds for Debian since 2014. |
| Length | 40 minutes |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 4 — it draws the line between "we built it twice and it matched" (where we are) and "anyone else can rebuild it and it matches" (the real goal), and names the tools for both |

## The answer first

A reproducible build means anyone can take the same source and get the exact same file, bit for bit. That is the only real proof that a download matches its source. OneMind already builds its root file system twice and compares. The speaker counts that stage as reproducible only in theory (his label for results that come from a test setup). The most useful step for us: have a second, independent machine rebuild each release and compare against what we actually publish, and use diffoscope to explain any difference.

## What the talk says

- [02:43] The problem: free software source is public, but people install ready-made binaries (compiled programs). Nobody, not even the builder, can easily prove the binary came from that source.
- [03:13] History: the idea was raised on a Debian mailing list in 2007 (and earlier, in 2000) and met doubt. The speaker later learned the GCC toolchain was reproducible in the 1990s and then decayed. In the year before the talk, the WireGuard project announced a reproducible Android app without even telling the project, which he takes as a sign it is now normal practice.
- [04:55] The definition: same source, same build environment and same build instructions must let any party recreate identical copies of the stated outputs. The mission is independent checking by anyone, not trust in Debian's word. It does not make insecure software secure; it proves you run what you meant to run.
- [06:41] A 2021 White House document named reproducible builds as part of supply chain security and required a software bill of materials (SBOM, a list of what a piece of software is made of). The speaker says Debian's `.buildinfo` files from 2014 are basically the same idea.
- [07:11] What drove it: money and privacy. Bitcoin's software was made reproducible in 2011 because developers feared blame for a backdoored binary. Tor Browser followed in 2013.
- [08:28] Debian timeline: a brainstorm at DebConf13, a talk at FOSDEM 2014, first patches to dpkg (file ordering inside packages), invention of `.buildinfo` files (they record the build environment, the sources and the checksums of the results), and from September 2014 automatic rebuilds of all packages.
- [10:02] Why builders are targets: an attacker who controls one build machine reaches every user. Two examples: a 2002 OpenSSH flaw whose fix differs by a single bit in the binary, and a demo kernel module that shows clean source to an editor but altered source to the compiler.
- [14:39] The usual causes of differences are timestamps and build paths. Timestamps are solved by SOURCE_DATE_EPOCH, a small 2015 standard: an environment variable holding the time of the last source change, which tools use in place of "now". Compilers and documentation tools widely support it, and every Debian package uses it. Build paths are now simply treated as part of the recorded environment.
- [16:29] diffoscope compares two files or folders in depth. It unpacks archives inside archives and turns binary formats into readable text, so it shows the exact difference, for example one timestamp inside an image inside a PDF inside a package. It also handles ISO images and directories. A full install is about 1.5 GB; there is an online version.
- [19:11] Results: close to 4,000 bugs fixed, mostly sent upstream, about 300 still open. Hundreds of distinct issue types beyond timestamps were catalogued. Constant rebuilding also finds many "fails to build" bugs. Side benefits: better build caching, proof for licence compliance, and an SBOM you can verify.
- [21:54] A spin-off is bootstrappable builds: starting from a tiny binary (under 500 bytes of machine code, as heard) and building up to GCC, so no unexplained binary is needed.
- [23:28] Status in Debian unstable: about 34,000 source packages reproducible in the test setup and about 700 not. Results now show on the pages for migration into testing. The plan with the release team: a package that regresses migrates more slowly; new packages must be reproducible; Debian policy (a "should" since 2017) becomes a "must" over the coming releases, with an allow-list for things like the kernel.
- [26:55] The gap: today's numbers come from building twice in a test setup. The real goal is rebuilding and comparing against the packages Debian actually ships. That needs snapshot.debian.org to fetch old build dependencies. It was unreliable for about five years and was fixed in the months before the talk. Tools: `debootsnap` and `debrebuild` in devscripts, fed by a `.buildinfo` file; both are rough and have few users. Two rebuilder tools exist, one of them from Arch Linux people that also handles Debian, but the setup had decayed and must be set up again.
- [29:51] Other wins: Debian's official Docker images have been reproducible for about two years, the live images since very recently, the installer in theory. Tails, Arch Linux, NixOS, Guix, Yocto, F-Droid, NetBSD and others are named as working on or having reproducibility.
- [33:26] What remains: the last 1-2 percent of packages, new difficulties (profile-guided optimisation, signed binaries for Secure Boot), rebuilder infrastructure, rules for when rebuilders disagree, user tools, and a project decision to enforce it. In questions: Debian's cloud images are not yet reproducible.
- [38:02] In questions: the unreproducible set is mostly the same packages year after year. A package that has become reproducible usually stays so; a new upstream version rarely breaks it, and Debian packaging changes break it even more rarely.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep the two-build check with SOURCE_DATE_EPOCH taken from the pinned snapshot | Take | Image build (`os/rootfs/repro-check.sh`) | We already do this. It is the talk's "CI" level: needed, but both builds share one environment. |
| Add an independent rebuild: a second machine (lab server) rebuilds the released image from the tag and compares hashes with the published one | Adapt | Release pipeline, lab ring | This is the step the speaker says separates theory from practice. It protects against a compromised CI runner. (our note) |
| Run diffoscope when the reproducibility check fails and attach its report to the CI log | Take | CI for image and our `.deb` packages | Our check prints only the first differing entries; diffoscope finds the root cause inside nested archives and images. It is in Debian. |
| Keep the `.buildinfo` file of every `.deb` we build, next to the SBOM | Take | Our own packages, kits | It records the exact build environment, so a kit can be rebuilt and checked later. dpkg produces it for free. (our note) |
| Compare unsigned artifacts, and keep signatures separate where the format allows | Adapt | Secure Boot signing, RAUC bundles, TUF metadata | The talk lists signed binaries as a known difficulty: a signature differs per key, so the comparison must be made before signing. (our note: the talk names the difficulty, the remedy is ours) |
| Publish "how to rebuild this release and what hash to expect" for owners | Adapt | Release notes, sovereignty story | The mission in the talk is that anyone can verify, not that the vendor says so. That fits our owner-keeps-control promise. (our note) |
| Follow Debian's rebuilder work and the policy change to "must" | Watch | Debian base | When Debian publishes rebuild results per package, our CVE and licence gate could also require "rebuilt and matching". |
| Bootstrappable builds from a tiny seed | Not for us | none | Valuable for Debian itself; far beyond what a small OS team should take on. (our note) |

## Debian packages, tools and commands named

- diffoscope (earlier name debbindiff) — deep comparison of files, archives and images — in Debian; also usable online.
- SOURCE_DATE_EPOCH — standard variable for a fixed build time — a specification, used by all Debian packages per the talk.
- `.buildinfo` files — record of build environment, sources and result checksums — produced in Debian since 2014 per the talk.
- dpkg — Debian's package tool; got early ordering patches — in Debian.
- devscripts (`debrebuild`, `debootsnap`) — rebuild a package from a buildinfo file using snapshot data — in Debian unstable at the time of the talk.
- snapshot.debian.org — dated history of the archive, needed for rebuilds — Debian service.
- Rebuilder tools — one by a Debian contributor and one from Arch Linux people (likely rebuilderd, name not clearly heard, UNCERTAIN) — not stated whether packaged.
- GCC, Clang, Python, OCaml — named as supporting SOURCE_DATE_EPOCH.
- Tiny C compiler chain (heard as "tiny CC") — used in bootstrappable builds — not stated.
- Debian Docker images, live images, debian-installer, cloud images — artifacts whose reproducibility status is given.
- Tor Browser, Bitcoin, WireGuard Android app, Tails, F-Droid, Yocto, NixOS, Guix, Arch Linux, NetBSD — other projects named as examples.

## Open questions and things to verify

- The timeline (stricter rules for the release after trixie, zero unreproducible packages around 2031) is the speaker's hope, not a decision. Check what Debian actually adopted for trixie and after.
- Numbers heard may be off: "almost nine fails-to-build bugs per day", "430 other issues", "22 of the 1,337 most popular packages", "96 packages in the build-essential dependency set". Treat as UNCERTAIN.
- Sponsor abbreviations heard as CIP, OTF and STF; names of funded people heard as Chris Lamb, Vagrant and Mattia Rizzolo. Spelling UNCERTAIN.
- Does our two-build check also cover the installer image, the RAUC bundle and our own `.deb` packages, or only the root file system? (our note)
- The speaker says the Debian installer was reproducible only in theory at the previous release and hoped for trixie. Verify, since our installer image builds on the same parts. (our note)
- Which of the packages in our image are among Debian's still-unreproducible ones? Debian publishes per-package status. (our note)

## One line from the talk

"Timestamps and timestamps and timestamps."
