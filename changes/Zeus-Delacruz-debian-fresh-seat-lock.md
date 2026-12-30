---
pr: pending
branch: Zeus-Delacruz/debian-fresh-seat-lock
---
After the first owner saves the recovery kit, the box returns to the native sign-in screen. Setup browser sessions on the desktop stop there. The owner's native sign-in starts a regular desktop session. Signing out also closes the file manager when Debian started it as a user service outside OneMind's application group.

If Flatpak documents could still open on the old desktop, completing sign-out requires the existing screen recovery to verify that the previous screen session has drained.

When setup finishes after a restart, or an owner locks the screen, the desktop asks for its lock until the lock is up. The password typed at the lock answers that request. After a restart or an update, one correct password at the lock also answers a request from before it. A power loss no longer leaves an empty lock request, and an accepted password at the lock removes a damaged one. If no lock comes up in time, the desktop session ends and the safe sign-in screen shows. When the sign-in program dies while the screen is locked, a new one comes up and the session stays.
