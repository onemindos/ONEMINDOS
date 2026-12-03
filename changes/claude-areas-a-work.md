---
pr: pending
branch: claude/areas-a-work
---
Tasks can now be deleted from the Work page (Delete, with a question first) and from the command line, and edited from the command line. Both send the task's revision in If-Match, so a task changed meanwhile is refused and reloaded rather than overwritten. The command line gets `onemind work edit` and `onemind work delete`, and the Go SDK gets UpdateTask and DeleteTask. Project management already landed with the Projects app, so this change carries only the task edit and delete.
