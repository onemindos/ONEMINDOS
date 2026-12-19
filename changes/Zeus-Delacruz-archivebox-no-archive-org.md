---
pr: pending
branch: Zeus-Delacruz/archivebox-no-archive-org
---
ArchiveBox no longer sends the links you archive to the Internet Archive. Upstream turns that on by default (ARCHIVEDOTORG_ENABLED is true in the plugin set v0.9.77 pins), which would publish every archived URL, secret tokens included, on archive.org. The package now sets it to False, the README says why, and a Supply Depot test keeps it off. Found in an unpushed lane-6 draft of #374 that never landed.
