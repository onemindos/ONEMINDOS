---
pr: pending
branch: fix/basemap-fetch-retry
---
Image builds no longer fail when the connection to the world-map tile server drops: the built-in map download is tried up to five times, and its checksum is still what decides that the file is right. A reset connection had failed three image builds in two days, one of them during the first signed release.
