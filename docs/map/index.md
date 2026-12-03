# Feature map

Every feature, with a status (works, partly, planned, missing), where to reach it, and the test that proves it. The tables are generated from `docs/map/features.json` by `scripts/featuremap.py`; do not edit them by hand.

The inventory covers branch `train/lanes-all` as of 2026-12-02, merged and deduplicated from six area inventories. A row is only as good as its proof column: check the test before you rely on a "works".

<!-- featuremap:summary -->
| Area | works | partly | planned | missing | total |
|---|---|---|---|---|---|
| [Built-in apps and connectors](built-in-apps-and-connectors.md) | 15 | 15 | 1 | 0 | 31 |
| [Clients and map](clients-and-map.md) | 11 | 8 | 3 | 4 | 26 |
| [Fabric, agents and identity](fabric-agents-and-identity.md) | 20 | 4 | 0 | 0 | 24 |
| [Interface shell](interface-shell.md) | 13 | 10 | 0 | 0 | 23 |
| [Market and app hosting](market-and-app-hosting.md) | 12 | 17 | 0 | 3 | 32 |
| [OS image and platform](os-image-and-platform.md) | 23 | 9 | 0 | 0 | 32 |
| [One mind (cross-cutting)](one-mind-cross-cutting.md) | 0 | 2 | 0 | 2 | 4 |
| **All** | 94 | 65 | 4 | 9 | 172 |
<!-- /featuremap:summary -->
