---
pr: pending
branch: docs/d-044-mesh-engine
---
Records founder decision D-044 (approved 2026-12-03): the mesh engine is Headscale plus our own hardened build of the open-source Tailscale client, shipped inside every OneMind image and app, swappable behind the gateway and the onemind mesh command, with a CI check that no traffic reaches Tailscale company servers. Adds the mesh engine comparison report with sources to research-output/fabric.
