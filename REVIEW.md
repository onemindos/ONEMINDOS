Codex review: approve
Reviewed head `581f8856926855b5acf1787a582d549ed10b8be3`

## MUST FIX

None.

## SHOULD FIX

None.

## NITS

- `core/tests/test_backups.py:473` — The test name says “refusal” while the fake injects a failed job and the assertion checks `agent_failed`. “Failure” would describe the case more precisely.

## Round-one findings

- `core/onemind_core/backups/service.py:527` checks that backups are enabled and uses the agent's target count when the gateway ledger is empty. The agent counts configured targets without opening a repository (`internal/backup/agent.go:559`). An agent-only target still supports list, lookup, and in-place restore planning, as exercised at `core/tests/test_backups.py:454). The five snapshot regressions cover both empty cases, disabled backups, a failed probe, and a destination removal during listing.
- `core/onemind_core/routers/backups.py:281` gets the list and reason in one call. The OpenAPI response declares the optional header (`sdk/openapi/onemind-v1.json:23225)). MCP keeps the array and its reader check (`core/onemind_core/mcp/read_tools.py:138)). The PR description now covers both response shapes.
- `dashboard/src/pages/backups/Restore.tsx:30` and `cmd/onemind/cli/backup.go:100` give conditional destination advice. The dashboard reads through the generated `@onemind/sdk` client in `dashboard/src/pages/backups/shared.ts:21`. The CLI's JSON path still returns the gateway body.
- `changes/ma-sf-snapshots-empty.md:2` is the sole change fragment. It names PR 1311 and branch `ma/sf-snapshots-empty`. The PR text uses `Refs #1232` and `Refs #234`.

## Gate checks

- CORE-BACKUP-6 and CORE-BACKUP-8. Snapshot reads retain their authorization checks. Restore writes still require an owner and go through the approval queue and applicable passkey guards (`core/onemind_core/routers/backups.py:180`, `:202`, `:335` and `core/onemind_core/backups/service.py:663`). The agent-only regression checks that the request waits for approval and that the agent receives no restore job. First-run recovery-key handling is untouched. The header is a fixed string and the status payload stays inside the gateway.
- Existing test expectations were preserved. The diff adds coverage and updates the fake agent's target tracking. It adds no test skips, generated clients, secret material, private IPs, host paths, or edits under `docs/` or to `CHANGELOG.md`.
- `git log --format='%h %(trailers:key=Signed-off-by)' origin/release/next..HEAD` showed sign-offs for all three commits. The round-two Codex commit ends with the requested co-author trailer. The two earlier Managed Agent commits have DCO trailers.

## Verification

- Ran `gh pr checks 1311` first. GitHub initially showed pending checks. The PR head matched the local SHA.
- The sandbox denied the in-place write to `FETCH_HEAD`. A fetch in a scratch Git repository and the existing tracking ref both resolved `release/next` to `4c968ba488fab0522db238aa8f90fb35700012b8`. Reviewed `git diff origin/release/next...HEAD` and ran `git diff --check origin/release/next...HEAD` successfully.
- Linux worker via `om-remote`. The five snapshot regressions passed. The first serial Python run was stopped and replaced with the parallel run of `test_backups.py`, `test_fuzz_schema_alignment.py`, and `test_mcp_read_tools.py`, which finished with 82 passed and 3 skipped. The snapshot and restore selection of `test_route_authz.py` finished with 77 passed and 21 skipped.
- Reverted the agent target-count condition in the worker copy to reproduce the ledger-only guard. `test_agent_only_destination_keeps_snapshots_discoverable_and_restorable` failed at `core/tests/test_backups.py:462` because the response was HTTP 200 with an empty list. Restoring the production code made it pass.
- Reverted the router to derive the header from a second destination read in the worker copy. `test_snapshot_list_reason_matches_the_listing_when_a_destination_is_removed` failed at `core/tests/test_backups.py:495` because the response incorrectly included `OneMind-Reason`. Restoring the production code made it pass. Both files were restored byte for byte.
- Linux worker, Node 22.23.5. SDK generation passed. The Go test `TestBackupReadsAndRequestsWaitForAnOwner` passed. Dashboard Vitest reported 26 passed in three backup test files.
- Linux worker. `make -C sdk check-stale` passed, including OpenAPI lint and Go, TypeScript, and Python generation. `python3 -I scripts/changes.py check` passed for 547 fragments.
- Linux worker with `ONEMIND_REQUIRE_SYSTEMD_ANALYZE=1`. The repository unit suite ran 1,465 tests with one failure and four skips. The failure was `test/unit/test_reproducible_build.py:71` (`RootFsIdentity.test_two_runs_same_bytes`). The test and assembler are identical to the base. Three paired isolated reruns on the same worker with `mke2fs 1.47.0` passed on both the reviewed head and `release/next`. The original failure's cause remains unconfirmed.
- The final GitHub CI check showed 10 passing, 21 pending, and two skipped, with no failures reported at that point. [PR #1311 checks](https://github.com/onemindos/ONEMINDOS/pull/1311/checks)
- All tests, builds, and npm installs ran on Linux. The stock helper could not update its lock cache under the sandbox, so the worker runs used a temporary copy of `om-remote` with a writable lock cache and the Mac fallback disabled.
