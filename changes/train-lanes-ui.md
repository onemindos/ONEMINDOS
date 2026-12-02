---
pr: pending
branch: train/lanes-ui
---
The interface merge train: Spaces, dock, top bar, modes, Stop and panels. It merges, in order, #1423, #1372, #1373, #1395, #1412, #1409, #1421, #1399 (saved layouts), #1404 (Space kits), #1374 (hub modes), #1369 (dock), #1370 (top bar), #1371 (overview), #1375 (Fabric), #1376 (Legacy and the Ask bar), #1377 (Stop panel), #1378 (Apps and Health spaces) and #1379 (panel style and Market kinds). Each branch keeps its own fragment. Train fixes: the Spaces request models take JSON numbers and booleans only as declared (JsonBody); saving Spaces keeps saved layouts and display pins together; the new trash, battery and microphone icons use the Lucide set; display pins can be set from the desktop layout as well as the console; the Ask bar keeps its Space context; the scoped software Stop from #1421 is reachable from the Stop screen (a Scoped Stop card) and from the command line (onemind stop list, apply, resume).
