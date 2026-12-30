---
pr: 1862
branch: fix/basemap-cities-download-retry
---
Debian 13 image builds use the verified December 30, 2026 GeoNames capture for offline city and region lookup. On a cache miss, the producer recovers the pinned, unexpired GitHub artifact and verifies its archive checksum and both file digests. Both rootfs builders verify the same pair again. Trusted main runs can cache the pair by both digests, and standalone builders can supply local copies.

A producer-only dispatch exercises recovery and stores a replacement artifact without building an image. Renew before expiration, verify the new artifact, and update the immutable locator through review.
