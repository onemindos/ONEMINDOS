---
pr: pending
branch: wo/101-new-box-never-stays-black
---
A box that nobody has set up yet always ends at its setup page, however slow its first start is. Before, two faults could stop it. The screen could turn black and stay black until a restart, because the signal that opens the start-up lock also killed the lock's password helper. And the start-up lock stayed when the hub needed more than three minutes for its first answer, with no password yet that could open it. Now the signal goes to the lock's own window only, the question to the hub is asked until it answers, and a lock that dies is replaced by a new one; after three in a row the session ends to the safe screen. A box with an owner stays locked until a password opens it, as before, also when its lock is killed.
