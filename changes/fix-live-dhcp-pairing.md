---
pr: pending
branch: fix/live-dhcp-pairing
---
The running gateway updates its box certificate and phone pairing codes when DHCP moves its LAN address. The box keeps its CA and falls back to its own name on a different subnet.
