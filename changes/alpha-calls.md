---
pr: pending
branch: alpha/calls
---
Calls is real: the image ships Debian 13's coturn as the box's own call relay (onemind-turn.service, sandboxed, Debian's unit masked). First boot makes a per-box TURN secret on /data (never in the image) and points the gateway at it. The relay listens on 3479 UDP and TCP (3478/udp stays the mesh's STUN), opened in the host firewall from the LAN and the mesh only while it runs, and allows only the box's own relay address as a peer, so it is never an open relay. The gateway signs short-lived credentials (the coturn REST API way) for signed-in people in a call, with turn: URLs built from the address each person used to reach the box. QEMU F72-F73 prove coturn refuses missing, wrong and expired credentials, accepts the gateway's, refuses every other peer, and carries data between two relayed clients.
