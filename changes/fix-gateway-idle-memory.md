---
pr: pending
branch: fix/gateway-idle-memory
---
Gateway idle memory back under its 150 MiB budget (issue 2313): pydantic models and FastAPI's per-route field validators are now built the first time they are used instead of at startup, and FastAPI no longer imports the legacy pydantic.v1 package just to check route types. Measured like perf-smoke (one gateway, idle anon memory on Linux arm64), idle memory falls from about 161 MiB to about 136 MiB. Requests, responses and /openapi.json are unchanged; new tests build every model and route validator so a broken one still fails in CI, and keep startup lean.
