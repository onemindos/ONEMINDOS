Codex review: changes
Reviewed head caccd9cff2b3a3e59f01b2a05d969d3e20d5e67a (PR #909, round 2, Refs #704). Verified release/next tip and merge base 4c968ba488fab0522db238aa8f90fb35700012b8.

## MUST FIX

1. **Keep an enabled app lock closed when the enrollment check fails.** `mobile/src/lock/LockProvider.tsx:59-66`, `mobile/src/lock/auth.ts:11-16`. The provider combines the saved preference with the result of the enrollment check. An error becomes `false`, which clears the cover with no successful authentication. A focused Jest probe saved the preference as enabled, rejected the enrollment query, and observed the private screen become visible. The saved preference should control whether the app stays locked. Handle authentication unavailability with a covered recovery state. Also distinguish an absent preference from a failed read, which `mobile/src/storage.ts:53-58` currently collapses to `null`.
2. **Only offer Android lock-screen buttons when the OS can enforce their authentication flag.** `mobile/modules/onemind-unifiedpush/android/src/main/java/os/onemind/unifiedpush/Notices.kt:41-43`, `:65-67`, `:82-83`, and `mobile/src/notify.ts:49-62`. On supported pre-Android 12 devices the native builder still adds Review and Deny but omits the flag. When the native method is missing, the Expo fallback still assigns the actionable category. I checked the locked Expo dependency. Its Android builder never sets the flag. Deny still has an in-app prompt. Use a normal notification tap on paths that cannot offer authenticated buttons, and cover that fallback in the tests.
3. **Complete #704 acceptance or record an agreed split.** `mobile/src/photos/background.ts:22-36` still uses the full session bearer, and `mobile/lockscreen-device-check.md:15-17` has a test kit with both device results pending. The kit assumes working iPhone push, but this head's gateway rejects APNs registrations and the documented generic remote alert has no approval category. The iOS cold-start test starts with an already-delivered local notification response. It tests routing, while push delivery and actionable remote notifications need their own evidence or an explicit scope decision. [Issue #704](https://github.com/onemindos/ONEMINDOS/issues/704) · [PR #909](https://github.com/onemindos/ONEMINDOS/pull/909)

   Code references for iPhone delivery: `core/onemind_core/notify/channels.py:391-393`, `mobile/docs/push.md:95-98`, and `mobile/App.test.tsx:106-123`.

## SHOULD FIX

- **Allow a fresh Deny tap after a transient failure.** `mobile/src/lock/NotificationActions.tsx:37-49` only marks cancelled responses retryable. A cold or warm tap while the hub is briefly unreachable marks the notification handled for the rest of the process. A worker probe let the lookup fail once and tapped again. No second lookup or Deny ran. Keep cached responses consumed across remounts and allow a new warm tap after a failed lookup or decision.
- **Record an agreed size exception or split the PR.** `mobile/src/lock/lock.test.tsx:1`. The diff changes 1,579 lines across 31 files. The PR has no `large` label and the body says the decision is pending.

## NITS

- `mobile/modules/onemind-unifiedpush/android/src/main/java/os/onemind/unifiedpush/Notices.kt:54-60` and `:77` still use the launcher icon as the Android small notification icon, including on the new foreground path. Use a notification-specific monochrome asset.
- `mobile/docs/push.md:110` now explains the opaque push trade-off. Only pings with a valid notification ID get buttons. The sentence says every ping.

## Earlier findings checked in code

- Android native dispatch and the direct/opaque Linking paths have tests for the action ID, warm and cold delivery, and cancelled unlock (`mobile/src/lock/lock.test.tsx:479-595`). The older Expo fallback is tested, with the authentication gap above.
- Initial responses and launch URLs are consumed across mounts (`mobile/src/lock/NotificationActions.tsx:13-17,37-49,82-92`). The cancelled warm response is cleared and a fresh tap works. The transient failure case remains above.
- Distinct requests get separate prompts, including when their titles match. The prompt includes the title and ID, runs separately from the app unlock prompt, and coalesces concurrent deliveries for the same request (`mobile/src/lock/LockProvider.tsx:115-122`, `mobile/src/lock/actions.ts:96-143`, `mobile/src/lock/lock.test.tsx:237-292,437-457`).
- Review preserves the target through navigation readiness and opens the named card, including for an opaque Android notification. A closed target leaves unrelated cards collapsed (`mobile/App.tsx:139-163`, `mobile/src/lock/NotificationActions.tsx:58-75`, `mobile/src/screens/ApprovalsScreen.tsx:282-325`). The tests use multiple requests.
- Incoming shares stay behind the startup cover. The provider hides the background UI from accessibility and requests native app-switcher protection on iOS and Android (`mobile/src/lock/LockProvider.tsx:90-102,137-154`, `mobile/src/files/IncomingFiles.tsx:15-21`). Jest verifies the native calls. Actual app-switcher snapshots are part of the pending device runs.
- Full notifications use the approval topic for their buttons. Deny looks up the current request and checks state and expiry before prompting. Malformed approval links are ignored (`mobile/src/lib/alerts.ts:77-90`, `mobile/src/pushPings.ts:17-23`, `mobile/src/lock/actions.ts:39-49,125-136`).
- A notification has no approval or actuation path. The existing gateway Deny operation requires an owner and moves a queued action to cancelled with an audit event (`core/onemind_core/actions.py:1008-1022`). Signed approval, gateway policy and session recovery paths have no changes. There are no dashboard calls added. The mobile code uses its existing API client and SDK types. No mock backend is reachable.
- All six commits have Signed-off-by trailers. The PR body says `Refs #704`, and the diff contains one correctly named change fragment. No restricted docs, changelog, or status files changed. Existing tests retain their assertions and skips, with the inbox fixture updated to classify approval notifications correctly.

## What I ran

- Read `gh pr checks 909` before running tests. The checked-out head matched GitHub. The initial `git fetch origin release/next` hit read-only Git metadata. `git ls-remote` confirmed the local tracking ref matched GitHub, so I reviewed `git diff origin/release/next...HEAD`. `git diff --check` passed.
- Linux worker, Node 22.23.5, via a scratch copy of `om-remote` with Mac fallback disabled. SDK generation, locked `npm ci`, mobile typecheck, and full Jest passed. Jest reported 441 passed across 49 suites, with 7 pre-existing live tests skipped across 3 suites.
- In the worker copy, removing the navigation-readiness buffer made the cold iOS Review test fail because the named card never opened. Separately exposing the raw lock state to children made the startup file-share test fail because the modal rendered. Restored both source files, verified they matched the originals, and reran the two test files. All 14 tests passed.
- Two independent scratch Jest probes reproduced the enabled-lock enrollment failure and the transient Deny replay failure described above. The scratch test file was restored.
- The Linux change-fragment check passed, 547 fragments. Surface parity passed, with 356 operations, 296 exemptions, and 38 indirect callers accounted for. Native dependency source confirmed iOS maps the authentication option and Android's Expo builder omits it. React Native's minimum Android API is 24.
- `make lint` and `make hygiene` passed in an exact-head Linux checkout. Gitleaks reported no leaks in the tracked tree or PR history scan, and the repository hygiene checks reported zero unreviewed hits.
- At the final GitHub check, arm64 RAUC had passed. Mobile typecheck/Jest, unit, DCO, hygiene, and the merge gate were among the checks still pending. The exact-head native Android and iOS builds had not reported a result. No device runs were performed. [Mobile CI](https://github.com/onemindos/ONEMINDOS/actions/runs/46107500977) · [Merge gate](https://github.com/onemindos/ONEMINDOS/actions/runs/46107500989)
- No suite, build or install ran on the Mac. The only file added to the review checkout is this uncommitted report. No commits, pushes, merges, or GitHub review actions were made.
