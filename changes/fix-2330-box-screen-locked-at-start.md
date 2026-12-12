---
pr: pending
branch: fix/2330-box-screen-locked-at-start
---
Security fix (#2330): the box's own screen now starts locked. Before, anyone at the Dell could use the top bar without signing in and open Files, a terminal, a full browser and the app launcher. The desktop session now shows the same lock as after idle (swaylock, opened with an owner's OneMind password) before the bar, the dashboard or any app starts; the key bindings and launchers open nothing until that lock is up; if the lock cannot be shown the session ends to the safe screen. The lock is lifted only while no account has a password yet, so first-owner setup on the screen still works.
