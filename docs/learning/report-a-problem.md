<!-- SPDX-License-Identifier: Apache-2.0 -->
# Report a problem

The owner can report a problem from any dashboard page with the small **Report a problem** button in the bottom-left
corner. They type one line; the dashboard and the hub add what is needed to understand it. Nothing leaves the hub.

## What a report holds

| Part | Captured by | What it is | What it never is |
|---|---|---|---|
| The line | the owner | one line, at most 500 characters | |
| Route | dashboard | the page's path and query, e.g. `/settings?tab=network` | |
| Last actions | dashboard (`dashboard/src/report/actionRing.ts`) | the last 50: pages opened, buttons and links clicked (by their label), forms sent (by the form's label), Enter and Escape, uncaught errors | anything typed, any field's value, any other key, anything inside `[data-report-private]` |
| Screenshot | dashboard (`dashboard/src/report/snapshot.ts`) | a small JPEG of the dashboard view, drawn by the browser from a cleaned copy of the page | the box's own screen; field contents (all blanked); pictures loaded from a URL |
| Hub logs | gateway (`core/onemind_core/reports/logring.py`) | the gateway's last 200 log lines and last 50 warnings and errors (with the end of their traceback) | the access log (every request path) |

## How secrets are kept out

Redaction runs three times: in the browser before anything is sent (`dashboard/src/report/redact.ts`), on the hub
when the report is filed, and again every time it is read (`core/onemind_core/reports/redact.py`), so a rule added
later also cleans older reports. It masks cookies, `Authorization` headers, bearer and Basic credentials, every
OneMind token (`om_…`), API and cloud keys, passwords (quoted values whole), keys in URLs (`?token=`, `?code=`,
`#access_token=` …), env-style `NAME=VALUE` secrets, join codes and join QR texts, sign-in recovery codes, disk
recovery keys, private keys, long random strings, e-mail, IP and MAC addresses.

The screenshot is an image the hub cannot read, so the browser cleans the page copy before drawing it: every input,
text box, list and editable area is emptied, every text node and kept attribute passes through the same redaction,
and scripts, frames, video and outside pictures are removed.

Tests plant a secret of every kind in every part and prove none reaches the disk or the API:
`core/tests/test_reports.py`, `dashboard/src/report/report.test.tsx` and, on a real hub,
`tests/e2e/specs/03e-report-problem.spec.ts`.

## Where reports are kept and who reads them

One JSON file per report in `/data/onemind/gateway/reports` (mode 0600, folder 0700; `ONEMIND_REPORTS_DIR`), at most
100 reports and 32 MiB together; the oldest go first. Only the owner may file or read them:

- `POST /v1/system/reports`: file one (takes an optional `Idempotency-Key`)
- `GET /v1/system/reports`: the inbox, newest first
- `GET /v1/system/reports/{id}`: one report whole

Anyone else gets 403, and no token gets 401. In the dashboard, **Earlier reports** in the same dialog reads the inbox.
