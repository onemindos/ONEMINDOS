<!-- SPDX-License-Identifier: Apache-2.0 -->
# News on Debian Autobuilding

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=gEjugta_P1c |
| Event and speaker | DebConf9 (2009) per the archive link in the transcript header; speaker not named in the transcript (a member of the Debian build-daemon team) |
| Length | 45 min |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — useful background on how Debian builds trusted binaries and why builds must be clean and offline; much of the machinery is for archive scale, not for us |

## The answer first
This is a status report on Debian's automatic package builders: who runs them, what changed, and a proposal to sign build results automatically. OneMind builds one image, not an archive, so most of it is background. Two ideas carry over: keep build machines under our control, and keep builds clean and offline.

## What the talk says
- [00:23] The team that runs the build network changed since the last conference; new people joined. [02:35] Builder software (sbuild and buildd) was being brought back in line across all machines, since each builder had drifted to its own version.
- [01:37] Architectures were added and dropped (one added, m68k dropped, Hurd possibly returning). Builds run inside a chroot, which porters had to adapt for.
- [04:23] The server side is old: Perl data in Berkeley DB files, no safe concurrent access, a web status page synced only every 15 minutes. A move to PostgreSQL was under way. A new transaction feature was added so that a rebuild request and its dependency wait can be set together without a race.
- [12:54] A file, "packages-arch-specific", tells builders which packages must skip certain architectures; requests go through the bug tracker [15:20]. [20:28] Rebuild (binNMU) and dependency-wait requests use a wrapper format to cover many architectures at once.
- [22:42] Proposal: sign build results automatically for packages of priority optional and extra, to speed up long transition chains, which currently take several days or more because the builder's maintainer must sign each log by hand [23:42]. Higher priorities still get human review. Failed logs are still mailed.
- [25:42] Conditions for auto-signing: a builder run by Debian's sysadmin team and monitored; no downloading of code from the internet during builds (reproducibility) [26:08]. [27:42] Signing keys would be subkeys, rotated about every three months (still undecided), and without a passphrase because the key agent cannot be asked whether a key is unlocked. [28:26] An audience member objects that a break-in then gives a key to the archive; the answer is a restricted upload queue, plus keys limited to one architecture with no source uploads [29:55].
- [36:37] Audience asks about stale or dirty build chroots. LVM snapshots are discussed (as sbuild supports), with trade-offs: needs LVM on hosts, snapshot can fill up, slow disks suffer.
- [32:40] An audience member wants a queryable record of which packages were rebuilt, when, and with which tool version; the speaker says the transaction log holds security-sensitive data, so it cannot simply be opened up [33:29].
- [34:36] Build logs do not list every installed package, only (in some sbuild versions) the toolchain; a wishlist bug asks dpkg-dev to record it in the changes file or log [35:49].
- [36:00] Plan: discard the binaries a maintainer uploads and rebuild them on the official builders after archive checks [36:20]. Architecture-independent packages might differ depending on where they are built, which the speaker calls a bug [43:43].
- [39:55] Lintian checks belong on the archive side, not on each builder, so every package is checked the same way.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Build images only on machines we control, with no network except the pinned snapshot mirror, and record the exact installed package list in the SBOM | Adapt | Reproducible image build, SBOM, self-hosted runners | The talk's own conditions (controlled host, no downloads, record what was installed) match what makes a build trustworthy |
| Sign releases with a signing key kept off the build host (our YubiKey and TUF procedure), not a key on the builder (our note) | Take | Release signing, TUF metadata | Audience pushback on auto-signing shows the risk of a signing key sitting on a build machine |
| Start every build from a fresh, clean root (snapshot or throwaway chroot) (our note) | Adapt | CI image builds | Same cleanliness problem the talk discusses; our runners should not reuse dirty state |

## Debian packages, tools and commands named
- sbuild, buildd (wanna-build), pbuilder, chroot, schroot
- dpkg-dev, dpkg-source, dh (debhelper) mentioned for debug packages
- packages-arch-specific file, binNMU, dependency waits (dep-wait)
- GnuPG (gpg-agent, subkeys), Lintian, LVM snapshots
- Puppet (used to push builder software), PostgreSQL, Berkeley DB, DSA (Debian sysadmin team), UDD

## One line from the talk
"We have to trust the build D anyway because it does the building."
