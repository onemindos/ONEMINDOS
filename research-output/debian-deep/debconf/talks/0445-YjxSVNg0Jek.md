<!-- SPDX-License-Identifier: Apache-2.0 -->
# Fast Track repository for delivering fast paced projects

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=YjxSVNg0Jek |
| Event and speaker | DebConf22 (from the archive link); speaker introduced as Praveen, a Debian developer who maintains many packages |
| Length | 12 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a good model for shipping fast-moving apps on a stable base, but we already own that job through Market kits |

## The answer first
Fast Track is an unofficial Debian repository for software that moves too fast for stable or backports, such as GitLab. It works like backports but allows newer sources. For OneMind it is a pattern to know, not something we should depend on.

## What the talk says
- [01:00] Debian stable gets about five years of security support (with long-term support). GitLab upstream only supports each version for about three months.
- [02:20] GitLab monthly security fixes could not be backported fast enough, so it was removed from stable.
- [02:40] Backports requires a package to be in testing, and testing means you can support it for a full release. GitLab cannot promise that, so it fits neither.
- [04:10] Fast Track is the answer: unofficial, same build method as backports (built on stable, dependencies rebuilt), but the policy also accepts packages from unstable, experimental and even the new queue.
- [04:55] It holds GitLab, VirtualBox (no upstream long-term release), and for a while Matrix, which went back to backports once it looked fit for the next stable. Newer Ruby is kept for GitLab because the Ruby maintainers do not want another old version supported for years. Two suites: one for packages that can never enter backports, one "backport staging" for those that might later.
- [07:00] Use: add the repository and keyring to sources.list, then apt install pkg/bullseye-fasttrack. Pin priority is 100, so nothing installs unless you ask.
- [07:40] For GitLab a package of apt pin preferences chooses the right source for each dependency. The speaker thinks apt should do this itself.
- [09:20] Other candidates named: Nextcloud (removed from stable), other web apps, Bitcoin wallets. Firefox non-ESR came up in questions [10:32] as a possible fit, not discussed with the Firefox maintainer. Hosting is sponsored by "Infomaniac" [10:02] (UNCERTAIN spelling).
- [04:08] Fast Track is unofficial for now; it could become official if enough people find it useful.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep fast-moving apps (AI tools, web apps) in k3s containers, not as Debian packages on the read-only root | Not for us | Market kits | Containers update at upstream speed without touching the base image (our note) |
| If we ever ship a newer package than trixie has, use our own signed apt repo with pin priority 100 and a pin-preferences .deb | Adapt | Our own .deb packages and pinned snapshots | Same mechanism as Fast Track, and it stays opt-in (our note) |
| Do not point images at the Fast Track repository | Watch | Image build | The talk says it is unofficial; it is not tied to our snapshot pinning and its signing trust is unclear (our note) |

## Debian packages, tools and commands named
- apt, sources.list, apt pinning (preferences)
- backports (bullseye-backports)
- gitlab, virtualbox, nextcloud, firefox-esr
- fasttrack-archive-keyring (UNCERTAIN exact name)
- an alternative build-dependency resolver for backports builds (heard as "aptitude or ASP code"; probably aspcud, UNCERTAIN)

## One line from the talk
"So fast track is technically the same thing as backports."
