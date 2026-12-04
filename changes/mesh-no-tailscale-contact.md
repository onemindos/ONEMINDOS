---
pr: pending
branch: mesh/no-tailscale-contact
---
Proves and enforces that a box never contacts Tailscale Inc, also while its own coordinator is down (issue #1648 steps 2, 3 and 6, D-044). A new pre-registered mesh test, M-9, stops Headscale while the hub and a node reconnect and while a new device tries to join, and fails on any packet or DNS query to Tailscale Inc (packets are counted before any block, so a client that tries is caught), then checks the mesh comes back. As a stopgap until OneMind builds its own client, the host firewall rejects packets to the Tailscale relay addresses built into the pinned client and to Tailscale Inc's registered address blocks, in the image and on the install path; scripts/tailscale-inc-addrs.py refreshes the list from the pinned version and a unit test fails when the pin moves without it. The net-mesh workflow now runs on every pull request that changes the mesh, its install path or its image files.
