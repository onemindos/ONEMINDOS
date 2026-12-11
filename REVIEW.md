Codex review: approve
Reviewed head `9610d1afd72643c252c9c18020321b8aed26c00d` for PR #1331, round 1. Base `release/next` at `4c968ba488fab0522db238aa8f90fb35700012b8`. Refs #234 (Landing 2, BD-04).

## MUST FIX

None.

## SHOULD FIX

None.

## NITS

None.

## Verification

- The legacy `INTEGER` columns rejected backup sizes above 2 GiB. `core/onemind_core/backups/store.py:24` registers a startup migration that widens both PostgreSQL counters. `core/onemind_core/store.py:123` creates missing tables first, and `core/onemind_core/store.py:145` commits the column changes with the version bump. The migration preserves the documented pre-upgrade database restore procedure for downgrades.
- The diff is limited to persistence, a new regression test, and the single branch fragment at `changes/claude-pg-backup-bigint-migration.md:1`. Owner approval, auth, recovery key handling, and dashboard SDK use retain their existing paths. The SQL identifiers come from fixed literals. Existing tests were preserved. GitHub listed no earlier reviews or review comments.
- `git fetch origin release/next`, the three-dot diff, and `git diff --check` passed. Local HEAD matched GitHub. Both commits have `Signed-off-by` and end with the required Codex co-author trailer. The PR body uses `Refs #234`.
- `gh pr checks 1331` ran before tests and was checked again at the end. Six checks were queued and 19 were skipped, including the core jobs gated on draft status. [GitHub checks](https://github.com/onemindos/ONEMINDOS/pull/1331/checks)
- On Linux via `om-remote`, pytest ran `test_backup_migrations.py`, `test_backups.py`, `test_backup_builtin_units.py`, and `test_plumbing.py`. PostgreSQL 17.12 with NATS had **83 passed, 7 existing skips**. SQLite had **89 passed, 1 existing skip**. A temporary copy of the helper used a writable cache after the installed helper hit a sandbox restriction. All tests ran on the worker.
- I omitted each widening separately on the worker. Omitting `bytes_added` failed both layouts at `core/tests/test_backup_migrations.py:61`. Omitting `size_bytes` failed the early `release/next` layout at `core/tests/test_backup_migrations.py:62`, with the `main` layout passing. Both failures were PostgreSQL `integer out of range` for 5,368,709,121 bytes. After restoring and byte-checking the source, both PostgreSQL cases passed.
- The repo-wide Linux unit run (`ONEMIND_REQUIRE_SYSTEMD_ANALYZE=1 core/.venv/bin/python -I -m unittest discover -s test/unit`) ran **1,465 tests with 1 failure and 4 skips**. The runner-policy assertion at `test/unit/test_local_runner_policy.py:432` also failed on unchanged `release/next`. Isolated repeats gave **12/12 passing on the PR** and **11/12 passing on the base**. The test can terminate the runner after observing the `gh` call and before the corresponding log line is printed. The test and runner kit match the base byte for byte.
