---
pr: pending
branch: Zeus-Delacruz/fix-1952-latitude-dashboard
---
A laptop box with its lid closed and a monitor plugged in now shows the dashboard and its setup code on that monitor: the screen session turns the closed built-in panel off (logind LidClosed, wlr-randr) and back on when the lid opens or the monitor goes (#1952).
