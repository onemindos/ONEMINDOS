---
pr: 2037
branch: ci/r530-runner-routing
---
Routes approved x86 CI and virtual lab tests to the R530. Keeps fork runs, release signing and the merge gate on GitHub-hosted runners and provides a hosted fallback for the R530 pool. Full-CI VM setup checks passwordless sudo before starting the runner service.
