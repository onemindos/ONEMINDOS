---
pr: pending
branch: Zeus-Delacruz/remote-access-away-mesh
---
While Remote access uses your own relay, the box's mesh tells phones and computers away from home to reach it through the relay, never at your home address: Headscale's built-in DERP map stops naming the hub's LAN address (a device on another network that also uses 192.168.1.x would otherwise dial a stranger's machine), and turning the relay off brings the home address back. The relay now also listens on TCP 8444, the mesh coordinator's port, for the same two names with the same default deny (`onemindd relay init --control-listen`, on by default), and the relay plan says to open TCP 443 and 8444 on the relay machine.
