<!-- SPDX-License-Identifier: Apache-2.0 -->
# Why app gates moved off OS pull requests

Founder decision, 2026-12-02 (Market 3.0 task 1, `research/MARKET-3.md` section 1 and 2.1; flagged there as MARKET3-Z3). It replaces the 2026-11-25 rule that a landing into `main` and every merge-queue run gate every app.

## The problem, in plain words
The **app gate** is the heavy check we run on one Market app: licence, pinned digests, a Trivy scan for known CVEs (known security holes in a package), ClamAV for malware, cosign for signatures, and a smoke test that starts the app in a throwaway k3d cluster. Doing that for about 80 apps takes up to 48 parallel jobs.

It used to run whenever an OS pull request touched `go.mod`, `cmd/onemind`, a gateway file and so on. Upstream CVE data changes daily, so an app that passed last week could fail today, and that failure held up an OS merge that never touched the app. Sixty commits since 2026-11-01 were this churn.

## The new rule
| Event | What runs |
|---|---|
| Any pull request or merge-queue run (into `main` too) | The `validate` job always runs. It is the fast static contract check: sdk/tools unit tests, `validate-apps` over every manifest, the gateway refusals, generated READMEs, gitleaks. Skipped gate jobs count as passed in `merge-gate`. |
| ... that changes `apps/<id>/` or the licence-matrix rows of an app | The full gate for those apps only. |
| ... that changes a shared gate input (`app-gate`, `validate-apps`, `applib/`, the pinned tools, the app schema, `ci-apps.yml`) | The full gate for every app. |
| An OS change (`go.mod`, `cmd/onemind`, `internal/plugin`, gateway files) | No app gate. These only change what `validate-apps` says, and `validate` already says it for every app. |
| Nightly schedule and manual run | Every app, as before. `apps-gate-all` still gates both architectures weekly. |

## What did not change
Catalogue changes keep the full gate. Owner approval, the sandbox rules, the 7-day scan freshness rule in `scan.py` and licence classes are untouched. No assertion was deleted: the CI policy tests were adjusted to the new rule and extended (a landing into main and a merge-queue run are now pinned as narrowed, and the merge queue is pinned to read its own diff).

## Where to look
- Plan logic: `sdk/tools/applib/selection.py` (`plan`, `DIFF_EVENTS`).
- Wiring: `.github/workflows/ci-apps.yml`, `plan` job (reads the pull request or the merge group's SHAs).
- Tests: `test/unit/test_ci_apps_plan.py`, `sdk/tools/tests/test_ci_apps_paths.py`.
- Next in Market 3.0: the catalogue gets its own pipeline and bot (task 2), and the box scans each app at install time.
