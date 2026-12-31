---
pr: pending
branch: Zeus-Delacruz/stop-at-once
---
Shutting down and restarting no longer waits for the owner recovery screen (Ctrl+Alt+F3). It caught the request to stop but kept waiting for the Enter key, so systemd ended it by force after 90 seconds, every time. Now it stops at once, also in the middle of a recovery or at a password prompt, and it gives the terminal its normal typing back. How it works: the menu waits for a key and for the stop request at the same time, and whichever comes first wins.
