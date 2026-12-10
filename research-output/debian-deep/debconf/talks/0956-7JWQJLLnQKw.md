<!-- SPDX-License-Identifier: Apache-2.0 -->
# Backporting hardware support in Debian

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=7JWQJLLnQKw |
| Event and speaker | DebConf18, 31 July 2018 (from the archive link in the transcript header). A discussion session ("BoF") led by a Debian kernel maintainer who is not named in the transcript. One participant says he worked at Collabora (heard as "Calabra") on driver backports for Intel. |
| Length | 21 minutes (with several long silences while notes are typed) |
| Area | hw |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — short and thin, but it settles one real question for us: how to support hardware newer than the stable kernel, and which way not to try |

## The answer first

The question of the session: Debian "stable" keeps one kernel version for years, so newer hardware is not supported. What should Debian do? Three ways are discussed. Copying single newer drivers into the old kernel is judged not workable. Taking the whole newer kernel from "backports" (an official add-on archive with newer versions rebuilt for stable) is what people already do, and it works. Shipping a second kernel inside stable itself is liked but has no volunteers.

For OneMind: never carry our own driver patches on the stable kernel. When a board needs newer hardware support, build a board variant with the backports kernel, pinned and tested like everything else, and accept that this kernel must keep moving forward to stay secure.

## What the talk says

- [00:10] The host sits down to take notes in a shared document and asks the room to help. He has written up three options beforehand.
- [01:04] Option one: update selected drivers inside the stable kernel. In the past this was mostly the host himself doing the backport (copying newer code into an older version), then asking others to test, and often hearing little back. Sometimes a hardware vendor or another party contributed a tested backport, but rarely. He asks who would work on this or pay developers for it. Nobody answers.
- [02:55] A participant with direct experience: his company did backported drivers for Intel, published on 01.org. It was prone to regressions (things that used to work breaking). In fast-moving areas such as graphics the kernel's inner workings change so quickly that a backport is nearly a new driver. Older graphics chips sometimes stopped working, and nobody knew until a user far away hit it, even with Intel paying for testing. It may work in slow-moving areas with vendor help and hardware. Otherwise not really workable.
- [04:39] Option two, today's practice: new kernel versions go into the stable backports archive soon after the same version reaches "testing" (the staging area for the next release). What is missing is an official way to use that kernel in the installer; the host was told just before the session that this will probably be possible very soon.
- [05:28] He asks who uses backports kernels and whether they clash with the older stable programs around them. One user: several machines, upgraded after install because he needed a newer feature, no problems. A show of hands follows; nobody reports trouble.
- [08:28] Option three: add an alternative, newer kernel version to the stable release itself. This was done once long ago, in the release nicknamed "etch-and-a-half" (heard as "Edge and a Half"). He has just done it again for "jessie" (Debian 8; the number is our note), but only because the jessie backports archive no longer takes uploads. He asks whether to do the same for "stretch" or "buster".
- [09:59] How much extra work is it? As long as the added kernel is essentially the same version as the one in the next Debian release, very little: some one-time work to adjust dependencies and conflicts for the older release, then merging changes. His experience is that this goes smoothly.
- [11:29] A participant prefers the newer kernel in stable proper, because backports feel "not so official", for example for bug reports. The host answers that people do file bugs against backports kernels and he treats them like any other. The kernel barely depends on the older user-side libraries, so a bug caused by the backporting itself is very unlikely.
- [13:16] Security: a backports kernel has a different kind of security support. Once on it, you must keep upgrading to each newer version, until the next Debian release is out and its kernel becomes the steady base. A participant needed this for a Lenovo driver and felt forced onto that moving track. A newer kernel inside the stable release would, the host assumes, be covered by long-term support (LTS).
- [15:13] The host rules out one thing clearly: maintaining an in-between kernel version, neither the stable one nor the next release's one, for the long term is not workable.
- [15:48] A participant notes the three options do not exclude each other; it is a matter of people and priority. He suggests even newer kernels in backports with a lower security promise, while stable sticks to the next release's version.
- [19:21] Closing: backports stay as they are, no extra effort needed. One person offers to help with driver updates and will talk to the host afterwards. No decision is recorded.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Rule: we do not backport single drivers into the Debian 13 kernel ourselves | Take | Kernel, hardware support | The people who tried it, with Intel's money, call it regression-prone and close to writing a new driver. We have no real-board test farm to catch such breaks. |
| For hardware too new for the stable kernel, offer a board variant that uses the kernel from trixie-backports, pinned to a snapshot date like every other package | Adapt | Board definitions, package lists, image build | Debian-native, in line with our house rule. The talk reports no clashes between a newer kernel and older stable programs. Our package lists use the stable linux-image packages today; no backports kernel is pinned (checked in our version lock file). |
| If we ship a backports-kernel variant, commit to moving it forward with every update train until the next Debian release | Take | Update system (RAUC), CVE scan gate | The talk is plain: once on the backports kernel you must keep upgrading to stay patched. An image that freezes an old backports kernel has no security fixes. Our CVE gate should flag that. |
| Run the full boot battery on each backports-kernel bump, and rely on A/B rollback on the box | Take | QEMU batteries T1-T5, health-gated rollback | (our note) Not said in the talk. A whole newer kernel is a bigger change than a stable point update, and our rollback is the safety net for it. |
| Never pick an in-between kernel version of our own to maintain long term | Take | Kernel, real-time variant | The host says maintaining such a version long term is not workable. (our note) Applies to our real-time kernel too: follow Debian's packaged versions. |
| Graphics is the risky area for kernel driver changes; test it on real machines in the lab before a kernel bump reaches owners | Adapt | Hardware lab, old PCs, desktop | The Intel example: older graphics chips broke silently after driver backports. (our note) The talk names only graphics; we would add Wi-Fi. Old PCs are a stated target for us. |
| Installer that can use the backports kernel | Watch | Installer image | Said to be coming in 2018. (our note) Check whether Debian 13's installer images offer it; our own installer writes our image, so this matters less. |

## Debian packages, tools and commands named

- linux (the Debian kernel package) — stable version, backports version, and an alternative version added to stable — in Debian.
- stable-backports (stretch-backports, jessie-backports named) — official archive of newer versions rebuilt for stable — Debian service.
- Debian installer — had no official way to use the backports kernel at the time — in Debian.
- Debian LTS — long-term support for older releases; expected to cover a kernel that is in the stable release — Debian project.
- 01.org — Intel's open-source site where backported drivers were published — not Debian.
- Gobby — shared note-taking tool used in the room — not stated.
- Release names used: etch (with the "etch-and-a-half" update), jessie, stretch, buster — Debian 4, 8, 9 and 10 (the numbers are our note, not said in the talk).
- No commands are named in the talk.

## Open questions and things to verify

- The talk is from 2018 and records no decision. (our note) Check what Debian does today: whether Debian 13 has a backports kernel on a regular schedule, and whether installer images with it exist.
- (our note) Our rpi5 board already carries a newer kernel than Debian 13's, from Raspberry Pi's own archive (checked in the board files). Would the trixie-backports kernel serve a Pi 5 well enough to replace it?
- Which of our target machines actually need a kernel newer than Debian 13's? Without a concrete list (a specific Wi-Fi chip, a new graphics chip, Raspberry Pi 5 features) the variant is not worth building.
- Non-free firmware files must match the kernel: a newer kernel may need newer firmware packages from backports too (our note). Not discussed in the talk.
- How a backports kernel interacts with our real-time variant and with signed out-of-tree modules for the GPU board is not covered.
- One participant's example was heard as "Sonopold support" (UNCERTAIN; could not be identified) and later as a Lenovo hardware driver.
- Our update bundles replace the whole system image, so a kernel change always ships together with its matching modules. Confirm the same holds for add-on kits that carry kernel modules.
- Should the backports-kernel variant have its own update channel name, so a box never crosses from one kernel track to the other by accident? (our note) We already separate boot routes this way.
- The host is not named in the transcript. "Calabra" is taken to be Collabora (UNCERTAIN).
- Several minutes of the recording are silence, so the content is closer to twelve minutes of talk.

## One line from the talk

"You basically end up writing a new driver."
