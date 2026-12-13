---
pr: pending
branch: Zeus-Delacruz/2330-screen-lock-session
---
Box screen lock fixes (#2330, #2384, #2385), from the Latitude 5540 test of Dec 13. An owner's lock from anywhere now covers the open windows on the desktop. The display service never saw the desktop at all: its sandbox (ProtectHome=yes) hides /run/user, where the desktop's screen socket is. The sandbox stays as it is; the desktop session now runs its own screen loop, which handles the remote lock, the idle timer and the monitor list. A box nobody changed now locks after 10 minutes without input and before it sleeps, with the same lock as at start-up. A saved "lock after" setting also locks before sleep. After a sign-out the safe screen says "Signed out of the box's screen" instead of "The screen could not start". New desktop QEMU checks F81-F83.
