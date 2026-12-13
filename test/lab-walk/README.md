<!-- SPDX-License-Identifier: Apache-2.0 -->
# Lab walk: the nightly read-only feature walk of the lab hub

**What it is.** Every night a robot walks the lab hub (the Dell Latitude 5540 on the lab ring, see
[docs/leap/PIPELINE.md](../../docs/leap/PIPELINE.md)) the way a person would look around, without
touching anything, and files what is broken as GitHub issues. It runs from the R530 lab side, never from
the Mac. Approved by the founder on 2026-12-13 as lab tooling for the bug loop.

**What it checks.**
1. **The API:** every GET route in the hub's own OpenAPI spec (`/openapi.json`). It records status,
   latency and error code. A 5xx, a timeout, an unreachable hub, or a route the spec lists but the hub
   answers 404/405 ("spec mismatch") is a **failure**. 401/403 and undocumented statuses are warnings.
   Routes with a path parameter are walked only when the matching list route gave an id
   (`/v1/apps` gives the id for `/v1/apps/{app_id}`). Routes that need a query parameter, stream
   (server-sent events) or build something on request (diagnostics, export, download, bundle) are skipped.
2. **The dashboard:** a headless Chromium (Playwright, from `tests/e2e`) opens every static screen in
   `dashboard/src/screens/*/screen.ts` by direct navigation, waits for the signed-in shell (its main
   navigation), and records console errors, uncaught errors, failed requests and 5xx answers, plus a
   screenshot. `/terminal` is skipped (it opens a live shell).

**Least privilege and read-only (decisions 2026-12-13).**
- The credential is an API token with only the gateway's read scopes (`WALK_SCOPES` in `lab_walk.py`: no
  write, approve, admin or step-up scope), 30 days, named `nightly-walk`. The owner mints it once:
  `POST /v1/tokens {"name": "nightly-walk", "principal": "self", "scopes": [WALK_SCOPES], "expires_in_days": 30}`.
  There is no password mode and no fallback to a full owner token.
- At start the walk calls `GET /v1/me` and stops with a clear error, before anything else, if the credential
  is a session, holds any other scope (the owner's `*` included), never expires or lives longer than 31 days.
- `HubClient.request` calls `guard()` before anything is sent: only GET and HEAD pass, no exception.
- The robot browser aborts every request that is not GET, HEAD or OPTIONS before it leaves the browser and
  lists it as a "blocked write". It never clicks, types or submits: it signs in by putting the token in the
  dashboard's own session storage.
- What the read-only token can reach, what it misses (128 of 328 GET routes, recorded as `denied`
  warnings), and a gateway gap (self-service write routes do not check a token's scopes) are in
  [SCOPES.md](SCOPES.md). Tests: `test/unit/test_lab_walk.py` (the walk) and
  `core/tests/test_lab_walk_token.py` (the gateway refuses the token's writes).

**Issues (off for now: summary only, decision 2026-12-13).** Filing needs `LAB_WALK_FILE_ISSUES=1` and a GitHub
token, neither of which exists yet. When switched on: each failure has a stable fingerprint (`kind | method | path | error class`, never timings or
ids), written as a hidden marker in the issue body. Before filing, the tool reads the open issues labelled
`lab-walk`: a known fingerprint gets a comment only when the failure itself changed (a second hidden
marker hashes status, error code and message, without times and ids); a new one gets an issue, added to
the OMOS project (number 2). At most 15 new issues per night, so a dead hub files one problem, not fifty.
Close an issue once the fix runs on the lab hub; if it comes back, a new one opens.

**Secrets.** The token is read at run time from the file in `LAB_WALK_CREDENTIAL_FILE` (systemd
`LoadCredential=`, root-only at rest); the tool refuses the file if group or others can read it. It never
appears in argv, logs, results or artifacts: every string written out passes through `Redactor`, and the robot
browser gets only the token, by environment, never the GitHub token or the credential file's path.

**Output.** In `--out` (the timer uses `/var/lib/onemind-lab-walk/latest`):
`SUMMARY.md` (pass/fail counts, failures, issues filed, ten slowest), `results.json`, `browser.json`,
`screenshots/`. `LAB_WALK_SUMMARY_PATH` adds a copy of `SUMMARY.md` at a fixed path on the runner host.

**Run it.**

```sh
cd tests/e2e && npm ci && npx playwright install chromium && cd ../..
LAB_WALK_HUB_URL=https://<lab hub> LAB_WALK_CREDENTIAL_FILE=<root-only file> \
  python3 -I test/lab-walk/lab_walk.py --out /tmp/lab-walk
```

Settings: `LAB_WALK_INSECURE_TLS=1` for a lab box with a self-signed certificate, `LAB_WALK_CHROMIUM` for a
Chromium already on the host, `LAB_WALK_REPO` and `LAB_WALK_PROJECT` to file elsewhere. Exit status 1
means at least one failure.

**Schedule (decision 2026-12-13).** A systemd timer in a small R530 lab VM: `systemd/onemind-lab-walk.service`
and `.timer` run the walk at 3:30 AM New York time as an unprivileged `DynamicUser`; `LoadCredential=` hands the
root-only token file to that user alone. The summary lands at `/var/lib/onemind-lab-walk/SUMMARY.md`, the full
output in `/var/lib/onemind-lab-walk/latest/`. No GitHub workflow and no self-hosted runner, so the runner-policy
tests stay as they are. DevOps installs it once the founder approves the token.
