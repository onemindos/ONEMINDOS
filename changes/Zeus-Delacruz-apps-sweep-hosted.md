---
pr: pending
branch: Zeus-Delacruz/apps-sweep-hosted
---
The app sweep (ci-apps: validate, plan and the per-app gate with the container export, Trivy, ClamAV and the k3d smoke test) now runs on standard GitHub-hosted ubuntu-24.04 runners, free for this public repository, so the R530 serves OS image, boot and Secure Boot work. Pull requests still gate only the apps they touch, the merge queue the apps a change touches, and the nightly schedule every app. Apps measured not to fit a hosted runner stay on the R530 app pool through the existing routing (`R530_ONLY_APPS` in the plan step). A manual run can now name the apps to gate. The checks and trust rules are unchanged.
