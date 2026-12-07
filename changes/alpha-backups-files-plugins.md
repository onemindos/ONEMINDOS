---
pr: pending
branch: alpha/backups-files-plugins
---
Four screens that had an API and no way for a person to use it. Backups gets "Attach your kit to new destinations" (type the printed key back so a destination added after the kit is covered; the key is sent once and forgotten) and the Box bundle card (preview what a bundle holds, export with the kit key and download the approved file once, look inside a bundle and ask to import the parts you choose; every change waits in Approvals). Files shows how many backup destinations hold the current version of each file: the box now sends each entry's change time (ctime, which nobody can set back, unlike mtime) and the page compares it with when each destination's newest Files run started. Plugins gets Roll back, the same reviewed app.rollback request apps already use. Removes the backups.kit.attach and Box bundle parity exemptions.
