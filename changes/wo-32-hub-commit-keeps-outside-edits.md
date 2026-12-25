---
pr: pending
branch: wo/32-hub-commit-keeps-outside-edits
---
Saving through sync never steps on an edit made another way (#699, #700). If somebody saves the same file in the Files app, over WebDAV, in the office editor or in a shared folder while the box is putting a synced file together, the box now answers 412 and their save stays. A save that lands in the last instant goes to the Trash, where it can be restored. A new synced file can no longer replace a file that appeared under its name. The box judges the old content by its bytes, so a program that keeps a file's size and time is noticed too, and the change list shows that save. A commit may name the content it replaces with the new optional `base_hash`. All parts of the gateway that write into Files now share one lock, and whole files are read before it is taken, so nobody waits for a large file. A synced delete reads the file once, before the lock, and writes the Trash entry right after the move.
