---
pr: pending
branch: codex/fr3-rollback-schema
---
Final review 2 (C-02): an update that upgraded the gateway's database and then rolled back no longer leaves the box without a gateway. Before it runs any schema upgrade step, the gateway keeps a local copy of its SQLite database under schema-backups/ next to it (no backup destination needed; the newest three are kept). When an older gateway later finds a schema newer than it knows, it restores the newest copy it can run on, keeps the newer database as newer-*.db and writes gateway.schema_restored to the audit log. Changes made after the upgrade are undone by that restore and stay in the kept file. Without a usable copy, or on PostgreSQL, it still refuses to start and leaves the database alone.
