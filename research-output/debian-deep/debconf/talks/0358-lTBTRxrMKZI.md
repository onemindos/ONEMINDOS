<!-- SPDX-License-Identifier: Apache-2.0 -->
# Discussing changes to the Debian key package definition

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=lTBTRxrMKZI |
| Event and speaker | Debian Reunion Hamburg 2023 (from the archive link in the transcript header). Speaker "Paul", who says he is on the release team (surname not stated in the talk). |
| Length | 20 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 1 — release-team internals about testing auto-removal; our pinned trixie images are barely touched, so it is background only |

## The answer first
"Key packages" are the packages Debian needs for a working system plus everything needed to build them. Debian's release team uses the list to decide which packages can be removed automatically when they have release-critical bugs. For OneMind this is background: a package outside the list can vanish from Debian testing, which matters for our pins.

## What the talk says
- [00:30] The speaker is on the release team and wants to change how the key package set is defined. The talk is a discussion, and he says changes would come after the release, not the next week.
- [01:19] Definition: packages needed to run Debian, then their source packages, then the build dependencies of those, repeated until the set is complete. It is a few thousand packages [19:45].
- [02:06] Main use: packages in the set are never auto-removed for release-critical (RC) bugs; others can be. The scripts are written in Perl.
- [02:47] Problem: RC bugs in key packages get less attention, since the maintainers do not get the usual warning email that the package will be removed. The set is too big: a GUI monitoring tool with an RC bug stayed, and documentation tools count as key because nearly everything builds docs.
- [04:42] Ideas: drop build dependencies marked with the "nocheck" build profile from the set; stop letting the task packages built from the tasksel source (heard as "task cell"; UNCERTAIN) decide what is key, since it pulls in every desktop; or treat only some binaries of a source as key.
- [05:26] He admits that dropping build dependencies breaks the promise that users can build the software from source, but argues it is defensible when the profile still yields the normal binaries. Source packages that cannot be built in testing must be fixed before release.
- [08:50] A related idea of "flavors": split one source package into several independent builds from one tarball, so only one build is key. It differs from build profiles because the outputs do not overlap.
- [11:44] Objections: dropping test dependencies weakens tests; "nocheck" builds are not reproducible and often break; a better fix might be to notify maintainers. His reply: the threat of auto-removal works, sending thousands of emails got about ten RC bugs fixed in one day [17:44].

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Check our package list against the key set; anything outside it can be auto-removed from testing, so pin from a snapshot and keep a copy (our note) | Watch | Pinned snapshot.debian.org package list | Our images use trixie, now stable, so risk is low but real for later cycles |
| Use build profiles (nocheck, nodoc) in our own .deb builds to keep builds small (our note) | Watch | Our own .deb packages | The talk only discusses nocheck, and critics say nocheck builds are not reproducible and often break, so test before relying on it |

## Debian packages, tools and commands named
- tasksel (heard as "task cell"; UNCERTAIN)
- Debian Installer
- build profiles (nocheck)
- CDBS
- GNOME and KDE tasks
- release team auto-removal scripts (Perl)
- reproducible builds

## One line from the talk
"The threat of auto removal works."
