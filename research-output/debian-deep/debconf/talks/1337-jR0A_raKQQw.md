<!-- SPDX-License-Identifier: Apache-2.0 -->
# Hacking on apt for fun and profit

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=jR0A_raKQQw |
| Event and speaker | DebConf 2014 (DebConf14), stated by the speaker. Speaker: Michael Vogt ("mvo"), apt developer. Others named: David (heard as "Kalnischkis"; most likely David Kalnischkies, UNCERTAIN spelling) and Julian Andres Klode (heard as "Glode"). Audience comments include one from someone who worked on Lintian and one called Colin. |
| Length | 45 minutes |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — good plain tour of how apt works inside, and a strong argument for why our A/B image updates beat per-package upgrades; but it is a 2014 talk and most "future" items have long since landed |

## The answer first

This is an apt developer's invitation to contribute, given at DebConf 2014. It explains how apt is built inside (cache, policy, resolver, downloader, dpkg driver) and lists features that were then new or coming: the `apt` command, installing local .deb files, by-hash index downloads and the deb822 sources format.

The most useful part for OneMind is the speaker's complaint: package install scripts run any code as root, so a failed upgrade cannot be rolled back. That is exactly why we update whole images with RAUC A/B and do not run `apt upgrade` on boxes. The one thing to do: keep our own .deb packages almost free of hand-written install scripts, and use declarative files (sysusers.d, tmpfiles.d, debian/*.maintscript) instead.

## What the talk says

- [00:00] Michael Vogt opens: DebConf 2014, "hacking" means understanding a system, not breaking in, and "profit" was a joke. Hacking on apt is fun.
- [01:08] apt is the tool Debian uses to search, download and install packages. It is a set of command-line tools plus libraries (two public ones then). He says the name is not really an acronym.
- [02:01] Why it matters: contributing helps at least 20 million users. apt is used in Debian, Ubuntu, Mint, inside SteamOS, the Debian installer, the archive tooling, and even jailbroken iPhones. Frontends like synaptic, aptitude and PackageKit sit on top of it.
- [04:37] Easy ways to help: bug triage (they are drowning in bugs because apt is used so much), new features, and bug fixes such as terminal handling on kFreeBSD (heard as "K3BSD").
- [06:56] Short history: announced 1 April 1998 by Jason Gunthorpe; code moved from CVS through several systems to Git. The core design (the cache and the download system) is still the original. Milestones: apt-secure (signed repositories) in 2003, translated descriptions in 2007, automatic removal of unneeded dependencies (taken from aptitude), HTTPS, multi-arch in 2010 (installing packages for more than one CPU type), InRelease (signature inside the release file), and EDSP (a pipe protocol so an outside program can solve dependencies).
- [10:34] apt 1.0 came out in 2014, plus the new `apt` command meant for everyday use. The name was free only after Java dropped its own "apt" tool. Client-side pdiff merging made `apt-get update` much faster (pdiffs are small change files for package lists).
- [12:36] Lesser-known features: colour and a progress bar in `apt install`; `apt-mark hold` (freeze a package, respected by dpkg and aptitude); automatic removal of old kernels that keeps the running and newest kernel; many debug options for the resolver, the marking step and HTTP.
- [15:04] An audience question about a "snapshot" line in the demo: the apt-btrfs-snapshot package takes a Btrfs filesystem snapshot before each install so you can roll back.
- [15:28] Coming next (then in experimental, pending an ABI break): `apt-get install` given a local .deb file, which pulls in its dependencies and shows the plan first (the exact `./file.deb` syntax is not stated); `apt-get build-dep` on a .dsc file (useful for sbuild); strong hashes in `apt-get source`; by-hash downloads, where index files are fetched by a name that includes their checksum, which makes proxies simpler and fixes "hash sum mismatch" errors during mirror updates; and the deb822 sources format (key: value blocks, easier for machines and people than one-line `deb` entries).
- [19:06] Myths: apt and aptitude are compatible (different resolvers, both fine); pdiffs are no longer slow; on upgrade, apt installs only newly added Recommends and leaves old unmet ones alone; apt will not be rewritten in another language, because its value is the ecosystem built on it.
- [21:31] How apt works inside: read package lists into a memory-mapped binary cache; build the dependency cache where packages are marked to install or remove; the policy picks which version (scores, pinning); the problem resolver fixes conflicts; the acquire system downloads (HTTP, CD-ROM, SSH, plus outside transports for BitTorrent and Tor); the package manager layer runs dpkg in the right order. Frontends: apt-get, apt-cache, apt, apt-ftparchive.
- [25:45] Code style: plain older C++ (STL, no lambdas or auto). About 140 shell-script integration tests that build a chroot-like test setup, plus a smaller set of unit tests (heard as "GMoC", probably Google Test, UNCERTAIN); runs in Travis CI and Debian CI. Workflow: clone, make, run, set the library path. Keeping a C++ ABI stable is hard; they use d-pointers.
- [29:22] His rant: maintainer scripts (shell scripts a package runs as root during install) can change anything, so apt cannot undo or downgrade a failed upgrade. He wants declarative ways to say "add a user" so tools can handle it safely.
- [31:37] Ideas for contributors: more integration tests for features others rely on; progress bar weighted by package size; metalink support for the http.debian.net mirror redirector; SRV DNS records for security.debian.org; fully race-free `apt-get update`; porting aptitude's search patterns into the library; alternative install ordering that keeps the system consistent and avoids dpkg force options; a binary plugin interface for faster outside solvers.
- [36:36] Q&A: build the new system as a snapshot and switch atomically instead of upgrading live? He calls it a very good idea and says he once wrote a sandbox mode before namespaces existed. Replace the binary cache with SQLite? Nobody has looked at it; it would be a lot of work, but he sees no basic reason against it.
- [38:49] A Lintian contributor agrees: Lintian has to guess at shell with regexes. dpkg triggers (hooks run once after many installs) removed many scripts, but triggers lacked Debian Policy documentation. a "sys users" mechanism (heard that way; most likely systemd-sysusers, UNCERTAIN) could replace adduser boilerplate. Others note debhelper-generated snippets go stale in old builds, and that a debian/*.maintscript file (arguments for dpkg-maintscript-helper, wired by dh_installdeb) avoids hand-written code.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep whole-image A/B updates (RAUC) as the only way boxes upgrade; never run `apt upgrade` on a live box | Take (we already do this) | Updates, read-only root | The talk explains why per-package upgrades cannot be rolled back: install scripts change the system freely |
| Write no hand-made postinst/prerm in our own .debs; use sysusers.d, tmpfiles.d and debian/*.maintscript | Take (sysusers.d and tmpfiles.d already used in our rootfs layers) | Our .deb packages, kits | Declarative files are safe, auditable and survive rebuilds (our note) |
| Use deb822 `.sources` files for snapshot pins (our note: with Signed-By and Check-Valid-Until, which the talk does not mention) | Take (we already do this in the image build) | Image build | The talk says the format is easier for machines and people and more extensible than one-line entries |
| Learn the apt debug options (resolver, marking, HTTP) for build failures | Adapt | Image build, CI | Cheap way to explain "why won't this install" in our snapshot builds (our note: options like `-o Debug::pkgProblemResolver=yes`) |
| Use `apt install` on a local .deb path for local test installs of our own packages in the lab | Take | Lab, kits testing | The talk says this pulls in dependencies and shows what it will do first (our note: the `./` path form) |
| Snapshot-before-install tools like apt-btrfs-snapshot | Not for us | Updates | Our A/B slots already give atomic rollback; filesystem snapshots on a read-only root add nothing |
| Copy apt's shell-based integration-test style for our package and kit tests | Watch | Testing | Simple, readable tests that stage a fake system; could suit kit install tests later |

## Debian packages, tools and commands named

- apt — Debian's package tool and libraries — in Debian
- apt-get, apt-cache, apt (binary) — command-line frontends — shipped by apt
- apt-ftparchive — builds repository index files — part of the apt source tree
- apt-mark hold — freezes a package version — in apt
- aptitude — alternative frontend with its own resolver — in Debian
- synaptic — graphical apt frontend — named, Debian status not stated
- PackageKit — higher-level package layer on apt — named only
- python-apt — Python bindings for apt (heard as "Python Abt") — named
- dpkg — low-level installer that apt drives — in Debian
- apt-btrfs-snapshot — snapshot before each install — named as an installable package
- sbuild — package build tool — named
- EDSP (external dependency solver protocol) — pipe interface for outside solvers — in apt
- pdiff — incremental package-list updates — in apt
- by-hash — checksum-named index downloads — then in experimental
- deb822 sources.list format — key: value source files — then in experimental
- Lintian — package checker — named in Q&A
- debhelper, dh_installdeb, dpkg-maintscript-helper, debian/*.maintscript — packaging helpers — named in Q&A
- dpkg triggers — deferred post-install hooks — named in Q&A
- sysusers (systemd-sysusers) — declarative system users — named in Q&A
- http.debian.net — mirror redirector service — named
- Travis CI, Debian CI, Google Test — test infrastructure — named

## Open questions and things to verify

- The talk is from 2014. By-hash, deb822 sources, local .deb install and the `apt` command have all since shipped; check current apt behaviour before relying on any detail.
- Speaker names: "David Kalnischkis" is most likely David Kalnischkies; "Julian Andres Glode" is Julian Andres Klode. UNCERTAIN spellings from speech-to-text.
- "K3BSD" is almost certainly kFreeBSD. "GMoC" is probably Google Test (gtest/gmock). UNCERTAIN.
- Whether dpkg triggers are now documented in Debian Policy is not answered here (our note: worth a quick check if we use triggers in kits).
- The audience idea of building a snapshot then switching atomically is what image-based systems (and our RAUC design) now do; the talk gives no design.
- The metalink and SRV-record ideas: the talk does not say whether they were ever done.

## One line from the talk

"It's running arbitrary code as root, and it can do anything."
