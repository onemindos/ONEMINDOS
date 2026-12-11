<!-- SPDX-License-Identifier: Apache-2.0 -->
# Point releases

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=IvUvwua4qoU |
| Event and speaker | DebConf9 (2009) per the archive link in the transcript header; speaker not named in the transcript (talks as a release team member) |
| Length | 42 min |
| Area | update |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — shows exactly how Debian stable changes after release, which tells us when and how to refresh our pinned snapshot |

## The answer first
A Debian "point release" (for example 13.1, 13.2) is the only moment stable changes. It bundles security fixes, serious bug fixes and installer fixes. (Our note: this suggests our image pins should be refreshed on a rhythm tied to point releases, not at random. The talk is from 2009 and describes the Lenny-era process.)

## What the talk says
- [00:50] Users learn about a point release from a mail to the announce list. It says stable is still stable: no new features, only security and serious fixes.
- [02:12] Some security fixes arrive through a point release, not through a security advisory. The security team is short-staffed and passes less critical ones to the release team.
- [03:50] Many packages are simply rebuilt after a kernel fix. The /etc/debian_version file now shows the exact point release, which helps trace which update broke a system.
- [05:35] The installer is also fixed in point releases (for example text that could not be read on screen).
- [08:00] How a fix gets in: upload to "proposed-updates", where the release team reviews it, and users can test it by adding one line to their apt sources. Fixes should have a bug number [09:28] and be tested in unstable first [10:05]. Security uploads are copied there automatically [10:45].
- [15:57] The release team keeps a status page showing each upload as pending, approved, waiting on other architectures, or rejected. [18:07] Every change, including removals, happens only at point-release time. [23:38] Many teams must be present that day: press, archive, CD builders, mirrors, translators.
- [22:08] Security updates must be built on all architectures in the security archive before they enter proposed-updates, because building in two places would give different binaries and cause problems.
- [28:44] A broken package-task setting (stale release name in a script) was first noticed only when the CDs were built, after the update was already out. An audience member concludes test CD images should be built from proposed-updates too.
- [25:10] Problem raised: few people test proposed-updates. Audience suggests making it a full suite (not partial) so it is easier to test. Not done yet at the time of the talk.
- [30:26] "Point release and a half": a one-off extra release with a newer kernel and graphics drivers for new hardware. [31:55] Feedback was positive, but a newer kernel did not come with matching modules [32:22]. [33:22] An audience member says it was slow and needed more volunteers; [37:15] a second kernel also means more security-team work.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Move the snapshot.debian.org pin forward on a schedule that follows each Debian 13 point release, then run the full QEMU test battery (our note) | Adapt | Reproducible image build, T1-T5 tests | Point releases are the one day stable's package set changes; refreshing then keeps us current without drift |
| Test the proposed-updates set in CI before a point release lands, as an early warning (the talk asks for more testers) | Watch | CI on self-hosted runners | The speaker says too few people do this; we could be one of them |
| Use the "point release and a half" idea (newer kernel for new hardware) as a model for our hardware kernel choices (our note) | Adapt | x86 and arm64 kernel variants, Pi 5, Jetson | Debian's own backports kernel serves the same need; document which hardware needs it |

## Debian packages, tools and commands named
- proposed-updates (suite), sources.list line to enable it
- debian-security (security archive), DSA numbers
- /etc/debian_version (set by base-files)
- debian-installer, CD builds
- Debian bug tracking system (BTS), popcon
- stable, testing, unstable, volatile, backports

## One line from the talk
"There is not a single change in stable between point releases."
