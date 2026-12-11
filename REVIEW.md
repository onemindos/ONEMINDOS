Codex review: changes
Head 0f2821892cebe81076e3207a069b97754bf8e947

## MUST FIX

1. **Make first kit issuance work after passkey enrollment.** `core/onemind_core/backups/copies.py:72` requires a confirmed kit. With an active passkey, the issue route files an action and returns 401 `step_up_required`. The normal approval route can execute the action, but the only call to `take_one_time` is in the issue shortcut, and the same-key retry returns 409 before reaching it. The positive copy regression issues the kit before enrolling the passkey. Provide an owner-bound one-time issuance path that preserves step-up, or land the dependency on this PR's base, and test enrollment before first issuance. `core/onemind_core/routers/backups.py:407`, `core/onemind_core/backups/service.py:1065`, `core/tests/test_sovereign_copies.py:107`. [Tracked kit work](https://github.com/onemindos/ONEMINDOS/pull/1191)
2. **Enforce no-follow access for NAS completion records and bundles.** The restic adapter confines repository I/O, but the copy store still uses `os.OpenRoot(mount)` followed by `MkdirAll` and `OpenRoot` on NAS-controlled path components. A Linux fixture confirmed that the agent reads a record from a sibling directory through an in-mount `copies` symlink. The separate `Lstat` and blocking `Open` also leave a race if the leaf changes to a FIFO while the backup lock is held. Open each component relative to a pinned directory descriptor with no-follow, and open the leaf nonblocking and verify its type on that descriptor. Test that a linked or special-file candidate is rejected and an older valid copy remains discoverable. `internal/backup/copy_store.go:70`, `internal/backup/copy_store.go:164`, `internal/backup/copy_store.go:183`, `internal/backup/copy.go:62`, `internal/backup/nas_restic_unix.go:176`. [Builder briefing, rule 7](docs/leap/BUILDER-BRIEFING.md#before-you-open-the-pr-the-checklist)

## SHOULD FIX

- **Return the recorded copy action when the destination is removed.** `core/onemind_core/backups/copies.py:69` checks the current destination and kit before the replay lookup at line 81. Resolve a same-owner replay against the recorded request first, then apply destination and kit prerequisites to new actions. Preserve the conflict for a key reused for a different request. [API idempotency contract](docs/leap/dev/API.md#73-idempotency)

## NITS

None.

## Earlier findings checked

This covers the CORE-BACKUP-4 destination and CORE-BACKUP-6 recovery gates. GitHub still serves the exact round-two head. The two MUST FIX items and the SHOULD FIX item from round two remain open.

- The publication and discovery integrity checks clear the restic cache configuration and select `--no-cache`. The integration test warms the cache, damages destination metadata, and checks both operations. `internal/backup/copy.go:90`, `internal/backup/restic.go:151`, `internal/backup/copy_integration_test.go:185`.
- Root-run restic accesses the NAS repository through a private Unix socket and descriptor-relative no-follow operations. The repository key-directory test covers that path. The completion and bundle store is the separate path described above. `internal/backup/restic.go:242`, `internal/backup/nas_restic_unix.go:26`, `internal/backup/copy_integration_test.go:249`.
- Sovereign S3 endpoints are validated as HTTPS origins before an approval is filed. The regression checks queue, audit and response redaction. `core/onemind_core/routers/backups.py:174`, `core/tests/test_sovereign_copies.py:176`.
- An owner with an already-confirmed kit can add a target, use passkey step-up to approve publication, and attach the key to the new repository. First issuance is the separate blocker above. `internal/backup/copy.go:111`, `core/tests/test_sovereign_copies.py:107`.
- Replay across an intervening successful backup preserves the original action and snapshot IDs. `core/onemind_core/backups/copies.py:81`, `core/tests/test_sovereign_copies.py:151`.
- `SovereignCopyBody` leaves the migration API's `CopyBody` component intact. `core/onemind_core/routers/backups.py:128`, `core/tests/test_sovereign_copies.py:201`.
- NAS listing defers a candidate-local access error to the record read and propagates destination-wide listing errors. `internal/backup/copy_store.go:96`, `internal/backup/copy_store_linux_test.go:17`.
- The Linux pseudo-terminal test verifies both credential prompts disable echo while reading and restore it afterward. `cmd/onemind/cli/backup_copy.go:116`, `cmd/onemind/cli/backup_copy_linux_test.go:17`.

## What I ran

- Read `CLAUDE.md`, the builder briefing, D-027–D-029, the box export design and both earlier reviews. The sandbox denied `git fetch origin claude/config-as-code` at `.git/FETCH_HEAD`. `git ls-remote` and GitHub PR metadata matched the local base `5d570c57e7d38de161b2af0697d0c3ec4e5cf85e` and the reviewed head. Reviewed `git diff origin/claude/config-as-code...HEAD` and passed `git diff --check`.
- All four commits have `Signed-off-by` and end with the requested Codex co-author trailer. The PR uses `Refs #1287` and `Refs #234` and adds one change fragment. The diff preserves existing test assertions and skip rules and makes no dashboard, docs or changelog changes. The PR lists dashboard UI under **Not done**. The owner-only copy route files a sensitive action, the signed agent publication job requires an action ID, and the discovery job uses read-only repository checks. The recovery key stays out of actions and audit events, as the gateway regression verifies.
- Ran `gh pr checks 1328` before worker tests and again at the end. Merge-gate passed. Changes, DCO, hygiene, lint and unit were pending. Twenty-eight jobs were skipped by GitHub, including Go, core and SDK.
- All tests ran through `om-remote` on a Linux worker with Go 1.26.0, Node 22.23.5 and Python 3.12.3. The stock helper's cache was outside the writable sandbox, so I used a temporary copy of the helper with a writable cache and Mac fallback disabled. Worker source copies came from `git archive HEAD`.
- `make -C sdk check-stale`, `go test -race -count=1 ./internal/backup ./cmd/onemind/cli ./cmd/onemindd` and `go vet ./internal/backup ./cmd/onemind/cli ./cmd/onemindd` all passed.
- `ONEMIND_REQUIRE_SYSTEMD_ANALYZE=1 python3 -I -m unittest discover -s test/unit` passed. The Python 3.12 venv runs for `test_firstboot.py`, `test_rescue_install.py` and `test_starting.py` passed with 63, 13 and 10 tests run respectively, including one skip in firstboot.
- `bash internal/backup/testdata/sovereign-integration.sh` passed against checksum-verified restic 0.19.1, including the NAS-path fixture, both warm-cache checks and the isolated MinIO target. Physical NAS and shipping-image coverage remain unverified.
- Focused gateway pytest passed 91 tests across sovereign copies, backups, box bundles and onboarding. The two new routes' authorization rows and the focused policy inventory checks reported 26 passed and 6 skipped.
- Temporary worker diagnostics confirmed the kit issue returned 401 with a passkey enrolled. Normal approval with a valid assertion returned 200 and succeeded, and retrying issuance returned 409. No step returned the one-time kit. A separate request returned 202 initially and 404 on identical replay after owner-approved destination removal. The NAS diagnostic read a fixture completion record through an in-mount symlink.
- In the worker copy, removing S3 origin validation made its regression receive 202 where it expected 422. Independently removing the existing-action lookup made the newer-backup replay regression receive 409 where it expected 202. The first verification attempt stopped because the worker lacked `rg`. The rerun checked both failure messages with `grep`, restored and byte-compared the two source files, then passed all seven sovereign-copy tests.
- The local checkout has a single new file, `REVIEW.md`. Tracked and staged diffs are empty.
