---
pr: pending
branch: Zeus-Delacruz/older-lock-request-unreadable
---
After an update from an older version, the right password at the start lock keeps the desktop session. The older version left its last lock request in a file that only the gateway's account may read. The screen program now recognizes that file by its mode and size and treats it as the old request it is: it still gets its lock if nobody has signed in since. A damaged request, a new request that cannot be read and any other read error end the session as before.
