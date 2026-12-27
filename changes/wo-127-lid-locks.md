---
pr: pending
branch: wo/127-lid-locks
---
Closing the laptop lid with no external screen locks the desktop before dimming the panel, even when idle locking is disabled. Reopening brings back the native lock. With an external screen, only the laptop panel goes dark. If a desktop session has aged, its work stays open while the lock starts. A locked page’s own reads no longer pause legitimate sign-in and STOP (#2585).
