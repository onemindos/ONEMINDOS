---
pr: 1862
branch: fix/basemap-cities-download-retry
---
On Debian 13, image builds back off for 15, 30, 60, then 120 seconds when an offline city or region data download is rate-limited or hits a transient failure. A longer valid Retry-After takes precedence if it fits within the six-minute deadline per file. Both files still have to match their pinned SHA-256 checksums.
