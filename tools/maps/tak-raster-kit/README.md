<!-- SPDX-License-Identifier: Apache-2.0 -->
# TAK raster tile kit (LAN-only, off by default)

**What.** `tileserver-gl` (BSD-2-Clause, v5.7.0, pinned by digest) serving one region's OpenMapTiles MBTiles as PNG tiles,
so iTAK, WinTAK and older ATAK, which cannot draw vector tiles, can show the map. ATAK itself does not need this kit:
give it the data package from `onemind map tak-package`.

**Why not native.** `tileserver-gl` is not in Debian 13 (dive-maps §3). Because it is a container, it is a kit, not part
of the image: nothing starts until the owner approves it.

**Why a kit that can be reached without a token.** TAK clients cannot send the gateway's bearer token, so the tiles need a
listener of their own (founder call 5). The kit contains no accounts and no data except map tiles, and is limited to the
LAN three ways, so it never reaches the internet:
1. no Ingress, no LoadBalancer, no host network or host port (the only way in is the NodePort);
2. a NetworkPolicy that allows ingress only from private address ranges and **denies all egress**;
3. `externalTrafficPolicy: Local` so the policy sees the real client address.

The tests (`test/unit/test_tak_raster_kit.py`) check these properties on the manifests. Whether the box's host firewall
also drops the NodePort from the WAN side is **UNVERIFIED** and must be checked on the lab box before the kit is offered.

**Use.**
1. Put the region file at `/data/region-omt.mbtiles` of the `tak-raster-data` volume (the `tile-join` output of
   `onemind map tak-package`, before zipping, or any OMT region MBTiles).
2. After the owner approves, apply the kit: `kubectl apply -k tools/maps/tak-raster-kit` in the kit's namespace.
3. `onemind map tak-raster-source --url http://<box-name>.local:30880 --style basic-preview --out onemind-streets.xml`
   and import the XML in the TAK client as a map source. That command refuses a public address.

The bundled `basic-preview` style and its fonts have licences that are **UNVERIFIED** (dive-maps §4.4). For production
use our own OMT style and local fonts from I3 and change `--style`.
