Codex review: changes
Reviewed head: 8d62c9a9a452e6f4c5163919ceb8e069cb35be5a

## MUST FIX

- `core/onemind_core/boxbundle/config_export.py:37` — Export validates the entire recovery layer before projecting the fields for `settings.yaml`. A backup destination can therefore block the export even though its details never appear in the file. I reproduced this with a 501-character S3 prefix. The destination validator accepts it (`core/onemind_core/routers/backups.py:138`), but the bundle schema caps it at 500 (`sdk/schema/onemind.box-bundle.schema.json:89`). The exporter raises `BundleRefused`, which the route turns into a 409. Read and validate the settings that this export actually uses, preserve recovery-bundle validation, and add a regression test on the owner route.

## SHOULD FIX

- `core/onemind_core/boxbundle/manifest.py:36` — The earlier passkey finding remains open. The manifest says passkeys and other sign-in keys are excluded while its reason says their public records can return. Name the private material in the exclusion and update the assertion at `core/tests/test_boxbundle.py:115`. This brings the manifest into line with founder decision #1287. The revised phase-1 test description at `docs/architecture/BOX-EXPORT-IMPORT.md:289` also overstates the round trip. The test restores box settings and update policy while leaving destinations and content tier for the owner.
- `core/onemind_core/routers/onboarding.py:154` — The earlier audit finding remains open. Record a successful cleartext export with the actor, timestamp, schema ID and SHA-256 digest, and assert the event in the route test. Keep the YAML out of the audit. The shared owner dependency also labels denied export attempts as `onboarding.settings` at line 126.
- `core/tests/test_boxbundle.py:274` — The prior request for a schema-wide test remains open. The destination fixture catches regressions in composition and marker precedence. Add the real-schema checks for conflicting classifications and unclassified ancestors, and verify with sentinel values that all secret and write-only fields are excluded.
- `core/onemind_core/routers/onboarding.py:151` — The earlier router finding remains open. Put the config-as-code endpoint in a config or box-bundle router so the export, diff and apply surface can share route ownership.
- `core/Makefile:29` and `test/unit/test_local_runner_policy.py:383` — Move the SQLite execution and runner synchronization changes through the CI fix for #234. These changes are unrelated to the settings export and recovery design, and the repo asks for one issue per PR. The runner test still checks completion of the switch and retains its assertions.

## NITS

- `cmd/onemind/cli/config_export.go:45` — The CLI still accepts any nonempty YAML. Check the version before replacing an existing settings file.
- `core/onemind_core/routers/onboarding.py:159` — The 409 response still has no focused test. The reproduction above confirms that bundle validation can reach it. Exercise the remaining refusal path after decoupling the projections.
- `docs/architecture/BOX-EXPORT-IMPORT.md:186` — The table now assigns copy cadence to `schedules.yaml`. The earlier note about which destination metadata belongs there is still open.
- Commit `119e8ae37` contains a literal `\n` between issue refs and orders the trailers with sign-off last. All five commits have DCO sign-offs. Preserve pushed history.

## What I ran

- `gh pr checks 1324` and the merge-gate job log. The gate failed after reporting six workflows as cancelled at its poll. At my last check, unit, lint, DCO, changes, hygiene, dashboard, generated code, and SDKs/CLI/bridge passed. The SQLite shards, standalone Go job and image job were still pending. The gate log names cancellations rather than a failing assertion.
- `git fetch origin claude/box-export-import` was denied access to `FETCH_HEAD`. I verified with `git ls-remote` that the local tracking base matched GitHub at `ab58057cbd3576d1cc5aa93a53c15cbd8e1f2eb1`, and used it for the three-dot diff and trailer log. `git diff --check` passed. One change fragment was added. The PR body uses `Refs`. The diff adds no dashboard caller, gateway write, agent surface or restore endpoint, and I found no weakened or newly skipped test.
- `om-remote` hit permission errors in its runner-slot cache before the worker test started. I stopped that attempt and used the existing Python environment for focused local checks. `test_boxbundle.py` passed 26 tests. The live-settings route test passed. The `test_route_authz.py -k 'config/export'` selection passed 11 cases with 3 existing principal-kind skips.
- Temporarily reverted each guard in memory in separate test processes. Removing composed-schema refusal failed at `core/tests/test_boxbundle.py:292` because destination labels were emitted. Removing secret and write-only precedence failed at line 297 because config and IDs appeared in the projection. The original test passed and the checkout was untouched.
- A temporary SQLite fixture confirmed that a prefix accepted by the destination validator caused export to raise `BundleRefused` at `backups/destinations/2/config/prefix` once the valid destination was stored. Tracked files were untouched.
