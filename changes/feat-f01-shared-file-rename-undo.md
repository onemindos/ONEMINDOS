---
pr: pending
branch: feat/f01-shared-file-rename-undo
---
Prepare same-folder Shared file rename and Undo for people who already have write access. The gateway checks the selected file and current rights, and Debian refuses to overwrite either name. Interrupted operations keep uncertain version history detached while the gateway waits for a consistent view of the file. The gateway registers the receipt table before checking the Files schema at startup.
