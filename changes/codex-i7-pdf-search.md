---
pr: pending
branch: codex/i7-pdf-search
---
Search now finds a word that is only inside a PDF. Files search reads each new or changed PDF, runs poppler pdftotext on it inside a shared systemd-run sandbox (no network, memory and time limits, read-only system, no home folders) and stores the text in the local search cache, so the same per-person and per-agent folder grants decide who sees the hit. A malformed or slow PDF is indexed by name only. The sandboxed runner is a shared module for the next file parsers. poppler-utils is added to the base package list.
