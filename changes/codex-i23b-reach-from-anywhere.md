---
pr: pending
branch: codex/i23b-reach-from-anywhere
---
Reach from anywhere switch on the box (GET and POST /v1/mesh/reach, POST /v1/mesh/reach/test): the owner picks a port forward on the home router, their own domain or their own relay. Turning it on is the owner-approved action mesh.reach.set (sensitive, step-up); turning it off applies at once. For a port forward the box asks the router itself (UPnP with upnpc, else NAT-PMP with natpmpc, both Debian 13 packages) and says plainly when the router refuses. The live test reports each piece (router, public address or carrier-grade NAT, the name devices use, the loop-back answer, the box firewall) and never claims more than a box can see of itself. The domain and relay addresses reach the desktop and phone apps as away paths that still check the box's own certificate.
