---
pr: pending
branch: feat/f01-shared-file-rename-undo
---
Prepare same-folder Shared file rename and Undo for people who already have write access. The gateway checks the selected file and current rights, and Debian refuses to overwrite either name. When the gateway cannot prove which file owns the history after an interrupted operation or manual return, it keeps the original versions on record without attaching them to a live file. The gateway registers the receipt table before checking the Files schema at startup.
