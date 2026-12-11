<!-- SPDX-License-Identifier: Apache-2.0 -->
# Hardware support in Debian stable

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=vlJrqh3P15c |
| Event and speaker | DebConf13 (2013, per the archive link in the transcript header); run by the meeting host as an open discussion with the room (host's name and role not stated in the talk) |
| Length | 17 |
| Area | hw |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a clear statement of the "new hardware vs. stable kernel" tension, but a 2013 discussion with no firm answer |

## The answer first
This is a short discussion, not a lecture. The problem: a stable Debian release often does not drive
brand-new laptops (no Wi-Fi, no accelerated graphics), and fixing that risks breaking machines that already work.
The room weighs four options: newer kernels, copying whole driver subsystems, a "compat drivers" add-on package,
and choosing the graphics driver by chip ID. For OneMind the lesson is to plan, early, how a box on Debian 13
gets support for hardware newer than the release, and to test old hardware for regressions every time we change it.

## What the talk says
- [00:26] On a new laptop, Debian stable usually gives no Wi-Fi and no working graphics acceleration. Users must fetch firmware from a separate archive area (heard as "back box", probably backports or non-free, UNCERTAIN). The installer was only starting to offer non-free firmware. This keeps non-expert users away.
- [01:21] Debian already backports some drivers into stable updates, but Wi-Fi and graphics are hard: those kernel subsystems change a lot, so one driver cannot simply be lifted out.
- [01:59] The "compat drivers" project (UNCERTAIN name; it backports newer kernel drivers so they build on an older kernel) could help, but taking every driver from a newer kernel risks regressions, which is the opposite of what "stable" promises.
- [03:17] A participant asks: why not just ship newer kernels, since the kernel is fairly separate from the rest of the system? The host answers that there are always regressions, Debian lacks the testing resources, and newer kernels would have to be easy to install and security-supported.
- [04:30] A graphics developer notes other distributions copy the whole kernel DRM directory (DRM: the kernel's graphics driver core) from a newer kernel plus a few core patches. The host says it is possible but needs a big testing effort.
- [05:45] A testing trap: if you ask people to test, you mostly hear from those whose new chip now works, not from those whose working setup silently broke.
- [06:10] Idea from the user-space graphics side: make the libGL loader read the graphics chip's PCI ID (a hardware model number) and load a different driver file. Old chips keep the old Mesa driver; new chips get a newer Mesa driver installed alongside. No regression for old chips, because new chips did not work at all before.
- [07:27] Why not split Intel's driver by chip generation? They had just split old from new code in Mesa, costing thousands of extra lines to maintain. Every split means duplicated code and older chips stop getting fixes.
- [09:15] The kernel side is harder: two copies of the Intel kernel driver would still share the DRM core, which now also talks between drivers. Nobody had an answer for that.
- [11:28] Network card drivers are easier to backport because the network driver interface changes less, says a participant who maintains one.
- [13:11] Could compat drivers be a separate optional package? Its modules would install to the kernel's "updates" directory and override the stock ones. The installer's hardware detection would need to know which PCI IDs need it.
- [14:37] It would need a new package for each point release, and upgrades between them could regress, but only for people who needed it anyway. That is no worse than today's choice: a backports kernel, which has no real security support.
- [15:42] One big package or several (Wi-Fi, network, and so on)? Nobody had packaged it yet. At the end ([16:56]) someone, probably the host, offers to try packaging it.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Write down our rule for new hardware: stock Debian 13 kernel by default, the trixie-backports kernel only as a tested, opt-in image variant (our note) | Adapt | Image build / kernel | The talk shows "just use a newer kernel" has a cost; we should decide it on purpose |
| Keep firmware-* packages from non-free-firmware in the image where hardware needs them (our note: Debian ships this since Debian 12) | Take | Image build / hardware | The talk's main user pain is missing Wi-Fi and graphics firmware |
| Keep a regression test on old x86 PCs whenever kernel, firmware or Mesa changes | Take | Testing / hardware lab | The talk's warning: testers report new chips working, not old ones breaking |
| Avoid out-of-tree driver bundles (compat / backports drivers) | Not for us | Kernel | Hard to keep security-patched; conflicts with Secure Boot module signing (our note) |
| Track Mesa versions for the Wayland desktop and kiosk on newer GPUs | Watch | Desktop / kiosk | New GPUs may need newer Mesa than the release ships |
| Keep a supported-hardware list per role (hub, worker, leaf) with the kernel each was tested on | Adapt | Hardware / docs | Makes "does my box work" a lookup, not a guess |
| Network cards: prefer stock drivers; backports are lower risk than graphics | Watch | Kernel / networking | The talk says network driver interfaces change less |

## Debian packages, tools and commands named
- Linux kernel (linux-image packages) — the kernel — Debian package, discussed throughout
- compat drivers (later called backports drivers) — newer kernel drivers built against older kernels — talk says not packaged in Debian yet (name UNCERTAIN)
- backports — newer packages rebuilt for stable — in Debian; talk says no real security support then
- Mesa — open-source graphics drivers in user space — in Debian
- libGL loader / DRI driver files — the part of Mesa that picks the driver — in Debian as part of Mesa
- DRM — kernel graphics core — part of the kernel
- i915 / i965 — Intel graphics drivers — named; split discussed
- discover — hardware detection used by the installer — named as needing to know PCI IDs (UNCERTAIN)
- non-free firmware — binary firmware for devices — mentioned as the source of missing Wi-Fi firmware
- Debian installer — installs Debian — said to have just gained an option to fetch non-free firmware
- updates directory (kernel modules) — where override modules go — named for a compat package

## Open questions and things to verify
- The talk is from 2013. Since then Debian added the non-free-firmware area and ships firmware in the official installer (our note, from Debian 12). Much of the pain described is now reduced.
- Did the PCI-ID-based driver choice in Mesa ever ship? (Not stated; verify.)
- Was compat drivers ever packaged for Debian? The talk ends with only an offer to try.
- Mesa version numbers heard as "9.1" and "9.2", and chip names "Ivy Bridge", "Bay Trail", "Iron Lake" (Ironlake) are likely right but UNCERTAIN.
- For us: which arm64 boards (Pi 5, Jetson) work on the stock Debian 13 kernel, and which need vendor kernels? Not covered by the talk.
- Does a backports kernel stay signed for Secure Boot with our own keys, and how does that fit RAUC A/B images? (our note; verify)
- Is the trixie-backports kernel security-supported today? The talk said backports had no real security support in 2013; check the current policy.
- The real-time kernel variant raises the same question: newer hardware may need a newer RT kernel. Not covered.

## One line from the talk
"We always have regression."
