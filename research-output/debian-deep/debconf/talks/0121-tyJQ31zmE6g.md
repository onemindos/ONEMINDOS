<!-- SPDX-License-Identifier: Apache-2.0 -->
# Accessibility

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=tyJQ31zmE6g |
| Event and speaker | MiniDebConf Cambridge 2024 (from the archive link in the transcript header); speaker introduced as "Andy Kaye" (spelling UNCERTAIN, machine transcript) |
| Length | 34 min |
| Area | desk |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — useful reminder that a desktop and kiosk needs screen reader and keyboard support, and EU law is coming; few technical details |

## The answer first
This is a personal, non-technical talk about why accessibility matters in Debian. It gives OneMind a short checklist idea: the Wayland desktop and kiosk must work with a screen reader, keyboard only, zoom and high contrast. It also warns that EU rules reach products and hardware from 2025.

## What the talk says
- [03:25] The speaker is a long-time Debian contributor who lives with a disability. He says disability is not somebody else's problem, because anyone can be affected by accident, illness or a condition, and (at 18:30) all of us are ageing.
- [03:50] Several countries have disability equality laws. For software, the main yardstick is WCAG (web accessibility guidelines from the W3C). It is written for web pages but also used as guidance for programs with a graphical screen.
- [05:30] Companies fill in voluntary "accessibility conformance reports" to say how accessible a product is. UK and EU public bodies must meet WCAG. The speaker says the European Accessibility Act spreads this to many more products, hardware and phones, from next year (he spoke in 2024, so 2025).
- [08:50] WCAG's core test: can it be perceived (seen, heard), operated (keyboard only, one hand, no mouse), understood (clear language), and is it robust (zoom, dark mode, high contrast, reflow).
- [12:35] Debian has some accessibility software, but it is limited. He says MATE, Cinnamon and similar desktops tend to work better; newer GNOME and Wayland support is described as doubtful (his claim, not proven in the talk). Most good screen readers and test tools are commercial.
- [14:35] Speech voices (eSpeak, used by the installer) are old, and better voices are hard to get. Missing firmware once stopped the installer from making any sound on some laptops.
- [21:00] A demo of the GNOME accessibility menu: high contrast, zoom, and the Orca screen reader. Blind users may run speech at very high speed. The menu only appears after one feature is switched on in settings.
- [28:50] Advice from the Debian accessibility list: keep HTML headings in proper order (H1, H2, H3) and the layout semantically correct, so screen readers can follow it.
- [30:10] In questions: Debian wiki has accessibility pages; the installer offers about 160 languages but the screen reader cannot read all of them (for example Chinese); the installer may wrongly assume a braille keyboard when it finds serial devices, which has annoyed at least one user.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Add a basic accessibility test to the kiosk and desktop image: Orca installed, keyboard-only use, zoom, high contrast | Adapt | Wayland desktop, greetd, kiosk mode | Talk says Wayland support is shaky (his claim); we should check it ourselves |
| Keep headings and plain language correct in the box web UI and recovery-kit text | Take | Capability gateway UI, recovery kit | Cheap, helps everyone, matches WCAG ideas |
| Track the EU Accessibility Act date if we ever sell boxes in the EU (our note: confirm exact scope and dates with a lawyer) | Watch | Release and licensing | Talk says hardware and products are covered |
| Do not copy the installer-speech work; our installer is our own signed image | Not for us | Installer image | No concrete method given |

## Debian packages, tools and commands named
- orca (screen reader)
- espeak (voices; UNCERTAIN exact package name, may be espeak-ng)
- debian-installer speech mode
- GNOME accessibility menu
- MATE, Cinnamon, LXDE desktops
- WCAG, VPAT (voluntary product accessibility template)

## One line from the talk
"It's a fix for one person, but it fixes it for everybody."
