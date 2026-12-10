<!-- SPDX-License-Identifier: Apache-2.0 -->
# Making use of snapshot.debian.org for fun and profit

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=wtob_2d1JKI |
| Event and speaker | DebConf21 (from the archive link in the transcript header). Johannes Schauer Marin Rodrigues ("josch"), author of mmdebstrap and sbuild, and Frédéric Pierret of the Qubes OS project (name spellings UNCERTAIN, machine transcript) |
| Length | 42 min |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 5 — it is about the exact service our image build depends on, by the author of the tool we build with, and it lists the ways that service fails |

## The answer first

Our image is built from snapshot.debian.org with mmdebstrap. This talk is given by the mmdebstrap author
and shows how that service drops connections, stalls and returns broken files under load (the cause
is not known to the speakers), with limits found by trial and error, and what to do about it. The single most useful thing: do not let our builds talk to
snapshot.debian.org directly and in bulk. Put a slow, retrying, caching proxy (or our own small mirror
of the pinned snapshot) in front of it. The talk also names three tools that would let us rebuild any
past OneMind image state and find which package update broke something.

## What the talk says

- [00:26] The first speaker wrote mmdebstrap (a tool that builds a minimal Debian file tree using apt),
  sbuild (Debian's package build tool) and runs several small Debian services, including a new one,
  metasnap.debian.net.
- [01:26] History: since 2014 he wrote scripts that take a buildinfo file (the record of exactly which
  package versions were present when a package was built) and work out which snapshot dates are needed
  to recreate that build environment. That script became debrebuild. In 2020 came debbisect; in 2021
  debootsnap.
- [03:34] What snapshot.debian.org is: a store of every package, package list and signed release file
  Debian has published since 2005, for all architectures, including security, backports and debug
  packages. As of 2019 it held about 90 terabytes in more than 35 million files.
- [04:12] The usual client, debsnap from the devscripts package, downloads files but does not check GPG
  signatures (the cryptographic proof a file came from Debian).
- [05:07] Problem one: the service does not link a package file back to the signed release file that
  listed it. Problem two: its "first seen" date is misleading. Problem three: the network.
- [06:00] The network problem, shown by installing a large package set through apt: connection refused,
  stalled downloads, checksum mismatches. It works for a person who can retry by hand; it is not
  dependable enough for an automated service.
- [07:16] Five ways around it: wait for a server-side fix (a cache layer is suspected); limit apt's
  download speed (not enough when there are many tiny packages, the client address seems to get blocked
  for a while); a smart proxy; your own mirror; or download slowly once and keep a local package cache.
- [08:05] The proxy rules he found by trial and error: stay under about 1000 kilobytes per second; time
  out a connection after some seconds of silence; fetch no more than about 2000 files per hour; retry
  on empty files, partial files, failed connections and any HTTP answer other than 200, 206 or 404
  (500 errors are common); wait longer after each failure, growing by a factor of four each time (a
  factor of two was not enough).
- [10:05] debbisect works like "git bisect" (a search that halves the range each step) but over Debian
  dates: give it a good date, a bad date and a test script, and it finds the snapshot where the bug
  appeared. It can run the test in a chroot (a small isolated file tree) or inside QEMU, and it caches
  packages locally. His example traced a failure to an upgrade of python3-minimal.
- [11:29] Limits of debbisect at the time: the snapshot service gives no machine-readable list of its
  timestamps, so the tool cannot skip dates or test only the dates where a given package set changed.
- [12:00] Why "first seen" is wrong: a package can sit in the archive's pool before any package list
  mentions it, can never be listed at all, can vanish for some dates and come back, and has no "last
  seen" date.
- [13:53] metasnap.debian.net answers the real question: for a package name, version and architecture,
  which Debian suite had it and over which range of snapshot dates. Upload a buildinfo file and it
  returns the smallest set of dates that covers every package. Its data lags about 12 hours, because
  the snapshot service does not say when a new snapshot is fully copied.
- [15:27] debootsnap: give it a list of exact package versions (for example the output of dpkg-query on
  a broken machine) and it builds a chroot with exactly those versions. It uses mmdebstrap because it
  must combine several snapshot dates at once and sometimes build a tree without apt in it; debootstrap
  can do neither. At the time of the talk it was a pending merge request for devscripts.
- [17:55] debrebuild, in its third rewrite, becomes a thin layer over debootsnap and loses about 600
  lines; the old guessing methods are gone.
- [18:55] Second speaker: Qubes OS wanted to prove its Debian packages are reproducible. He rewrote
  debrebuild in Python, added an extra repository and in-toto attestations (signed statements that a
  rebuild matched), and built "package rebuilder": an orchestrator with workers, run with Docker
  Compose, also able to handle Fedora packages.
- [24:36] An apt transport for in-toto can refuse to install a package unless a rebuilder has attested
  it is reproducible.
- [25:51] Twenty parallel rebuilders hit the snapshot rate limits at once, so he wrote his own snapshot
  service from scratch. It reuses the official timestamps, mirrors 2017 onward for unstable, buster and
  bullseye (source and amd64 only), stores files by SHA-256, offers a machine-readable list of all
  timestamps, gives date ranges per file, and does the same "smallest set of dates" calculation.
- [35:39] Questions: the new mirror only stores to a plain file system, object storage was not yet
  considered; neither speaker could reach the official service's administrators easily; the
  rate-limit-safe download code ran for three months without error; yes, you can use snapshots to
  recreate an old point release, but it will lack security fixes.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Put a caching proxy or a local partial mirror of the pinned snapshot in front of every image build, CI leg and lab VM | Take | Image build (mmdebstrap base, apt configuration), CI runners | We already build from a pinned snapshot with mmdebstrap. Many parallel CI legs hitting the service is exactly the failure the talk describes. A cache also makes builds work offline. (our note) apt-cacher-ng or a small mirror of only our package set would do |
| Add the talk's retry rules to our snapshot fetch code: retry on 5xx, empty and partial files, back off steeply, time out stalled connections | Take | Security-rebuild snapshot picker, base build script | Our picker fetches with a single plain request and a long timeout. The talk shows these failures are normal, not rare |
| Keep the check that a new snapshot is fully served before pinning it | We already do this | Security-rebuild snapshot picker | The talk confirms the root cause: the service lists a timestamp before it is fully copied. Their answer is "wait 12 hours"; ours is a per-file check. Consider adding an age floor as well (our note) |
| Use debbisect with a QEMU test script to find which Debian package change broke a boot | Adapt | QEMU boot battery, bug loop | When a snapshot bump breaks T1-T5, this finds the guilty date automatically instead of by hand |
| Use debootsnap (or metasnap directly) to rebuild the exact package set of a field box from its package list | Adapt | Live bug loop, diagnostics bundle | Our SBOM already lists exact versions per image. This turns a bug report into a reproducible lab chroot |
| Treat mixing several snapshot dates in one build as supported by mmdebstrap | Watch | Kits, offline packs | Useful if a kit ever needs one package newer than the base snapshot; keep one date as the rule |
| in-toto attestations and the apt in-toto transport | Watch | Update trust chain | We already sign with TUF and our own keys. A second proof ("independently rebuilt") is a later hardening step, not needed for the first release |
| Run a full snapshot mirror like the second speaker's | Not for us | — | (our note) The full archive was about 90 terabytes in 2019; we need one date and a few thousand packages |

## Debian packages, tools and commands named

- snapshot.debian.org — archive of every past state of Debian; a Debian service.
- mmdebstrap — builds a Debian file tree with apt, supports several mirrors at once; in Debian.
- debootstrap — the older bootstrap tool; in Debian; cannot mix mirrors or leave apt out.
- sbuild, pbuilder, dpkg-buildpackage — package build tools debrebuild can drive; in Debian.
- dose3 — dependency analysis tools by the first speaker; only mentioned.
- devscripts — package of maintainer scripts holding debsnap, debrebuild and debbisect; in Debian.
- debsnap — downloads files through the snapshot API, no signature check; in devscripts.
- debrebuild — rebuilds a package from its buildinfo file; in devscripts (Perl); a separate Python
  rewrite lives on the second speaker's GitHub.
- debbisect — bisects Debian by date; in devscripts.
- debootsnap — builds a chroot from an exact version list; said to be a pending merge request, not
  yet in devscripts at the time.
- metasnap.debian.net — web service mapping package versions to snapshot date ranges; unofficial.
- buildinfo files — record of a build's environment; produced by Debian builds.
- apt — used directly against snapshots; in Debian.
- package rebuilder, Celery, Docker Compose — the Qubes rebuild orchestrator and its parts; not
  stated to be in Debian.
- in-toto, apt in-toto transport, rpm reproduce (UNCERTAIN name) — attestation tooling; packaging
  status not stated.

## Open questions and things to verify

- The talk is from 2021. (our note) snapshot.debian.org has had infrastructure work since; measure our
  own failure rate before copying the exact numbers (1000 kB/s, 2000 files per hour).
- Is debootsnap now part of devscripts in Debian 13? The talk only says it was pending. Verify.
- Are metasnap.debian.net and the Qubes snapshot mirror still running, and may an outside project rely
  on them? Not stated. We should not make a release build depend on an unofficial service.
- The talk says debsnap does no signature check. Our build uses apt with the Debian keyring against
  the snapshot, which does check; confirm no helper script of ours downloads packages another way.
- UNCERTAIN: the exact back-off formula (heard as four to the power of the retry count, in seconds)
  and the name of the server-side cache suspected (heard as Varnish).

## One line from the talk

"So just copy that code and then you can download it."
