---
pr: pending
branch: Zeus-Delacruz/ci-runner-standing
---
Standing CI runners on a Proxmox host, as a reusable kit (scripts/ci-runner-standing): the setup behind the R530 runner pool, which until now lived only on one Mac. It creates a template and full clones, provisions them with the pinned runner and gitleaks, and wraps every job in three hooks: a fail-closed guard (one repository, trusted events, no fork pull requests), a job-start cleanup of what a cancelled job left running, and a wipe after the job. A host hookscript makes runners the first to go under memory pressure, and cloud-init gives each one swap. Machine values (addresses, VM numbers, keys) go in an ignored runner.env; a unit test checks the guard and that no such value is in the kit.
