<!-- SPDX-License-Identifier: Apache-2.0 -->
# Freedom Embedded: Devices that Respect Users and Communities

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=NwRwLgtTJ4Y |
| Event and speaker | DebConf17 (named in the archive link of the transcript header); given by Molly de Blanc of the Free Software Foundation, standing in for the FSF executive director, who wrote the talk |
| Length | 42 min |
| Area | hw |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 1 — a values and certification talk, not a technical one; only the firmware and labelling points touch our hardware choices |

## The answer first
This is an advocacy talk from the Free Software Foundation about devices that run only free software and the "Respect Your Freedom" (RYF) label. It gives OneMind little to build. The useful part is a clear picture of what a strict "fully free device" means, which tells us where our non-free firmware and licence tracking sit.

## What the talk says
- [02:13] Goal of the FSF and GNU: everyone should be able to do everything they need on a computer using only free software. The talk is about user freedom, not about embedded systems.
- [03:13] The four freedoms: run the program for any purpose, study and change it, share copies, share your changes. A licence that bans some users or commercial use is not free.
- [06:37] Many devices hide proprietary parts. Android is free at its core but usually ships with a proprietary store. Examples given: remote deletion of purchased e-books, and a TV maker that reported what people watched together with their network address.
- [10:52] Causes listed: key software is proprietary, devices are locked and give no install information, users cannot control network access or updates pushed to them.
- [13:03] Remedies: basic computer literacy, getting people to care, clear labels (such as "DRM free"), building tools that meet real demand, and growing the movement.
- [20:03] RYF rules: 100 percent free software on the device, with an exception for small secondary processors such as disk firmware (certified makers are expected to adopt free versions within a reasonable time); users can install modified software; installation guidance; no spying or back doors; free documentation; no misleading endorsements.
- [23:00] Certified examples: a 3D printer (first product), refurbished ThinkPad laptops, a wireless router. Libreboot (free boot firmware) is credited as arising from the wish to meet these rules.
- [19:33] The speaker names a hardware database site (h-node) as a separate, helpful project from the RYF label.
- [29:33] Obstacles: government requirements (FCC and others) that lock hardware down, missing free GPU firmware, chipsets that free distributions do not support, and processor management engines.
- [29:43] Example given: installing Debian and then finding the wireless card does not work.
- [15:18] It is hard to tell which software and licences are inside a device. A router label offering source code at cost for three years is called unhelpful; a car maker shipping a book of all licences is praised.
- [30:32] The FSF had 11 applicant companies waiting for review, and the review team was two people ([35:10]). Submissions must include the full corresponding source code and special boot instructions ([38:00]).

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| State plainly which firmware blobs each image carries and why (our note: Debian 13 keeps non-free-firmware in its own archive area) | Adapt | Non-free firmware, licence tracking, SBOM | The talk shows buyers care; a visible list builds trust |
| Show a "what runs on this box" label (software, licences, firmware) in the box UI or docs | Watch | Recovery kit docs, Market kits | Clear labels were the talk's main practical idea |
| Chase RYF certification | Not for us | Hardware choices | (our note) Our x86 PCs, Raspberry Pi and Jetson need non-free firmware, so certification is out of reach |

## Debian packages, tools and commands named
- Debian Free Software Guidelines (DFSG), Open Source Definition, GPL, GNU documentation licence
- Libreboot (free boot firmware), h-node.org (hardware compatibility database)
- Android, Management Engine (Intel, with an AMD equivalent), GPU firmware
- no Debian package or command is named in the talk

## One line from the talk
"It is not about embedded systems."
