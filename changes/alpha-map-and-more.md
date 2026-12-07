---
pr: pending
branch: alpha/map-and-more
---
OneMap gets its twin and scenes. The owner can place the box (and any joined node or machine) on the map: find a town offline from the box's own index, use the position the phone last shared, or type latitude and longitude; the Map shows it as "placed by you", and the box's own GNSS receiver wins when it has a fix. Machines sit where the node they run on is. Owner placements live on the box (GET /v1/map/twin, PUT and DELETE /v1/map/twin/places/{key}, owner only, audited without the position). Scenes save a person's Map view (place, floor, view, layers, states) on the box with their account (GET and PUT /v1/me/map-scenes) and bring it back in one click; "Go to a town" moves the street map using the offline place lookup. Commands: `onemind map twin` (show, place, unplace) and `onemind account map-scenes` (show, save).
