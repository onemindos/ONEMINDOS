---
pr: pending
branch: codex/fu3-recorder-csp
---
The gateway's base Content-Security-Policy no longer allows blob: media on every page. Only the two recorder documents (microphone capture and playback) add media-src blob:, as they already did; every other page falls back to same-origin media (gate review of #1458).
