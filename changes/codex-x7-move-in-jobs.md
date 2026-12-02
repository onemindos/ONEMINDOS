---
pr: pending
branch: codex/x7-move-in-jobs
---
Move to OneMind (id move-in), box side. New /v1/move routes give each person one move job with three real numbers per kind: found at the source, verified on the box (stored and read back with a matching SHA-256), and in a verified backup (stored before a snapshot that later passed a restore check). Contacts and calendars come in from the phone (JSON items) or from a vCard or iCalendar export read on the box with the Python standard library; an entry that cannot come over is kept with its reason, and no time zone is ever guessed. Photos counts come from the existing digest-verified photo receipts. Clean-up at the source stays locked until every found item is in a verified backup, always in a trial box (with a banner), and nothing is ever deleted at the source. The backup verify event now names each snapshot that passed, which the backup cut uses.
