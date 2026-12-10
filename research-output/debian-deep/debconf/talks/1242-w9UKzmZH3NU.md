<!-- SPDX-License-Identifier: Apache-2.0 -->
# Stretching out for trustworthy reproducible builds - creating bit by bit identical binaries

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=w9UKzmZH3NU |
| Event and speaker | DebConf15 (from the archive link in the transcript header). The Debian Reproducible Builds team; four people on stage, named in the talk as Lunar, Dhole, Chris Lamb and Holger. |
| Length | 49 min |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 5 — it is the origin and the method behind our own reproducible image build, and it names two tools and one test habit we do not use yet |

## The answer first

A reproducible build means anyone can rebuild the same source and get the exact same bytes. That is the only way to prove a binary really came from the source people reviewed.
The talk explains why this matters, how Debian tests it, and the small fixes that make most software reproducible.
OneMind already sets the build date from the source and has a reproducibility check. What we lack is the talk's test method: build twice in deliberately different environments and, when the results differ, run diffoscope to see exactly why.

## What the talk says

- [01:04] Source code is what people can read; a binary is what the computer runs; "building" turns one into the other. Today users must simply trust that a binary matches its source.
- [02:33] Two examples show the danger. A demonstration attack changed code only at the moment the compiler read it, leaving nothing on disk. A leaked document described a plan to tamper with a vendor's developer tools so every app built with them carried malware. A clean developer on a compromised build machine still ships bad software.
- [04:22] The fix: if many people on different machines, networks and days get byte-identical results from the same source, tampering on any one machine shows up.
- [05:12] Side benefits beyond security: debug files can be made later for software already shipped, build failures are found sooner, updates between versions can be smaller, cross-built packages can be checked, and a change to a build tool can be tested by rebuilding and looking only at what moved.
- [07:25] Others had done it first (Bitcoin, Tor, coreboot) and the team also tests FreeBSD, NetBSD, coreboot and OpenWrt. NetBSD keeps some timestamps and filters them later; the team disagrees with that approach. [08:25] The public graphs come from a test setup with patched tools. The real unstable archive was not reproducible at all yet.
- [09:22] Progress in one year: a tool that strips random leftovers from built files, a fixed build path (because the path leaks into binaries), a record of the build environment, a test farm, a comparison tool, and a standard variable for the build date.
- [10:58] strip-nondeterminism: a Perl tool run automatically by debhelper at the end of a package build. It normalises timestamps, permissions and similar noise in many file formats.
- [11:39] The .buildinfo file (a proposal at the time): one record tying together the source, the resulting binaries and the exact versions of every package installed during the build. With it, the same environment can be reinstalled from the Debian snapshot archive and the build repeated.
- [13:09] Test method: build, save, change the environment, build again, compare. Changed on purpose: host name, user name, time zone, locale. Time zones more than 24 hours apart catch date bugs. Date and CPU type changes were to be added soon.
- [16:37] diffoscope (formerly debbindiff): compares two packages, folders or disk images by unpacking every layer (compressed files, archives, PDFs, squashfs, ISO) and showing a readable difference, falling back to raw bytes. Output as HTML or text.
- [19:01] SOURCE_DATE_EPOCH: one environment variable holding the date of the last source change. Tools that would stamp "now" stamp this instead. Debian sets it from the newest changelog entry. Patches went to documentation generators and to GCC (the GCC one was still waiting).
- [21:38] Common fixes, none of them hard: tell gzip not to store a timestamp; give tar a fixed owner, fixed time and sorted file order; sort in a fixed locale because sort order changes with language; remove host names captured by configure scripts; sort hash keys before printing; stop using timestamps as unique IDs.
- [26:40] Still open then: dpkg itself produced non-identical packages (timestamps and file order), the .buildinfo format was not agreed, and nobody had decided where roughly 200,000 such files should live. Idea: one combined file plus a lookup service.
- [27:54] At the time, packages could only be built reproducibly with the team's own repository of patched tools; plain unstable could not do it. A rebuild script that takes a .buildinfo file and repeats the build was planned but not ready. The long-term aim was to make reproducibility a rule in Debian policy.
- [30:23] A stated dream: uploaders send only a hash, the build machines rebuild, and a package enters the archive only when both agree.
- [39:01] Question on images: reproducible images need reproducible installation first. Package install order is not fixed, and install scripts hand out user IDs in whatever order they run. squashfs also had issues. The installer picks packages by hardware. [40:38] Where to fix: upstream when possible, so every distribution benefits; the packaging tools only where needed. Sources (tarballs) were not yet in scope.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Set SOURCE_DATE_EPOCH for every build step | Take — we already do this | Image build (root filesystem, rescue image) | The repo derives it from the source and passes it through the build. Keep it the single source of all dates. |
| Run diffoscope automatically when the reproducibility check fails, and keep the HTML report as a CI artifact | Take | Reproducibility check in CI | We have a repro check but no diffoscope anywhere in the build tree. Without it a mismatch only says "different", not why. |
| Make the second build differ on purpose: other host name, user, time zone, locale, build date and, if possible, another machine | Adapt | CI self-hosted runners and the lab server | Two builds in the same container prove little. The talk's variations are what find real leaks. |
| Require two independent builders (a CI runner and a lab VM) to produce the same image hash before the release is signed | Adapt | Release signing, key ceremony, TUF metadata | The talk's "upload only the hash" dream, at our scale. It means a single compromised build machine cannot get a release signed. |
| Emit a build record per image: input source commit, snapshot date, every package version in the build environment | Adapt | SBOM per image, release artifacts | The .buildinfo idea. Our SBOM lists what is in the image; this adds what built it, so anyone can rebuild from snapshot.debian.org. |
| Pin user and group IDs and install order in the image build; verify squashfs or other image tools give identical output | Take | Root filesystem assembly | The talk names exactly these as the reasons images are not reproducible. (our note) mmdebstrap and systemd-sysusers with fixed IDs are the Debian-native answers. |
| Build our .deb packages and kits with debhelper so strip-nondeterminism runs, and use fixed-owner, fixed-time, sorted tar plus timestamp-free gzip for any hand-made archive | Take | Our .deb packages, kits, offline packs | Signed kits should also be rebuildable byte for byte. |
| Per-package tracking of Debian's reproducibility status | Watch | Licence and CVE gates | Useful later to flag packages in our image that Debian itself cannot reproduce. |

## Debian packages, tools and commands named

- strip-nondeterminism — removes timestamps and similar noise after a build — run by debhelper; used in the team's test setup
- diffoscope (formerly debbindiff) — deep comparison of packages, folders, images — the talk says it is in Debian and about to reach the testing release (heard as "in stable", probably "unstable", UNCERTAIN)
- SOURCE_DATE_EPOCH — standard variable for "date of last source change" — being proposed across distributions
- .buildinfo — proposed control file recording the build environment — not yet agreed at the time
- dpkg — needed patches for reproducible output — patches existed only in the team's own repository
- debhelper, cdbs — packaging helpers that needed changes
- sbuild, pbuilder — tools that build packages in a clean environment; a rebuild script on top of sbuild was planned
- snapshot.debian.org — archive of every past package version, used to recreate a build environment
- Jenkins — the test farm software (jenkins.debian.net, reproducible.debian.net)
- gzip -n, tar (owner, mtime and sort options), sort with a fixed locale, binutils — named fixes
- gcc — patch pending for its date and time macros
- help2man, epydoc, ghostscript, texi2html, sphinx — documentation tools that accepted the date patch (names partly UNCERTAIN)
- pristine-tar — recreates identical source tarballs
- lintian — package checker; cannot fully detect the problem because a build is needed
- squashfs, apt — named as open issues for reproducible images

## Open questions and things to verify

- (our note) Much has changed since 2015: dpkg, debhelper and GCC support these features in current Debian, and .buildinfo files are standard. Treat the "still to do" list as history.
- (our note) The fixed build path was a temporary rule. Check whether our build still depends on a fixed path and whether it should.
- Does our reproducibility check vary anything between the two builds today? Verify before planning the variation work.
- Do Go, Python wheels and container images in our image build identically twice? The talk covers Debian packages only.
- UNCERTAIN: spellings of several contributor names and of some documentation tools; the hardware sponsor's name; exact counts of test jobs and machines.

## One line from the talk

"The build date becomes meaningless."
