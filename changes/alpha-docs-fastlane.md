---
pr: pending
branch: alpha/docs-fastlane
---
Docs fast lane in CI (founder go 2026-12-05). A pull request that changes only documentation now gets lint and unit reported as success within seconds on a GitHub-hosted runner, with the message "docs only: skipped", instead of waiting for a droplet. scripts/docs_only.py is the one place that decides: docs/ text and pictures, Markdown in research-output/, research/ and context/, top-level Markdown files and change fragments, and only when no other file in the repository mentions the changed file (some docs are read by tests and lint). The check runs the base branch's copy of the classifier, so a pull request cannot loosen the rule it is judged by, and any doubt means full CI. dco, hygiene (gitleaks and the hygiene greps), the change-fragment check and merge-gate still run for real; the RAUC build and the MQTT bridge test are skipped because a docs change cannot affect them. One non-doc file runs everything as before.
