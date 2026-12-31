---
pr: pending
branch: Zeus-Delacruz/kept-places-everywhere
---
Every system build on GitHub now takes the pinned place files from the kept, verified pair, and none downloads them from GeoNames, which replaced its list on Dec 30, 2026. This covers the nightly security build with its installer stick, the nightly and ARM64 test batteries, the weekly build of the other boards and the dev update channel. One small job without any key fetches the pair, and each build checks both pins again. A build without the pair stops with a clear text. `make rootfs` takes the pair too (`BASEMAP_INPUTS`), and works as before without it. A unit test fails when a new workflow builds a system without the pair. No pin changes, and no signing job gets a new right.
