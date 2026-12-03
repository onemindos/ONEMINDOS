---
pr: pending
branch: docs/landing-standard
---
Agent instructions (CLAUDE.md, AGENTS.md, docs/leap/AGENT-QUEUE.md) now describe how work lands: parallel train branches, one full CI run per train in parallel, and a quick merge by the merge coordinator the moment a train is proven (up to date with main, every real check green), with branch protection restored and verified each time (founder decision 2026-12-03).
