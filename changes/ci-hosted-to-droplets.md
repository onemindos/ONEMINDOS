---
pr: pending
branch: ci/hosted-to-droplets
---
CI speed-up 2: the heavy and frequent jobs that ran on GitHub-hosted runners (ci lint, unit, changes and dco; the ci-core plan and SQLite shards; ci-dashboard; ci-sdk; ui-quality build, browsers and visual; e2e-unit; hygiene; merge-gate; ci-mobile typecheck and Android; the ci-desktop Linux leg) now run on our self-hosted droplets when KVM_RUNNER is on, with the same fork guard as image.yml, so a pull request from a fork still runs only on GitHub-hosted runners and the free plan's 20 hosted jobs stop being the bottleneck. The SDKs GitHub's image has preinstalled (JDK 17, the Android command-line tools, rustup) come from scripts/ci-self-hosted-tools.sh, pinned by sha256 and installed under RUNNER_TEMP so nothing is left for the next job. The macOS and Windows legs, iOS and the golden-path QEMU suite stay hosted. test/unit/test_ci_hosted_to_droplets.py evaluates every moved job's runs-on expression.
