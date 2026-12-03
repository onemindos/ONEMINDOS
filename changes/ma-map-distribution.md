---
pr: pending
branch: ma/map-distribution
---
OneMap data distribution tiers 1 and 2, with no hosting provider built in. Tier 1: scripts/map-overview.sh builds the small world overview (zoom 0-6) from any planet PMTiles source and enforces a size budget. Tier 2: onemind map region add takes an area name or a west,south,east,north box and files a map.pack.extract request; once an owner approves, the gateway cuts the region with go-pmtiles extract from the box's configured planet source (ONEMIND_MAP_PLANET_SOURCE, a local USB or disk file with no network, or an HTTPS URL of any host), verifies the result and installs it. The signed region catalogue gains optional named areas and the planet SHA-256, so a local planet can be hash-checked first; packs record whether they were extracted or extracted-verified. Not done: shipping the overview inside the image, a dashboard screen, and the pre-cut pack build job.
