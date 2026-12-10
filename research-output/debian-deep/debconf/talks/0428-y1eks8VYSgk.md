<!-- SPDX-License-Identifier: Apache-2.0 -->
# Fixing the firmware mess

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=y1eks8VYSgk |
| Event and speaker | Steve McIntyre, introduced as a former Debian Project Leader who leads the images team. He says the session is in Prizren and that the work must land before bookworm is released. The archive link in the transcript header names DebConf22 (2022). |
| Length | 44 minutes |
| Area | hw |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — confirms the firmware choices we already made and adds a few concrete ideas on how to tell the owner what closed firmware runs on the box |

## The answer first

Firmware is the small program a hardware part (Wi-Fi card, graphics chip, processor) needs before it works. Most of it is closed source. This session is the discussion that led Debian to create a separate `non-free-firmware` part of its archive and to rethink whether firmware belongs on the normal install image.

OneMind already follows the outcome: our image turns on `non-free-firmware` only, never the wider `non-free`. The single most useful thing to take is the user-experience lesson from the room: install the firmware without asking, do not frighten the owner, and keep a plain list on the box that says which closed firmware is in use and why.

## What the talk says

- [01:03] This is a BoF (a discussion session, not a lecture). The speaker lays out the problem and options, then asks the room to help choose. He promises a summary email afterwards.
- [01:55] Background: most hardware needs firmware. Some is built into the device and you never see it. Some must be loaded by the operating system at start-up: Wi-Fi above all, then graphics, some wired network cards, and more and more audio. Nearly all of it is non-free (closed source).
- [04:11] Debian's situation at the time: firmware sits in the `non-free` section. Users either carry a separate firmware bundle on a USB stick, or use the "unofficial" install images that include firmware. Those images are made by the same team, with the same tools, on the same day and signed with the same key; they are only kept in a separate, hard-to-find place.
- [05:46] A show of hands: almost nobody in the room has a laptop that works without loading non-free firmware. Wired network used to work without it on many laptops; Wi-Fi basically never does. So the official image is of little use to a typical user.
- [07:14] Step one is already done: the archive software (dak, heard as "DAC") now supports a new component called `non-free-firmware`. The reason: if you switch on all of `non-free` just to get firmware, you may later install other closed software without noticing. A firmware-only component avoids that.
- [09:04] There is no automatic sorting. Package maintainers must move their packages by changing the section in the package's control file; at the time of the talk nobody had done it yet. Every tool that knows the archive layout must learn the new component.
- [21:21] A rough first rule for what belongs there, taken from the mailing-list discussion: packages named `firmware-*` and packages that install files into the system firmware directory. Not final.
- [10:23] Open at the time: whether firmware packages should stay in `non-free` as well for a while. One maintainer plans transitional packages so that users are at least told their firmware has moved.
- [12:00] Asked whether these packages will be built automatically by Debian's build machines, the speaker says he expects so. Most contain no compiled code at all: they are ready-made binary files from the hardware maker that Debian is allowed to pass on.
- [12:54] The options for install images: (1) keep two sets and make the firmware set easier to find; (2) stop making firmware images at all; (3) make the firmware images official, side by side with the free ones; (4) put firmware into the one official image; (5) something else.
- [14:50] A participant points out that modern "firmware" (graphics cards, for example) is a whole operating system in itself. The speaker's line: it is firmware if the hardware maker supplies it, the hardware needs it, and it runs outside the operating system's control, whether it is 8 kilobytes or 100 megabytes.
- [17:08] If firmware goes into the image, the installer should say which devices need which firmware. But asking first cannot always work: on recent Intel laptops the sound needs firmware, and a blind user driving the installer by speech hears nothing until it is loaded. Graphics firmware for high-resolution screens is expected to be next.
- [21:54] Several people argue the default must be "use the firmware" with no question for ordinary users, because they cannot judge the question and it only scares them. Others answer that install time is the one moment to tell people. Middle ground [25:00]: a calm notice that firmware was installed, with a way to read more. Later ideas [31:12-33:30]: a note at the end of the install, at first login or in the login message, or a text file on the system listing the firmware in use (also useful on pre-installed machines, whose owners never see the installer).
- [23:20] The speaker will not decide alone. He will put it to a General Resolution (a vote of all Debian developers), because it touches Debian's core principles.
- [26:57] Older Raspberry Pi models need non-free firmware just to start, so nothing can be asked beforehand. The speaker's rule for such images: say clearly in the image description what is included, and make it easy to find on the installed system.
- [27:33] Support question: shipping firmware implies supporting it, yet Debian cannot fix a closed blob. Downgrading the package is possible but not well supported. Example: processor microcode updates for the Spectre and Meltdown flaws cost performance but are security fixes. Once firmware is installed, the firmware component must stay enabled in the package sources so that security updates arrive. A participant suggests [28:32] a simple colour signal: green when Debian can support everything on the machine, orange when parts are outside its control.
- [33:41] A show of hands in the room: nobody for option 1 or 2; a fair number for option 3; option 4 is also put to the room (the count is not clear in the recording). A participant called Jonathan, who refers to his own Project Leader talk, prefers two clearly labelled images side by side: the fully free one as the official image and a second one with firmware added. Another participant says that side by side the word "unofficial" means nothing and a plain name such as Debian plus non-free firmware is better; the speaker agrees.
- [36:56] Processor microcode is firmware too, and it carries security fixes for nearly every machine, servers included. So this is not a laptop-only matter.
- [37:52] The kernel has no public way to list the firmware it has loaded, although it keeps a list internally. Participants ask for a tool that lists the firmware in use, could let you switch to a free replacement if one appears, and tells you when the loaded firmware is older than the one on disk (a restart is needed).
- [41:49] Many new laptops have no wired network port. A network-install image without firmware leaves such a user with no network and a bare command line.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Enable only `non-free-firmware`, never all of `non-free` | Take (we already do this) | Image build, package sources (`os/rootfs/sources`) | Our source file lists `main non-free-firmware` only. This is exactly the reason the component was created. |
| Ship firmware by default, including processor microcode, and do not ask during setup | Take (we already do this) | Image build, firmware layer (`os/rootfs/firmware`), first-run setup | The image includes firmware by founder decision, with a fully open build as an option. The talk backs "default yes, no scary question". |
| Show the owner a calm "closed firmware on this box" page: name, what device needs it, licence | Adapt | Dashboard and `onemind` CLI | We already write a firmware licence list into the image. Surfacing it is cheap and matches the room's "inform, do not scare" conclusion and our sovereign-ownership promise. |
| Put Wi-Fi firmware on the installer image itself | Take | Signed installer image | Our firmware notes list the installer stick as a follow-up. A laptop with no wired port cannot install without it. |
| If setup ever offers speech or a screen reader, load audio firmware before the first question | Watch | Installer, first-run setup, kiosk | The talk's example of a blind user who cannot be asked without sound. |
| Treat every firmware change as a hardware-lab test item, and rely on A/B rollback | Adapt | Update pipeline (RAUC), hardware lab | Nobody can fix a closed blob. Our pinned snapshot plus rollback is the only cure for a bad firmware version, and QEMU cannot test real firmware. (our note) |
| Name the two builds plainly: "with firmware" and "fully open" | Take | Release naming, download page | The talk shows how a vague label ("unofficial") confused users for years. |
| Add a check that lists firmware files the kernel asked for but did not find | Adapt | Diagnostics, live-bug loop | The room wanted such a tool. The kernel log already records missing firmware requests; a small check can report them. (our note) |

## Debian packages, tools and commands named

- `non-free-firmware` — new archive component for firmware only; announced in the talk as now supported by the archive software.
- `non-free` — the older section holding all closed software, firmware included.
- dak (heard as "DAC") — the Debian archive management software.
- debian-installer ("DI") — the Debian installer; in Debian.
- `firmware-*` packages — the family of firmware packages; named as the first candidates for the new component.
- Intel microcode and AMD microcode packages — processor fixes loaded at start-up; named as firmware packages (exact package names not spoken).
- Raspberry Pi images — named as images that, for older models of the board, cannot boot without firmware.
- Gobby — shared note-taking tool used in the session.
- lintian — package checker, named only as an example of warnings that people over-react to.
- GNOME, KDE — desktops, named as places to show a notice or as full images to download.
- Emulators and old game files — raised and ruled out of scope: they are not firmware for the hardware in front of you.

## Open questions and things to verify

- The talk ends before the vote. (our note) Debian later voted to include firmware on the official images, and Debian 12 and 13 ship that way; our build already relies on the component existing in trixie.
- Does every firmware package we need for old PCs, the Raspberry Pi 5 and Jetson sit in `non-free-firmware` in Debian 13, or do some still sit in `non-free`? Check per board before adding hardware. (our note)
- The room asked for a kernel interface that lists loaded firmware. The talk says none existed. Verify what Debian 13's kernel offers before building our own check. (our note)
- fwupd, which we ship for vendor firmware updates, was not discussed in this session. It covers a different kind of firmware (stored in the device) from the loaded-at-boot kind discussed here. (our note)
- Names of participants are from speech-to-text and partly unclear. UNCERTAIN: "Ansgar", "Helmut", "Gunnar", "Enrico" are plausible Debian names but were not all clearly heard.
- The count of hands for option 4 is not audible in the transcript. UNCERTAIN.

## One line from the talk

"We're not trying to scare people. We're trying to inform people."
