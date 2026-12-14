---
pr: pending
branch: Zeus-Delacruz/meshd-control-via
---
The desktop app's built-in mesh client can join the box's mesh away from home through your own relay: when the box uses its own relay, the app starts `onemind-meshd --control-via <relay>`, which resolves only the box's control name to the relay's public addresses. It uses an address only after that address showed the box's own certificate for the control name, checked against the box CA alone. A relay that presents its own, another box's or any other trusted certificate is never used, and neither is a relay that resolves to a home, mesh or loopback address.
