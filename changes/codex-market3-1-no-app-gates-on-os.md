---
pr: pending
branch: codex/market3-1-no-app-gates-on-os
---
OS pull requests stop running the per-app Market gate (Market 3.0 task 1, founder decision 2026-12-02). A pull request, a landing into main and a merge-queue run now gate only the apps whose files they change, every app only when a shared gate input changes, and none for an OS change such as go.mod, cmd/onemind or gateway files. The fast static check (validate-apps over every manifest, the plugin contract, READMEs, gitleaks) still runs on every run, and the nightly and manual runs still gate every app. The CI policy tests were updated to the new rule, and a learning note explains why.
