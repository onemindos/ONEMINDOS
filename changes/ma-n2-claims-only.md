---
pr: pending
branch: ma/n2-claims-only
---
`app-gate --fail-on claim` no longer fails a pull request when the only failing check is CVE drift (the vulnerability check) on an app the PR did not change. Manifest, licence, sandbox, pinning, malware and smoke failures still fail the claim comparison, and the default `--fail-on fail` mode is unchanged. Market 3.0 task 2.
