---
pr: pending
branch: alpha/basemap-image
---
The map is never blank and works fully offline: the OS image now ships a small world base map (OpenStreetMap, Protomaps build 20260811, zoom 0 to 6, 44.8 MB, sha256-pinned) as a built-in read-only map pack that the Map and the setup use whenever the owner has no world pack of their own (owner packs on /data still win), and an offline town and city index (GeoNames cities1000, CC BY 4.0, 13.5 MB) behind GET /v1/map/places, the onemind map places command and an MCP read tool. The setup's place step finds a typed town on the box and moves the real map there (city-centre precision; no street index exists yet), a phone paired during setup appears on the map at the position it shared or at the box with a label saying so, and a map whose tiles cannot be read shows an intentional "The map could not load" card with Add map data and Try again instead of a faint stand-in. Image size grows by about 58 MB per slot.
