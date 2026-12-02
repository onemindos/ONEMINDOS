---
pr: pending
branch: codex/h1b-desktop-mesh-paths
---
Desktop app keeps working away from home: it tries the home network, then the box's own Headscale mesh, then the owner's domain, then the owner's relay, with a badge for the path in use and the box certificate pinned on every path (domain and relay dial their address but speak TLS only to the box's own name). A new Away from home section joins this computer to the box's mesh with the official open-source Tailscale client pointed at the box (no Tailscale account): trust the box, ask (mesh.device.add, owner approves), then connect with the one-time key, which never reaches the page or the command line.
