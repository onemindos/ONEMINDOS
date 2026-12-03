---
pr: pending
branch: codex/issue-1117-downgrade-data
---
A downgrade can no longer strand a box whose data disk is btrfs or LUKS2 (#1117). Every update bundle now says which data disk format it reads, and the running system's RAUC pre-install handler refuses, before writing anything, a bundle that could not read this box's disk, with a plain message (a bundle from before this change counts as ext4-only, so it is refused on a btrfs or LUKS2 box and still allowed on an older ext4 box). The data check writes a format marker on the data disk on every good boot (raised, never lowered). A version that finds a newer format than it knows never writes to the disk: it remounts it read-only and enters recovery mode with the reason data-too-new, whose page says the data is intact and how to go back to the newer version; recovery mode does not reset that slot's try counter, so the box returns to the other slot by itself, and the health gate never re-offers a version older than the disk.
