<!-- SPDX-License-Identifier: Apache-2.0 -->
# Fun with .buildinfo

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=LN_P3aEBGR0 |
| Event and speaker | Speaker not named in the talk itself (a questioner thanks someone heard as "Steve"; UNCERTAIN). The recording sits in the DebConf17 archive, and the talk mentions working on the tool "this week" at the conference. |
| Length | 24 minutes |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — shows how to rebuild a Debian package bit-for-bit from its .buildinfo plus snapshot.debian.org, the same pinning idea our image uses; lowered from 4 because we already pin snapshots, the tool is from 2017 and has since been replaced by Debian's own rebuild tooling (our note) |

## The answer first

A `.buildinfo` file is a receipt that records exactly how a Debian package was built: the tools and their versions, the build folder, some settings, and the checksums of the result. With that receipt and snapshot.debian.org (the archive of every old Debian package), anyone can rebuild the package and check they get the same bytes. The speaker did this for 10 packages and 9 matched.

Most useful thing for OneMind: write the same kind of signed receipt for every image and every .deb we build, and check it against an independent rebuild in CI.

## What the talk says

- [00:14] The Reproducible Builds project (people making builds give identical output every time) wrote the .buildinfo specification.
- [00:52] That project's work fixed non-reproducibility between two successive builds in about 94% of Debian source packages, until extra causes such as the build path were considered.
- [01:10] Until now the testing only rebuilt packages twice in its own setup. It did not try to reproduce the actual binaries Debian ships to users. That is the speaker's new work.
- [01:49] Build tools such as sbuild, pbuilder and dpkg-buildpackage now write a .buildinfo next to the .changes file (the upload summary), and it is uploaded to the archive.
- [02:37] The official Debian build servers (buildds) also write one for every build, so a developer's build can be compared with the official build.
- [03:33] Common causes of different output: host name, user name, timestamps, and random file order on some file systems.
- [04:27] Other causes are expected: the build path (the folder used), environment settings like DEB_BUILD_OPTIONS and build profiles, and different versions of installed build tools such as the compiler. All of these go into the .buildinfo.
- [06:38] The file also lists checksums of the output packages. It can be signed with PGP, so the signature means "this person built this and got these bytes".
- [07:32] A fresh, up-to-date build setup will usually have newer tools than the official server had. To match, you must install the exact old versions, sometimes downgrading them.
- [08:06] He wrote a Perl tool that reads the .buildinfo, asks snapshot.debian.org for each needed old version, and builds an APT sources list (about 120 entries for his example).
- [10:58] The tool runs as a hook inside sbuild and installs each tool with an exact version, allowing downgrades (for example an older GCC).
- [12:03] Surprise: some tools used to build new packages were last built in 2013, 2011 or earlier, possibly on a developer's own machine. That is a trust risk.
- [13:07] Demo: he rebuilt the `dash` package. The output .deb checksum matched the official one; only the recorded build date in the receipt differed. Skipping the test suite did not change the output.
- [15:43] Result: only about 10 packages were tried (it is slow); 9 of 10 reproduced, and he concludes Debian is probably at least 90% reproducible.
- [16:56] He suggests rebuilding old packages and using source-only uploads, so the official servers always build packages in a fresh environment.
- [18:11] The one failure had a small difference in an info documentation file, and the project's own test site had not flagged that package.
- [17:43] Receipts also catch mistakes: one recent upload had GCC 4.9 still installed in the build setup, likely a stale chroot.
- [19:01] Future: independent rebuilders (he names bodies like NIST or the German BND as examples) rebuild and sign receipts. Then before installing a .deb, a user could check signatures from several builders, as a second check if APT or the archive key were ever compromised.
- [21:53] Q&A: the tool only handles architecture-specific packages, not "Architecture: all" packages (built once, used on every CPU type), which could be checked by building them on different CPU types.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep pinning every build to one snapshot.debian.org date | Take — we already do this (the `snapshot` pin in os/versions.lock.yaml) | Image build | The talk shows the snapshot archive is what makes exact rebuilds possible |
| Build our own .deb packages with sbuild (or dpkg-buildpackage in a clean chroot) and keep the .buildinfo it writes | Take | Our own .deb packages | Free, Debian-native receipt of tools, versions and checksums |
| Write an image-level "buildinfo": snapshot date, tool versions, build path, output checksums, signed with the release key | Adapt | Image build, SBOM, TUF metadata | (our note) Same idea one level up; pairs with our SBOM per image |
| Add a CI job that rebuilds an image or .deb a second time on a different runner and compares checksums | Adapt | CI on GitHub Actions | (our note) Catches hidden timestamps and host names before release; the talk's causes list shows what to look for |
| Prefer packages that a Debian buildd built and that are reproducible; flag very old binaries in our CVE/licence gate | Watch | CVE scan gate, package choice | The talk shows some archive binaries were never rebuilt for years |
| Check several independent rebuild signatures before install | Watch | RAUC update path | A future option; Debian's rebuilder services have grown since this talk (our note) |

## Debian packages, tools and commands named

- `.buildinfo` — file describing a package's build setup and output checksums — produced by Debian build tools, per the talk.
- sbuild — clean-chroot package builder — in Debian; writes .buildinfo.
- pbuilder — another clean-chroot builder — in Debian.
- dpkg-buildpackage — the basic package build command — in Debian.
- dput (heard as "dbord"; UNCERTAIN) — upload tool for the archive.
- snapshot.debian.org — archive of every past Debian package version — a Debian service.
- apt-get with `package=version` and allow-downgrades — install exact versions — standard.
- buildinfo.debian.net — a service to collect submitted .buildinfo files — mentioned as existing.
- tests.reproducible-builds.org (heard as "tests.args.org"; UNCERTAIN) — the project's test site.
- Perl modules for the file format and WWW::Mechanize — used by his tool; not stated whether packaged.
- dash, gcc — examples in the demo.

## Open questions and things to verify

- The speaker's name is not clearly stated; the questioner's "Steve, Jake" may be a mishearing (UNCERTAIN).
- The figures (94%, 9 of 10) are from this talk's time; Debian's reproducibility numbers and tooling have changed since (our note: the debrebuild script in devscripts and reproduce.debian.net now do this job; verify their current state before relying on them).
- He says official .buildinfo files were only on an internal server then; check where they are published today.
- How to make a reproducible receipt for a whole disk image (squashfs/erofs timestamps, partition UUIDs) is not covered by this talk.

## One line from the talk

"9 out of 10 were reproducible."
