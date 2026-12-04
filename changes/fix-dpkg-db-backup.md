---
pr: pending
branch: fix/dpkg-db-backup
---
Image fix: Debian's nightly dpkg-db-backup service failed at midnight on the image (seen in the T5 battery serial logs). It copies the dpkg database to /var/backups, but the root is read-only and the database is part of the image, which an update swaps whole and RAUC keeps in the previous slot, so there is nothing to back up. The timer and service are now masked in os/rootfs/Containerfile, with a unit test that pins the mask.
