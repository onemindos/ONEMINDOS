---
pr: pending
branch: wo/16-photos-backup-levels
---
Photos can now tell when a photo is in a backup, and when it is in a backup that passed a restore check. Until now every photo stayed "on the box" however many backups ran and passed, because Photos waited for a message the backup service never sends and for a backup unit named photos that no box has. Photos now looks up the finished run in the backup service's own records, which already say which folders each backup copied, so it is right on a box from the image, where the photo folder is copied inside the system unit, and in development, where nothing copies it. A photo that arrives after the backup started waits for the next one, and a failed run, an incomplete copy or a failed check changes nothing. Boxes that already have backups show the new level after their next hourly backup.
