<!-- SPDX-License-Identifier: Apache-2.0 -->
# hLinux: HP's Debian derivative a year later

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=m80ZpERCpgw |
| Event and speaker | Joshua Powers of HP (introduced by the session chair). A senior HP person (the "BDL" the speaker refers to, probably Bdale Garbee, UNCERTAIN) answers one audience question at length. The archive link in the transcript header points to DebConf15 (2015). |
| Length | 43 minutes |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — an honest year-one review of a company derivative; two lessons hit us directly: only re-version packages you actually change, and use Debian's own archive tools instead of homegrown ones |

## The answer first

HP built hLinux, a Debian jessie derivative to run its OpenStack cloud product (Helion). A year in, the team admits early shortcuts hurt: tagging every package as theirs broke version ordering, and homegrown archive scripts wasted time. They switched to leaving untouched Debian packages byte-identical, tagging only rebuilt ones, and using standard Debian tools.

The single most useful thing for OneMind: keep our planned rule that only packages we really rebuild get a "+onemind" version suffix, served from a reprepro (or aptly) repository, and every other package stays exactly as Debian shipped it.

## What the talk says

- [00:13] The team gave an ad hoc talk at DebConf14 and returns to report a year later. A quick hand-count of Debian Developers, blend and derivative people, and HP staff opens the talk.
- [01:15] hLinux began in 2014 as the base for HP Helion, HP's enterprise OpenStack cloud. They wanted a Linux not tied to one company, so Debian was the obvious pick.
- [02:22] hLinux is essentially Debian jessie. They used testing snapshots while jessie was being prepared, then moved to stable shortly after release and follow its point releases. Moving back to testing for newer features is discussed but not planned.
- [03:14] What differs are "foreign packages": things newer than, missing from, or outside Debian, sometimes proprietary. The kernel is the main one: they use kernel.org long-term kernels (3.14, with 4.1 coming) instead of Debian's kernel. Other examples: parts of Percona (a MySQL variant with high availability) and parts of the ELK logging stack (Elasticsearch and friends).
- [04:50] The goal is to push such packages into Debian so they stop carrying one-offs, but shipping deadlines and packaging effort slow this. The custom kernel carries driver work with network card vendors (Mellanox, Emulex), for features like VXLAN offload, which they do not think fits Debian at first.
- [06:32] Why Debian: a strong community not bound to one company, so they can fix bugs and see changes. HP also has a long history with Debian, such as telco extensions still in use by a few carrier customers.
- [07:42] Early on there were few people and unclear requirements; installs now use TripleO (an OpenStack deployment project). Fear of harming Debian's name drove some choices.
- [10:09] Three people started in February with a deadline of end of April (about ten weeks), so they took shortcuts and homegrown tools. After DebConf14 feedback ("use existing tools") the fear of hurting Debian faded and they reviewed those choices.
- [09:00] "Rebranding": they added a "+hlinux" tag to the version of every package, even unchanged ones, so customer complaints would reach HP, not Debian. Automating this broke things because valid Debian version strings vary wildly (plus signs, tildes, oddities like a "really" version), so it ended up breaking the very thing it was meant to protect.
- [14:39] Fix: packages they do not touch are now identical to Debian's (same checksum); only modified, rebuilt packages carry the hLinux tag. Lesson: Debian policy and online docs hold the answers, but the history takes time to digest.
- [16:30] Tooling: they had written wrappers around dpkg-scanpackages and dpkg-scansources instead of using reprepro, multi-threaded to rebuild a whole archive in five to ten minutes. Decision: drop homegrown tools, use reprepro, try aptly (heard as "Apply") for small development repos, and contribute missing features.
- [17:37] Packaging is built around git-buildpackage plus a small wrapper that passes settings to sbuild (Debian's clean-chroot package builder). A new hire produced a working .deb within an hour. They ask whether this wrapper is worth sharing.
- [11:11] Involvement so far: patches and bug work during the GCC 5 transition (with help from Martin Michlmayr, heard as "Michelmeier"), internal bug-squashing sessions, new graduate hires contributing, and a full arm64 archive rebuild on HP's Moonshot M400 ARM servers. He admits this list is too short.
- [18:54] QA plans: reuse decades of HP-UX and Red Hat era test tools, including a proprietary storage stress tool, test with many vendors' network and storage drivers, push HP server group tests onto Debian, and help make testing less churny. Also ship HP's free-of-charge but non-free server management tools, and make arm64 a first-class experience (they expect about two dozen arm64 cartridges).
- [23:55] Other interests: they carry their own QEMU tracking upstream stable, with a maintainer turning critical CVE fixes around in hours and stripping extras like PulseAudio; containers (Docker) and their management; security scanning using Debian tools and the stable security archive; static analysis with HP Fortify; reviving OVAL data (a machine-readable security advisory format) for Debian, where the package went unmaintained.
- [26:50] Secure Boot: several packages needed changes; they want to join Debian's newly announced EFI team, since HP servers from Gen9 ship UEFI by default.
- [27:37] Naming: HP does not want to take credit away from Debian and is talking with Neil (heard in the captions; the Debian Project Leader at the time, our reading) about putting "Debian" in the name. Customers relax when told it is "just Debian".
- [31:05] Q&A: HP is open to a test suite that decides when something may be called "powered by Debian", and to publishing what differs from Debian. On HP support for plain Debian: an earlier paid support offer sold in single digits; people mainly wanted to know it works, and with drivers now upstream it largely does, so HP moved to broad "community Linux" assertions.
- [37:20] More answers: no plan to sell hLinux apart from HP's product; a hardware list exists in the Helion support matrix (including non-HP hardware); new staff are told to join Debian teams to become members. Their kernel drops drivers for laptops and very old devices; a few had to be put back. They balance fewer packages for security against hardware coverage.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Add a "+onemind" version suffix only to packages we rebuild or change; leave all other Debian packages byte-identical | Take | Own .deb packages, image build | HP's tag-everything approach broke version ordering. Our master plan already says "+onemind" for our rebuilds; this talk confirms "only the changed ones" |
| Serve our own packages from reprepro (or aptly), not hand-written archive scripts | Take | Signed apt repo | HP wasted effort on homegrown tooling. Our plan already picks reprepro; keep it |
| Build every .deb with git-buildpackage plus sbuild through one tiny wrapper script | Take | Package CI | Clean-chroot builds and a one-command flow let newcomers ship a package in an hour (our note: fits our GitHub Actions runners) |
| Use Debian's stock kernel (linux-image-amd64/arm64) and avoid a custom vendor kernel unless hardware forces it | Take | Kernel, hardware support | HP ran its own kernel for vendor driver work and had to drop drivers, and a few had to be put back (talk); that this is a reason to stay on Debian's kernel is our note. We already use linux-image-amd64; the RT and Jetson variants are the exceptions to keep small (our note) |
| Feed Debian's security data (security tracker, OVAL or its successors) into our CVE gate next to Trivy | Watch | CVE scan gate | HP leaned on Debian security tools; check what machine-readable feed Debian offers today before wiring it (our note) |
| Publish a plain list of how OneMind differs from Debian, and follow Debian trademark rules in naming | Adapt | Docs, SBOM, branding | The room asked HP for exactly this; it builds trust and keeps us honest about "Debian native first" |
| Base on Debian stable, not testing | Take | Release model | HP found testing too churny for products; we already pin trixie snapshots |

## Debian packages, tools and commands named

- dpkg-scanpackages, dpkg-scansources — make apt index files from a folder of packages — Debian (dpkg-dev).
- reprepro — manages a Debian package repository — Debian.
- aptly (heard as "Apply", UNCERTAIN) — repository and mirror manager — talk does not say.
- git-buildpackage — build Debian packages from git — Debian.
- sbuild — build packages in a clean chroot — Debian.
- Debian policy manual — rules for packages and version strings — Debian.
- stable-security (the security archive) — security updates for stable — Debian.
- OVAL data package — machine-readable security advisories — the talk says it existed in Debian but went unmaintained.
- QEMU — machine emulator — HP carried its own build.
- GCC 5 — compiler transition they helped with — Debian.
- Percona, ELK/Elasticsearch — database and logging stack — partly in Debian, per the talk.
- Docker, TripleO/OpenStack, HP Fortify — containers, cloud deployment, static analysis — not stated as in Debian (Fortify is proprietary).
- Debian EFI team — group working on UEFI and Secure Boot — Debian.

## Open questions and things to verify

- This is a 2015 talk; hLinux and Helion were later discontinued (our note, not in the talk). Treat it as a lessons-learned story, not a model to follow.
- The exact "really" version example and the hLinux suffix format are hard to hear; the principle is clear, details UNCERTAIN.
- Names reconstructed from captions: Martin Michlmayr, Bdale Garbee ("BDL"), Linn Crosetto ("Link Crusetto"), Andrew James, Rocky Craig, Steve Geary. All UNCERTAIN spellings.
- Which Debian OVAL package they meant, and whether OVAL is still the right feed for Debian security data today, is not clear (our note: check the security tracker's current exports).
- For OneMind: should our "+onemind" suffix sort above or below Debian's next security update? The talk does not cover version ordering rules in detail (our note: "+" sorts after the Debian version, so a later Debian security fix with a higher revision would win; verify with dpkg --compare-versions).

## One line from the talk

"In an effort to not break things, we were in fact breaking things."
