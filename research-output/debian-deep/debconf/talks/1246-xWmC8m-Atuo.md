<!-- SPDX-License-Identifier: Apache-2.0 -->
# Preparing for Wheezy LTS

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=xWmC8m-Atuo |
| Event and speaker | DebConf15 (from the archive link in the transcript header); speakers not named in the talk. It is a discussion session (BoF) between the LTS team and security team members |
| Length | 46 min |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — useful background on how Debian runs long-term security support, but it is about Debian's own team process, not about building an image |

## The answer first
This is a team meeting about how Debian's volunteer LTS (long-term support) group should extend security support for the Wheezy release. It gives OneMind a few lessons on how long support lasts, which architectures get covered and how embargoed bugs are handled. It changes nothing in our build.

## What the talk says
- [00:07] The group wants to keep using the normal security archive for LTS, so users never edit their package sources. The open point is handing upload rights from the security team to the LTS team.
- [03:11] Each release would get about five years of support in total: roughly two and a half from the security team, then two and a half from LTS. The speakers call the LTS experiment a success and say it will continue for future releases.
- [04:40] The earlier Squeeze LTS suite had no approval queue, so any Debian Developer could upload straight in. Speakers prefer to keep it simple so package maintainers can fix their own packages. The plan: stay open, revisit if problems appear.
- [14:20] A worry: the security archive host also holds secret (embargoed) bug information, and more people with access means more risk. Another gap: archive mails go only to the security list, so uploaders do not see rejections. The fix planned was to also mail the person who signed the upload.
- [06:27] Squeeze LTS covers only amd64 and i386, but the other architectures stay visible in the same suite, so packages look out of sync between them. Speakers saw this as mostly a display problem and suggested removing the unsupported architectures from the suite so users notice they are no longer supported.
- [21:29] Someone asked about adding ARM (armhf) because a hosting customer wanted it. Opinions were split: one speaker asked why not support every architecture, others warned of extra build failures, hard-to-update kernels and Java that keeps breaking off x86, and said to spend effort only on what people really use. No decision was reached in the recording.
- [26:46] Usage data from sponsors' machines helps decide which packages to cover. Browsers (Iceweasel, Chromium) need newer compilers and Python than the old release has, so some are technically impossible and others are a policy call. One company (EDF) builds Iceweasel in a separate build environment and injects the result into its own suite. OpenJDK is also brittle to keep updated [24:50].
- [35:05] Virtualization (KVM, Xen, QEMU) is widely installed by sponsors, but old QEMU fixes are invasive to back-port. Xen has a longer upstream support window, so it is easier.
- [40:40] For embargoed bugs, the security team prefers one named LTS person joining the private vendor list over a forwarding alias, so that person does the work themselves and keeps the secrecy rules.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Plan our own support window per release, with a clear end date | Adapt | Release policy (docs/leap) | Debian's five-year split shows a window must be stated up front |
| Do not promise support for fast-moving browser or AI packages from an old base | Watch | Image package pinning | Old toolchains cannot rebuild new upstreams (our note) |
| Keep arm64 and x86 builds both tested before claiming support | Adapt | CI and QEMU batteries | The talk shows extra architectures mean extra regressions |
| Track Debian security announcements (DLA/DSA) for our pinned snapshot | Take | CVE scan gate (Trivy) | LTS advisories are the source for old-release fixes (our note) |

## Debian packages, tools and commands named
- security archive (security.debian.org), the LTS suite for Squeeze
- qemu, kvm, xen (virtualization packages)
- iceweasel (Firefox rebuild), chromium, openjdk
- DLA (Debian LTS Advisory) and DSA (Debian Security Advisory)
- linux-distros style private vendor mailing list for embargoed issues (name UNCERTAIN, heard as "Linux vendors")

## One line from the talk
"we can clear this experiment as a success"
