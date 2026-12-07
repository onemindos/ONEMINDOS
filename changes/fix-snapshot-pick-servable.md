---
pr: pending
branch: fix/snapshot-pick-servable
---
The security build no longer picks a Debian snapshot that is listed but not fully served yet. The picker now checks that the snapshot answers with each suite's signed index and package list, for both archives, and walks back to the newest one that does. On 2026-12-07 three fresh debian-security imports were half-served, the newest was picked, and every image build of the second real release run failed in apt with 404.
