# OneMap data: how every box gets its map

**Status: design only.** Source: `research/MAP-DISTRIBUTION.md`, facts checked 2026-12-02.

Nobody should download 75 GB to see a map. MapLibre only draws the map, OpenStreetMap is the data, and PMTiles is the file format. The 75 GB file is the whole planet at street level. A typical box needs about 0.6 to 2 GB.

| Tier | What | Size |
|---|---|---|
| 1 | World overview, in the image and on the data disk | 45 MB in the image, 565 MB on the data disk |
| 2 | Region packs, pre-cut and signed | about 100 MB to 9 GB each |
| 3 | The full planet for big boxes | 140 GB |
| 4 | Box-to-box sharing over the mesh or LAN | any pack |
| 5 | TAK map packages cut from the same data | region sized |

Each tier works without the others. A box with no internet still has tier 1, and can take more from a USB drive or a neighbouring box.

**Recommendation:** sign once, host anywhere. Run one monthly build, host it on a OneMind R2 bucket, and let USB and peers be equal sources. Every byte on the default path is signed by a key the owner can check.

**Steps:** MAP-4 overview in the image, MAP-5 monthly build job, MAP-6 catalogue v2, MAP-7 USB import, MAP-8 peer fetch, MAP-9 custom area extract.

**Open calls for Zeus:** monthly or quarterly builds, R2 as the primary host, how the map key is held (a YubiKey in the ceremony is recommended), and the default for peer sharing.
