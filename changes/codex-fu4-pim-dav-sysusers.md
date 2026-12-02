---
pr: pending
branch: codex/fu4-pim-dav-sysusers
---
The calendar and contacts user (onemind-pim-dav, for Radicale) is now declared in sysusers.d and created by systemd-sysusers when the image is built, instead of with a fixed id 966 that a Debian package could already hold. First boot re-owns the calendar and contacts storage if a later image picked a different id, folder by folder with the top folder last so an interrupted pass finishes on the next boot (gate review of #1458).
