---
pr: pending
branch: alpha/app-pipeline
---
App pipeline step 1, so the Market is not the bottleneck. A daily app-refresh workflow pins every app to the newest upstream version its own policy allows (new spec.updates.track, never a floating tag), by multi-arch digest. It runs the unchanged app gate with the k3s install test and opens one reviewed pull request a day with the passing pins and fresh scans. A failing app keeps its old pin, gets a reason in apps/_status/refresh.json, and gets one app-broken issue, which the nightly catalogue scan also writes for the version that runs today. The signed catalogue now rebuilds after a merged app change and reads main (release/next is retired). New manifest fields: track, health (used by the install test), dataVolumes and auto, all checked by validate-apps. The catalogue manifest check no longer imports the gateway (scope_rules.py), so ci-apps runs again. Guide: docs/learning/app-pipeline.md.
