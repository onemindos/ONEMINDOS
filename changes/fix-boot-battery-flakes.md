---
pr: pending
branch: fix/boot-battery-flakes
---
Two timing flakes in the first-boot battery are fixed without changing what is demanded. F15's tty2 login typed the password the moment "Password:" appeared, but PAM prints that prompt before it turns echo off with a flush that discards pending input, so the password could vanish and login timed out; the harness now waits until echo is off (and types once more only if login said nothing for 15 s), and the trimmed serial log keeps the F15GOT line. NS1 read the network change record once right after the lease came back; it now polls it for up to 30 s for the same end state, and the host service's status no longer reports a change whose rollback deadline has passed as still pending just because Watch held the lock: it waits briefly for the lock and settles it.
