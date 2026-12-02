---
pr: pending
branch: codex/i22-mesh-pins
---
Bump the mesh pins to Headscale 0.29.8 and Tailscale 1.104.7. Headscale 0.29.8 sends each peer its own capability version, so phones that auto-update to Tailscale 1.106 can still join the box. Every sha256 was checked against the upstream checksum files and re-hashed after download (both release binaries, both tarballs and the four extracted tailscale and tailscaled binaries); the Headscale REST API file at v0.29.8 is byte for byte the one the gateway client is pinned to, and the upstream tailscaled unit is unchanged since 1.104.6.
