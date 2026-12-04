---
pr: 1685
branch: mesh/own-tailscale-build
---
Our own hardened Tailscale client (D-044 point 1, issue #1648 step 5): the image now builds tailscale and tailscaled from the open-source tailscale repo at the pinned tag v1.106.3 (commit pinned, Go 1.27.4 pinned, CGO off, -trimpath, empty build id) instead of downloading Tailscale's binaries. Upstream build tags drop log upload, update checks, captive-portal probes, proxy lookups, appliance downloads and Tailscale API key minting; a small commented patch removes the default control plane (now a .invalid name that never resolves) and the DNS fallback through Tailscale's DERP servers with its embedded server list. The build is reproducible (two clean builds give identical digests, pinned in os/versions.lock.yaml) and fails if a Tailscale company endpoint is still compiled in; CI builds amd64 and arm64 and proves the check fails on Tailscale's own release binaries. The release download stays only as a TAILSCALE_SOURCE=download fallback.
