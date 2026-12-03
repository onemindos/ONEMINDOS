---
pr: pending
branch: ma/n11-app-move
status_rows:
  - CORE-FABRIC-5 | in-review | Market 3.0 task 11, app.move between machines (gateway side)
---
Market 3.0 task 11: `app.move` (POST /v1/actions, params `{app_id, to_node_id}`, risk sensitive = L2, owner approval, never an agent or a rule). Once approved, a state machine (core/onemind_core/backups/move.py) backs the app up on the machine it runs on, restores it on the target, compares the data checksum from both sides, then switches (health-gated) and only then records the new machine. A checksum mismatch or any failed step leaves the app where it was: the target copy is removed and a failed switch is reverted; a revert that itself fails is reported as outcome_unknown. The old copy is kept 7 days (table backups_app_moves, swept by the backup schedule loop) and then removed. Not done, UNVERIFIED: the machine side (the restore job, the data checksum and the switch on a worker) has no implementation yet, so until something sets `BackupService.moves.ports` the request answers 503 move_unavailable instead of pretending. The real two-machine drill is UNVERIFIED (hardware later). No dashboard or CLI screen yet; the action is reachable through POST /v1/actions.
