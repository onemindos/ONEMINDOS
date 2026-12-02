---
pr: pending
branch: codex/k4-selftest
---
Lane K4: the box can test itself through its own doors, read only. `onemind selftest` calls the core REST routes with your token and asks the box to try every read tool that token may use, then prints works, partly or broken per feature (exit 1 only when something is broken; partly means the box said the feature is off, not set up or not allowed). The same walk is `GET /v1/selftest`, the read-only MCP tool `run_selftest` for agents, and a Run self-test button in Settings, Care. Tools that need input are skipped, never guessed, and nothing on the box changes.
