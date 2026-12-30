---
pr: 1862
branch: fix/basemap-cities-download-retry
---
On Debian 13, image builds back off for 15, 30, 60, then 120 seconds when an offline city or region data download is rate-limited or hits a transient failure. A longer valid Retry-After takes precedence if it fits within the six-minute deadline per file. Both files still have to match their pinned SHA-256 checksums.
The image workflow fetches this pinned pair once per cold run and hands the verified files to each rootfs builder. Trusted main runs can cache the pair by both digests, and every builder rechecks both files before use. Standalone builds can supply local copies.
