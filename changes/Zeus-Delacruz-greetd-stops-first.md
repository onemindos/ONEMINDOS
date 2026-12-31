---
pr: pending
branch: Zeus-Delacruz/greetd-stops-first
---
Shutting down and restarting a box with a screen no longer waits 90 seconds for greetd, Debian's sign-in program. At a shutdown the desktop ended first; greetd took that for a sign-out, began to start its waiting screen, and then no longer heard the request to stop. Now systemd asks greetd first, and greetd ends the desktop itself, at once. How it works: systemd stops things in the reverse of the order they start in, and one line for every session (`session-.scope.d/10-onemind-greetd-first.conf`) gives greetd and the desktop such an order.
