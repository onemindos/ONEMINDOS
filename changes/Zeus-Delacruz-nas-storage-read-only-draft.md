---
pr: pending
branch: Zeus-Delacruz/nas-storage-read-only-draft
---
Storage distinguishes sharing files from this box and connecting to another NAS. It shows reported capacity, disk redundancy and recovery status, and links to local file history and independent backups. The owner can see why an SMB or NFS connection is unavailable. Both clients stay disabled until the box can verify the named server. The read-only approval, privacy and connection status paths are covered with isolated fixtures.

The storage socket refuses a connection before reading its request body, and the gateway checks capability before opening a sealed sign-in. Waiting for a mount check or a reservation cannot carry a stale owner or connector decision into dispatch. If the box cannot read the mount table, Storage leaves the connection state unknown and keeps the location available for recovery.
