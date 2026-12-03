---
pr: pending
branch: ma/n2-claims-only
---
`app-gate --fail-on claim` no longer fails a pull request when the only failing check is CVE drift (the vulnerability check) on an app the PR did not change. Manifest, licence, sandbox, pinning, malware and smoke failures still fail the claim comparison, and the default `--fail-on fail` mode is unchanged. Market 3.0 task 2. The excuse applies only when the PR leaves the app untouched (no file under `apps/<id>/` other than README.md, and nothing under `apps/_bases/`, differs from the base commit the CI passes as `--base-sha`); a PR that changes the image, manifests or scan.json is judged in full, and without a base every claim is judged.
