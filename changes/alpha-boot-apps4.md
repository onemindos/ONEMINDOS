---
pr: pending
branch: alpha/boot-apps4
---
Apps open on a network with an IPv6 router but no IPv4 router. k3s picked the box's IPv6 address there and built an IPv6-only cluster, so the gateway reached no app over IPv4 and every app showed "installed but not answering". k3s now gets the box's IPv4 address as its node address in that case only; on a normal LAN it chooses exactly as before. Found by the first-boot battery (F42) of train alpha-6, whose QEMU network is exactly that.
