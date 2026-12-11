Codex review: changes
Reviewed head `03c62d7f70d50796008731790e984f4994649b3c` (PR #1321, round 2. Refs #1232 and #234.)

## MUST FIX

- **Use the live sign-in role for Files controls.** `dashboard/src/pages/Files.tsx:20` reads `useSignedIn().principal`, which `dashboard/src/session.tsx:84` leaves undefined in production. The shell resolves the role from `/v1/me` at `dashboard/src/shell/Shell.tsx:85`. In a live sign-in the new controls hide Shared trash from adults and owners, show Home trash to guests, and hide the owner's folder request, request review, and trash-empty actions. The role tests inject `knownPrincipal` at `dashboard/src/pages/Files.test.tsx:39`, so they bypass this path. Use the shell's resolved role, keep role-dependent controls hidden while it loads, and cover owner, adult, and guest with a session fixture that resolves its role through `me()`. A worker probe that removed the injected principal reproduced the adult and guest failures at `dashboard/src/pages/Files.test.tsx:253` and `dashboard/src/pages/Files.test.tsx:244`.

## SHOULD FIX

- `core/onemind_core/photos/service.py:303` checks global pending bytes and free space before inserting the upload row at line 309. Two concurrent upload creations can both pass the check before either row is visible. The append path at line 130 checks only the declared upload length before writing. As this PR expands Photos uploads to more household sessions, make the reservation atomic and test concurrent reservations against a fixed disk budget. This finding is from code inspection.

## NITS

- `docs/leap/core/PHOTOS.md:35` still documents owner and adult only. The PR correctly dropped its docs edit under this review's file constraint. Track the wording separately if the founder requests a docs correction.

## Round 1 verification

- `core/onemind_core/routers/sync.py:45` restores the owner scope for chunk leases, uploads and commits. Changes, versions and advisory locks use the Files scope. The runtime and OpenAPI declarations agree in `sdk/openapi/onemind-v1.json`. The scope parity test passed.
- `core/onemind_core/routers/files.py:295` retains owner-scoped trash-empty filing for normal sign-ins, deferring family filing until Files can use passkey-backed approval. `core/tests/test_family_files_photos.py:186` uses real sign-ins and real trashed files. It checks both family filing modes, Home restore, a family refusal against a real pending request, and an owner-approved purge. The legacy static-token policy retains its owner decision requirement.
- The Files dashboard structurally gates folder requests, request review and Shared trash by role. Live role resolution still blocks the earlier dashboard finding from being closed. The updated downloads route comment, WOPI and Photos policy comments, and fragment language match the implementation and fixtures.
- The diff has exactly one fragment at `changes/ma-sf-family-files.md:2` with the correct PR and branch. `docs/`, `CHANGELOG.md` and `docs/leap/STATUS.md` have no diff. The PR body and all four commits use `Refs` without a closing directive. All four commits have sign-offs. The two round 2 commits end with the specified Codex trailer. The two historical Managed Agent commits have their existing sign-offs and no Codex trailer.
- The merge at `619345eab` includes the fetched `release/next` head `4c968ba488fab0522db238aa8f90fb35700012b8`, including the earlier CLI and surface-parity fixes. The core Makefile forwards the existing pytest flags. The dashboard job caps parallel workers and still runs all cases with the existing test timeouts. I found no test skips or weakened assertions introduced by the diff. The WOPI test still denies token minting and checks the intended change in Files browsing.
- The new Files and Photos scopes are person-only. Files and Photos enforce root or owner identity in the services. Files approval and quarantine release retain their owner gates and approval guards. I found no new AI actuation path, recovery change, or committed secret. The dashboard diff adds no gateway transport or hand-written gateway types. The existing Files and Photos SDK calls and binary or streaming helpers are inherited.

## Checks and results

- Read `gh pr checks 1321` before testing. Rechecked at the end of the review. Fresh checks were queued or in progress, including the merge gate and dashboard. The fresh SQLite shard results were still unavailable. The reviewed SHA matched GitHub.
- `git fetch origin release/next`, `git diff origin/release/next...HEAD`, `git diff --check origin/release/next...HEAD`, and `git log --format='%h %(trailers:key=Signed-off-by)' origin/release/next..HEAD` completed successfully.
- Linux via `om-remote`: `pytest -q -n 4 tests/test_family_files_photos.py tests/test_route_scope_registration.py tests/test_files_wopi.py tests/test_sync_transfer.py tests/test_sync_locks.py tests/test_photos.py` returned **165 passed**.
- In a disposable worker copy, I restored the round 1 Sync router while keeping the round 2 tests. All three family chunk tests failed with HTTP 200 where they expected 403. I then restored the round 1 Files router independently. The teen trash-empty case failed with 202 where it expected 403. Both round 2 routers were restored and the four targeted tests returned **4 passed**.
- Linux with Node 22.23.5: TypeScript SDK generation and dashboard dependency install passed. Five focused Vitest files (Files, Photos, roles, registry and saved windows) returned **72 passed**. With only the Files test fixture changed to leave the principal unset, the four role cases returned **2 failed, 2 passed**. The adult lost Shared trash and the guest saw Trash. The fixture was restored after the probe.
- The worker helper needed a writable temporary slot directory and its Mac fallback disabled. One worker setup attempt hit a shared Git fetch lock and the retry completed. All test execution and mutation probes ran on Linux. This review ran the focused suites listed above.
