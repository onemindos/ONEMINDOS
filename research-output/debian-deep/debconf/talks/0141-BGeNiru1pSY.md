<!-- SPDX-License-Identifier: Apache-2.0 -->
# Supporting complex camera stacks

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=BGeNiru1pSY |
| Event and speaker | Speaker given as "Ricardo" (surname not stated). The archive link in the transcript header points to MiniDebConf Cambridge 2023. He says he works on ChromeOS camera work at Google. |
| Length | 40 min |
| Area | hw |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — good explanation of why laptop and phone cameras fail on Linux; not on our path now |

## The answer first
Simple USB webcams work on Linux. Modern laptop and phone cameras do not, because they are small computers with secret vendor software. The speaker wants Debian packages for a new kernel interface so users can use them. For OneMind this matters only if a box needs a built-in camera. Plain USB cameras are fine.

## What the talk says
- [01:10] Standalone cameras (webcams) have worked since 2002 through the Video4Linux2 kernel interface. Apps such as GStreamer can use them. Kernels should not convert video formats.
- [07:50] Phone-style cameras are chains of separate hardware blocks. The "media controller" lets software connect them, but apps do not know the order and settings.
- [09:10] A raw sensor image is noisy and badly coloured. Vendors keep the processing that fixes it secret ("secret sauce"). Later the speaker says this is mainly auto exposure, auto gain and auto focus [25:14], and that patents are a big reason vendors will not open it [31:05].
- [10:10] libcamera is the open answer. It knows each hardware family ("pipeline handler"), offers a stable API, and works with PipeWire, GStreamer and a Video4Linux emulation. Vendor binaries can run in a sandbox.
- [13:10] Newer "complex" cameras hide a whole computer with their own processors. Video4Linux was built to wire blocks together, not to program them, so it fits badly.
- [15:50] Proposal: a new kernel interface (called "ISP" or "Kcam" in the talk; spelling UNCERTAIN) that keeps the kernel small, moves the complexity to user space like the graphics stack (Mesa), and requires an open implementation, while leaving room for closed extras.
- [18:30] Video4Linux maintainers disliked the idea. Vendors in turn put software inside cameras to fake a webcam, which is a security worry because that code has memory access.
- [20:45] The speaker knows of no phone running Debian with a working camera, and complex cameras are now entering laptops, so some people cannot run Debian on hardware they bought.
- [23:00] Plan: package the open kernel part for Debian (GPLv2 kernel code, developed in the open), then a user-space layer (an experimental libcamera fork or add-on, not yet written). The non-free part would be the secret tuning.
- [28:30] Android-focused vendors give Linux little attention (the speaker says about 0.1 percent of revenue), so x86 vendors are likelier partners. Intel IPU6 is named as an example of such code.
- [34:30] Debian-side worry raised from the audience: open drivers may be much weaker than the closed ones, like running a GPU without its firmware.

## What OneMind should do with it
| Action | Verdict | Part of our OS | Why |
|---|---|---|---|
| Support USB (UVC) cameras only for now; mark built-in laptop cameras "not supported" in the hardware list | Take | Hardware matrix, docs | Honest and cheap; matches what Debian can do today |
| Use libcamera (Debian package) if a Pi 5 camera module is ever needed for a kiosk or field kit | Watch | arm64 images, Raspberry Pi 5 | Pi cameras use libcamera already (our note) |
| (our note) Keep any non-free camera tuning files in the non-free firmware list with licence tracking | Adapt | Licence tracking, firmware policy | The talk shows camera tuning blobs are a new non-free category |

## Debian packages, tools and commands named
- v4l2 / Video4Linux2, media controller
- libcamera, PipeWire, GStreamer
- qv4l2 (UNCERTAIN: transcript says "QB4L2"), libv4l2
- Mesa (as the model to copy)
- Intel IPU6 (hardware)

## One line from the talk
"Cameras are crap. Everything is software."
