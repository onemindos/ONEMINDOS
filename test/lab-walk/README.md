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

**Why it can't change the hub (the read-only guard).**
- `HubClient.request` in `lab_walk.py` calls `guard()` before anything is sent: only GET and HEAD pass.
  The single exception is the password fallback, which may POST exactly `/v1/auth/login` and
  `/v1/auth/logout`. With a token (the recommended setup) the tool sends GET only.
- The robot browser routes every request through a handler that aborts anything that is not GET, HEAD or
  OPTIONS before it leaves the browser and lists it as a "blocked write". It never clicks, types or
  submits: it signs in by putting the token in the dashboard's own session storage.
- Unit tests (`test/unit/test_lab_walk.py`) lock both in.

**Issues.** Each failure has a stable fingerprint (`kind | method | path | error class`, never timings or
ids), written as a hidden marker in the issue body. Before filing, the tool reads the open issues labelled
`lab-walk`: a known fingerprint gets a comment only when the failure itself changed (a second hidden
marker hashes status, error code and message, without times and ids); a new one gets an issue, added to
the OMOS project (number 2). At most 15 new issues per night, so a dead hub files one problem, not fifty.
Close an issue once the fix runs on the lab hub; if it comes back, a new one opens.

**Secrets.** The hub credential is read at run time from a file whose path is in
`LAB_WALK_CREDENTIAL_FILE`. The tool refuses the file if group or others can read it. It holds either one
token on one line (recommended: an owner API token for the lab owner, minted once with `POST /v1/tokens`,
`expires_in_days` up to 365) or JSON `{"username": ..., "password": ...}`. The GitHub token comes from
`LAB_WALK_GITHUB_TOKEN_FILE` (or `LAB_WALK_GITHUB_TOKEN`); it needs issues write and project write on the
OMOS project. Neither ever appears in argv, logs, results or artifacts: every string written out passes
through `Redactor`, and the robot browser gets only the hub session token, by environment.

**Output.** In `--out` (the workflow uses `$RUNNER_TEMP/lab-walk`, uploaded as the `lab-walk` artifact):
`SUMMARY.md` (pass/fail counts, failures, issues filed, ten slowest), `results.json`, `browser.json`,
`screenshots/`. `LAB_WALK_SUMMARY_PATH` adds a copy of `SUMMARY.md` at a fixed path on the runner host.

**Run it.**

```sh
cd tests/e2e && npm ci && npx playwright install chromium && cd ../..
LAB_WALK_HUB_URL=https://<lab hub> LAB_WALK_CREDENTIAL_FILE=<root-only file> \
  python3 -I test/lab-walk/lab_walk.py --out /tmp/lab-walk --no-issues
```

Settings: `LAB_WALK_INSECURE_TLS=1` for a lab box with a self-signed certificate, `LAB_WALK_CHROMIUM` for a
Chromium already on the host, `LAB_WALK_REPO` and `LAB_WALK_PROJECT` to file elsewhere. Exit status 1
means at least one failure.

**Schedule (DevOps picks one; nothing is switched on by this directory).**
- **A: systemd timer on a small R530 lab VM** (recommended): `systemd/onemind-lab-walk.service` and
  `.timer` run the walk at 3:30 AM New York time as an unprivileged dynamic user. `LoadCredential=` hands
  the root-only credential files to that user alone, so the walker never runs as root. The summary lands
  at `/var/lib/onemind-lab-walk/SUMMARY.md`, the full output in `/var/lib/onemind-lab-walk/latest/`.
- **B: scheduled workflow on a self-hosted runner**: `lab-walk.workflow.yml` is ready to copy to
  `.github/workflows/lab-walk.yml` (runner label `onemind-labwalk`, repository variable `LAB_WALK=on`;
  the summary becomes the `lab-walk` artifact and the run's step summary). It is kept out of
  `.github/workflows/` on purpose: `test/unit/test_kvm_runner_policy.py` and `test_do_runner_policy.py`
  allow only the reviewed `onemind-r530` self-hosted label, so adding a runner label is a security review
  of its own (no pull-request trigger, no repository secret, the runner sees only the lab hub), done in
  the same PR that adds the runner. The runner's user must be able to read the credential file; a
  root-only file needs option A's `LoadCredential=` or a runner service started that way.
