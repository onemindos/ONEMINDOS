---
pr: pending
branch: train/ci
---
CI train: lands the move of the heavy GitHub-hosted jobs onto the self-hosted droplets (#1667) and the Secure Boot battery legs with the `only` dispatch input (#1686) together. One change on top: merge-gate stays off the droplets. It only polls the API and sleeps, for up to 330 minutes per waiting pull request, so on a droplet it would hold a pool slot doing no work and starve the real jobs; it keeps main's routing (the gate pool when LOCAL_GATE is on, never for a fork pull request, otherwise GitHub-hosted), and test/unit/test_ci_hosted_to_droplets.py and test/unit/test_kvm_runner_policy.py pin that.
