---
pr: pending
branch: fix/basemap-cities-download-retry
---
Image builds give the offline city and region data downloads up to five attempts when a connection is refused or reset or the server returns an HTTP error. Both files still have to match their pinned SHA-256 checksums.
