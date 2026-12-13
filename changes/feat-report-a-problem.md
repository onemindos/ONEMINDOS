---
pr: pending
branch: feat/report-a-problem
---
Report a problem: an owner-only button on every signed-in dashboard page. The owner types one line; the report also keeps the page address, the last 50 dashboard actions (clicks by label, routes, Enter or Escape, uncaught errors; never typed text or field contents), a small JPEG of the dashboard view drawn by the browser from a cleaned copy of the page (fields blanked, secret-looking text masked) and the hub gateway's last 200 log lines and 50 warnings or errors. Cookies, Authorization headers, bearer and API tokens, passwords, join codes, recovery codes and keys, keys in URLs and env-style secrets are redacted in the browser, when filed and again when read. Reports stay on the hub in an owner-only inbox (/data/onemind/gateway/reports, at most 100 reports and 32 MiB) read through POST, GET /v1/system/reports and GET /v1/system/reports/{id}; nothing is installed or sent anywhere.
