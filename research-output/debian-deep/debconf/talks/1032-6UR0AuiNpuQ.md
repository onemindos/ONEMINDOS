<!-- SPDX-License-Identifier: Apache-2.0 -->
# Help the kernel team help you

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=6UR0AuiNpuQ |
| Event and speaker | Debian MiniConf Hamburg (from the archive link in the transcript header, dated 2018-05-20). Speaker introduced as Debian kernel maintainer "Ben Hatchins", most likely Ben Hutchings (UNCERTAIN spelling) |
| Length | 15 |
| Area | hw |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — short, practical rules for how we report kernel bugs and stay on Debian's kernel instead of carrying our own patches |

## The answer first
The Debian kernel team is small and part-time, so it rewards people who report bugs well, send fixes as upstream commit references, and add features upstream first.
For OneMind, which ships Debian's stock kernel on generic x86 and arm64 boxes (Pi images use the Raspberry Pi kernel), the lesson is: stay on Debian's kernel, report hardware bugs with `reportbug kernel` from a real box, and never carry kernel feature patches of our own.
The single most useful thing: write a short "how we report a kernel bug" runbook for our lab (R530, Pi 5, old PCs) that follows these rules.

## What the talk says
- [00:17] The speaker has been on the Debian kernel team about ten years. The team is about a dozen people, mostly unpaid and with other Debian jobs, so they have only a few hours a week.
- [01:18] There is a steady flow of bug reports and a large backlog that Debian itself will probably never work through; some will be fixed upstream instead.
- [01:42] First tip: report bugs upstream (to the kernel developers). Any kernel from testing, unstable, experimental or the newest backports is recent enough for upstream to care.
- [02:24] Some kernel areas use a Bugzilla tracker; many want reports by mail on their list. The MAINTAINERS file (who looks after each part of the kernel) is packaged in the linux-doc package.
- [03:10] Also file it in Debian, and link the two with the bug tracker's "forwarded" command so status changes are visible.
- [03:29] Include the right information. The kernel packages ship hook scripts for reportbug (Debian's bug-reporting tool) that collect machine details automatically; this beats picking commands yourself.
- [04:12] To report on the running kernel, use `reportbug kernel`; it finds the right package. Otherwise report against the exact versioned image package (example given: the stretch amd64 kernel of the day).
- [04:43] Do not file bugs against metapackages like linux-image-amd64 (they only point to the current kernel), and not against firmware packages unless you are sure the fault is in the firmware, not the driver.
- [05:16] New features must go upstream first. Debian has some long-standing kernel patches it wants to shrink, not grow. Once a feature is accepted upstream, Debian is happy to backport it, because the patch disappears at the next upstream version.
- [06:38] If upstream fixed your bug, tell Debian which commit it is; stable releases may not get it for months, or at all. A commit ID is ideal; a Patchwork link (a tool that collects patches and their discussion from mailing lists) is good; a mailing-list archive link is slower because archives mangle patches.
- [08:17] A bare patch with no upstream source is a problem: the team cannot trust it is what it claims, unless it is a signed mail from a Debian developer. Backports must name the upstream commit.
- [09:16] Talk to the team, not one person: bugs go to the Debian bug tracker, other mail to the Debian kernel mailing list, quick chats to the #debian-kernel IRC channel. Only unpublished security issues go privately, to the speaker and the Debian security team.
- [10:36] Packaging changes (kernel config, making the packaging easier for derivatives) are welcome as merge requests on Salsa (Debian's GitLab). Since moving there, the team accepted 14 merge requests in four weeks; he says that in a comparable four-week stretch on the old Alioth server only one patch to the kernel package came from neither upstream nor a team member.
- [13:33] Q&A: the hardest long-standing patches log every missing firmware file in one standard format (the installer uses this to warn about missing firmware) and remove drivers' own duplicate messages; the second one conflicts at every update.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep shipping Debian's stock kernel (linux-image-amd64 / linux-image-arm64) and avoid our own kernel patches | Take (we already do this on generic x86 and arm64; the Pi images use the Raspberry Pi kernel today) | Image, os/rootfs package lists | Our amd64 and arm64 package lists already pull Debian's metapackages; every carried patch is upgrade pain, as the talk shows |
| Write a lab runbook: reproduce on a real box, run `reportbug kernel`, file upstream too, link with "forwarded" | Take | Hardware lab, release QA | Gives the team well-formed reports they can act on; builds goodwill with Debian |
| When we need a kernel fix early, ask Debian to backport it by naming the upstream commit, rather than patching our image | Take | Kernel, update flow | Matches the team's preferred way; keeps our image Debian-native |
| Install `linux-doc` only in the developer tool kit, not the base image, so people can find the MAINTAINERS file | Adapt | Developer tool pack | Useful for upstream reports; too big for the base (our note) |
| Rely on the kernel's standard missing-firmware log lines to tell the owner which non-free firmware is needed | Adapt | Installer, setup wizard, firmware layer | The talk says Debian patches the kernel to log missing firmware the same way every time; we can read those lines (our note: verify the format still exists in Debian 13) |
| For the real-time kernel variant and Pi 5 / Jetson kernels, prefer Debian-built kernels where they exist | Watch | Board support | Non-Debian kernels cannot use this support path at all (our note) |
| Send kernel config wishes (for example options our boxes need) as Salsa merge requests | Watch | Kernel config | The talk says these are reviewed fast; better than a private config fork |

## Debian packages, tools and commands named
Plain words: a "metapackage" is an empty package whose only job is to pull in the current real one.

- linux-image-<version>-amd64 — the real versioned kernel package — in Debian (example from stretch)
- linux-image-amd64 — metapackage pointing to the current kernel — in Debian; do not file bugs here
- linux-doc — kernel documentation, includes the MAINTAINERS file — in Debian
- reportbug — Debian's bug-reporting tool; `reportbug kernel` targets the running kernel — in Debian
- firmware packages (non-free firmware) — named generally
- Debian bug tracker "forwarded" command — links a Debian bug to an upstream report
- Patchwork — upstream patch-tracking web tool — not a Debian package in the talk
- Bugzilla — bug tracker some kernel areas use
- Salsa — Debian's GitLab; Alioth — the older hosting it replaced
- #debian-kernel on irc.debian.org — team IRC channel

## Open questions and things to verify
- The talk is from 2018. Team size, workflow and the long-standing patch list may have changed; check the current Debian kernel team pages and Salsa repo (our note).
- Is the standard missing-firmware log patch still carried in the Debian 13 kernel? Our setup could depend on it. UNCERTAIN.
- Does Debian 13 ship a real-time kernel flavour we can use, and does the kernel team support it the same way? Not covered by the talk (our note).
- Raspberry Pi 5 and Jetson boards often need vendor kernels; the talk's advice only fits Debian-built kernels (our note).
- The exact package version given as the example was heard as "4.9.0-6 amd64" (UNCERTAIN).
- The speaker's name was transcribed as "Ben Hatchins". UNCERTAIN.
- Our boxes run read-only roots with no mail set up; check whether reportbug can save a report to a file so a person can send it from another machine (our note).
- The talk does not say how much of the reportbug hook output is private (hardware serials, network details); review before we send reports from owners' boxes (our note).
- How should we report bugs that only appear with our own settings (Secure Boot with owner keys, TPM unlock)? The talk does not cover this.

## One line from the talk
"...report a bug in the currently running kernel is just reportbug kernel."
