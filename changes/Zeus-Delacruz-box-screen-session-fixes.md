---
pr: pending
branch: Zeus-Delacruz/box-screen-session-fixes
---
Box screen fixes from the Latitude 5540 black screen of Dec 13, on top of the screen lock fixes. The start-up lock now shows its ring all the time, so a locked box looks like a lock screen instead of a dead black screen. Turning kiosk mode off and on now ends the old desktop session and starts the desktop again (locked, as after a reboot) instead of leaving the "could not start" screen. A new test checks that the desktop's own screen loop publishes the monitor list, so Settings knows the box's monitors.
