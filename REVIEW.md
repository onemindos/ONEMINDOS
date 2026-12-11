Codex review: approve
Reviewed head `8e8b75a20768d905bef6f340966cd68061d0f04a` against `b84496e0040be9ff9f286b09b308abf79d4fb772` for PR #1306, round 2. Refs #1268. Scope covers the TAK Market app follow-up (W8-R8 and D-027–D-029).

## MUST FIX

None.

## SHOULD FIX

None.

## NITS

- `apps/tak-server/README.md:67`, `sdk/tools/tests/test_tak_server_app.py:29` — The PR description still reports the first-round Perl guard, eight tests, and an unverified upstream template. Update it to reflect the Python XML guard and the round-two verification, and add `Refs #1268` alongside the existing references. [PR description](https://github.com/onemindos/ONEMINDOS/pull/1306)
- `sdk/tools/tests/test_tak_server_app.py:170` — The entrypoint check only looks for the guard’s filename. The existing startup fixture could also assert that an unsafe saved XML file stops the entrypoint before it invokes Java. I confirmed that behavior independently on the worker.

## Round-one findings and earlier items

- **Startup guard.** `apps/tak-server/build/onemind-tak-check-config.sh:18` now parses namespaced XML and refuses unreadable or malformed XML, unexpected root or network sections, and DTDs. The listener checks at line 34 cover inputs, data feeds, and connectors using parsed attributes and TAK’s default connector TLS setting. `apps/tak-server/build/onemind-tak-start.sh:69` runs the check before schema upgrade on every start. [Pinned TAK schema](https://github.com/TAK-Product-Center/Server/blob/5187abd46d827d37cfc5708805eced197a837e49/src/takserver-common/src/main/xsd/CoreConfig.xsd#L43-L74)
- **Password persistence.** `apps/tak-server/build/onemind-tak-start.sh:56` writes the database password during initial configuration. The behavioral test at `sdk/tools/tests/test_tak_server_app.py:110` verifies that a second start with a different secret keeps the first value. `apps/tak-server/README.md:99` documents both rotation limits.
- **Required tools.** `apps/tak-server/build/Dockerfile:48` installs Python 3 in the runtime stage and line 59 installs the guard. CI supplies Python at `.github/workflows/ci-apps.yml:112`. The guard tests run without a skip decorator, and the missing-parser case checks for refusal.
- **PostGIS and README duplication.** `apps/tak-server/README.md:104` describes the `gosu` blocker once and assigns the rebuild or repin to the image-build PR. This stack retains the existing PostGIS pin at `apps/tak-server/manifests/deployment.yaml:49` and the blocked tier at `apps/tak-server/onemind.app.yaml:38`.
- **Disk requirement.** `apps/tak-server/onemind.app.yaml:43` declares `storageFreeGb: 40`, checked at `sdk/tools/tests/test_tak_server_app.py:166`.
- **Approval, auth, recovery, and SDK.** The patch adds no gateway or dashboard code. Owner approval and blocked-tier refusal continue through `core/onemind_core/actions.py:1035` and `core/onemind_core/actions.py:1106`. Secret configuration goes through the owner queue at `core/onemind_core/actions.py:746`. The app keeps its Secret references and cold-backup policy. The diff introduces no AI actuation path, authentication or recovery change, or dashboard gateway call.

## Checks and results

- **GitHub CI.** Ran `gh pr checks 1306` before tests and checked again after worker validation. At the last check, image smoke was running, 22 checks were queued (including app validation and merge gate), and data encryption was skipped by workflow scope. The previous head’s TAK gate job passed in claim mode, which permits the declared blocked tier. [Round-two app CI](https://github.com/onemindos/ONEMINDOS/actions/runs/46114710202) · [Round-two merge gate](https://github.com/onemindos/ONEMINDOS/actions/runs/46114710219) · [Round-one TAK gate](https://github.com/onemindos/ONEMINDOS/actions/runs/45982594603/job/140450213925)
- **TAK tests and scratch reverts.** On Linux via `om-remote`, `python3 -I sdk/tools/tests/test_tak_server_app.py -v` passed all 13 tests with zero skips before and after the reverts. Restoring the round-one regex guard made all five XML-format subcases and all seven validation-error subcases fail because the guard returned success. Restoring the base branch’s unconditional password refresh, while keeping the current guard, made the restart test fail because it read the second password. Each scratch file was restored.
- **Startup smoke.** ShellCheck 0.9.0 passed for both shell scripts. The guard accepted the pinned upstream Docker template, and the scratch entrypoint retained its first password across restart with that template. A separate scratch run confirmed the entrypoint refused a plaintext connector before calling Java. These checks used a stub at the Java schema-upgrade boundary. Building and booting the actual TAK container remains part of the image-build follow-up. [Pinned upstream Docker template](https://github.com/TAK-Product-Center/Server/blob/5187abd46d827d37cfc5708805eced197a837e49/src/takserver-core/example/CoreConfig.example.docker.xml)
- **App tooling.** On the Linux worker with Node 22, the SDK tooling suite ran 363 tests with zero failures and two existing ClamAV skips because the worker lacked `clamscan`. App validation passed 79 manifests. Generated README and shared-base checks passed. The gateway refusal harness passed both cases with one Starlette deprecation warning. `scripts/changes.py check` passed 527 fragments. Gitleaks scanned both PR commits and found no leaks.
- **Diff and commit policy.** The default fetch hit a sandbox restriction on `FETCH_HEAD`. Retrying with `--no-write-fetch-head --no-auto-maintenance --no-tags` succeeded, and the local refs matched GitHub. Reviewed `git diff origin/claude/market-tak-server...HEAD` and verified `git diff --check` passed. Both commits have `Signed-off-by` trailers, and the Codex follow-up ends with the required co-author trailer. PR and commit text use `Refs`. The stack updates one existing fragment, `changes/claude-market-tak-server.md:1`, for #1268. Existing test coverage was preserved, with the password substitution count replaced by the stronger restart test. The diff contains no credential values, private host addresses, or workstation paths.
- Worker commands used a temporary cache for the remote helper with its Mac fallback disabled. The review and scratch experiments left the tracked checkout intact.
