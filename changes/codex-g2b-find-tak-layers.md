---
pr: pending
branch: codex/g2b-find-tak-layers
---
Adds two live layers to the phone's MapLibre map (G2b). Find draws the devices that share their location (read from the box's Find list every 30 seconds, with the device that does not share listed with the reason) and TAK draws the positions the box's TAK service reports on the events stream. Each layer has its own shape, a chip with a count to turn it on or off, and an honest empty note when nothing is reported. A failed Find read keeps the last positions and says so.
