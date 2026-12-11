<!-- SPDX-License-Identifier: Apache-2.0 -->
# Upgrade-advisor, analysing system upgrade

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=C_mIZxo1F_A |
| Event and speaker | DebConf9 (2009) per the archive link in the transcript header; speaker introduces himself as Franklin Piat (name may be misheard) |
| Length | 56 min |
| Area | update |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a useful idea (pre-upgrade and post-upgrade health checks), but the tool is old and OneMind swaps whole images instead of upgrading packages in place |

## The answer first
The speaker presents a small tool that checks a Debian machine before a release upgrade and again after it, and warns the user about known problems. Its plugin idea is sound. But OneMind does not upgrade a live system package by package, so we can borrow the idea of checks, not the tool.

## What the talk says
- [02:30] Debian already has good upgrade pieces: dpkg and apt, maintainer scripts, a news file inside each package, and the release notes. [05:58] The speaker says what users still need is predictability, so they can plan and prepare an upgrade.
- [05:30] The news file lives inside the new package, so a user can only read it once the upgrade has started. That is too late for planning.
- [08:40] The tool has two modes: "pre" (before the upgrade) and "post" (after it). It only advises. Asked later why it does not drive the upgrade or fix problems, he says that is beyond the tool's current purpose, though action plugins might be possible [41:25].
- [10:40] Checks are small plugins: packages that vanish in the next release, apt pinning, held packages, half-installed packages, bootloader and kernel readiness. Some repeat what the release notes say.
- [11:50] The speaker admits the checks give false alarms and misses. There is also a machine-readable mode, meant for running over many machines and filtering the output.
- [15:45] A Ubuntu developer in the audience warns against putting all special cases in one central tool (Ubuntu's update manager suffered from that). Better to let each package ship its own check. [18:20] The speaker replies that this forces users to install the newest point release first.
- [32:13] Audience asks for a way to switch off or override single checks; the speaker answers that an admin can simply filter the output. [45:20] Another audience member wants "check only, never fix" to stay the default, since automatic fixes could break a system, and notes that Debian policy says /etc is not changed automatically [46:19].
- [36:30] A hard problem: the checks must match the release being upgraded to, yet the pre-upgrade checks run from the old system's package. The speaker plans to ship a newer version through a point release; audience ideas are a command that fetches the newest checks, or putting them on the install CD. He says he has no perfect answer [39:56].
- [51:19] An Ubuntu developer describes a trial idea for update manager: do the whole upgrade inside a union mount, keep the changes in temporary storage, reboot to test, and only then commit. He calls it fragile; the speaker hopes for real snapshots someday [51:53].
- [52:30] Idea: give news-file entries a priority so the important ones stand out. An audience member notes the changelog format already has a priority field.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Add a "pre-flight" check list that runs before a RAUC update is installed (disk space, health, held state) (our note) | Adapt | RAUC A/B updates, box daemon | Same idea: warn before changing the box; ours is image-based so the checks are different |
| Show important changes in the update notes before the user accepts an update | Adapt | Update UI, TUF metadata | The talk's main pain point is that notes arrive too late |
| Run apt-style in-place release upgrades on a box | Not for us | Image build | We replace the whole image; no package-by-package upgrade (our note) |
| Ship the pre-flight checks inside the signed update bundle so they match the new image, not the old one | Adapt | RAUC, TUF metadata | The talk's open problem: checks shipped with the old system are stale (our note) |
| Treat the union-mount "try, reboot, commit" idea as a precursor of A/B slots with rollback | Watch | RAUC A/B | Same goal, which RAUC already meets (our note) |

## Debian packages, tools and commands named
- dpkg, apt (apt-get update, sources.list change)
- debian/NEWS (news file), release notes
- lintian (compared as a model for explaining messages)
- upgrade-advisor (the speaker's tool, not in Debian 13 as far as we know) (our note)
- checkbashisms (suggested as a plugin), bash and dash
- chroot, union mount (mentioned as ways to test an upgrade safely)

## One line from the talk
"It's an advisor, right? It's not something that you need to do."
