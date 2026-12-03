---
pr: pending
branch: mesh/tailscale-1.106.3
---
Bump the pinned Tailscale client from 1.104.7 to 1.106.3 on every machine and in the OS image (D-044, #1648 step 1). Tailscale 1.106 only uses its built-in DNS fallback for Tailscale's own names and never when the network is down (upstream commit c7b017dc17), so a box no longer asks Tailscale's company servers to look up its own coordinator name. Both tarball sha256 values match the upstream .sha256 files and were re-hashed after download, the four extracted tailscale and tailscaled binaries were hashed for the image pins, and the upstream systemd unit is unchanged from 1.104.7. Headscale 0.29.8 already accepts 1.106 clients, and the settings OneMind relies on (TS_NO_LOGS_NO_SUPPORT, TS_FORCE_NOISE_443, the LoginURL system policy file, disable-captive-portal-detection) are still present in 1.106.3.
