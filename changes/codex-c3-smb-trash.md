---
pr: pending
branch: codex/c3-smb-trash
---
Home shares keep SMB file deletions in a private per-space recycle repository, including repeat deletions of the same name. The gateway syncs both directories before recording a Files trash move.
