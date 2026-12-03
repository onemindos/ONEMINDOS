---
pr: pending
branch: train/market-2
---
Market overlap leftovers on top of Market 3.0. Brings in the signed catalogue of upstream references with proposed app updates (#1515), the Flathub browsers and one registry of every app (#1516), and the OneMind-built Hermes Agent and Syncthing images rebuilt on a patched base (#1366, #1367). The app factory tests now start from the unbuilt state of the app instead of the shipped one, so the shipped app can move to the built image without breaking them; no assertion was changed. PRs #1486 and #1514 are already in Market 3.0 and #1596 and are left out.
