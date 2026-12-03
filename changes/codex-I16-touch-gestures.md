---
pr: pending
branch: codex/I16-touch-gestures
---
Touch gestures and a keyboard for the cage kiosk. One gesture table (gestures.ts, like the keymap) maps three edge swipes to Launchpad, Approvals and Spaces; the dashboard reads them with Pointer Events on thin edge strips that exist on touch screens only. On the labwc desktop, lisgd (Debian, MIT) reads the touchscreen through a udev rule that names and opens that one node only, and runs onemind-desktop open for each swipe; a test keeps the two tables in step. The cage kiosk gets an in-dashboard on-screen keyboard (wvkbd needs a layer-shell that cage lacks) that appears under a focused text field on the kiosk touchscreen. A gesture only opens a screen and never approves.
