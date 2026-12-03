---
pr: pending
branch: codex/fr2-os-upkeep-b
---
Box upkeep fixes from the second final review (rv7). A box no longer suspends on lid close, the suspend key or idle (logind drop-in, and the sleep targets are masked). logrotate is installed with its timer on, and the gate logs on the data disk are capped. The host firewall table now stays loaded when the firewall unit stops, so there is no unfiltered gap at shutdown or restart. The carrier NAT range is no longer treated as the home network, so a box behind carrier NAT does not offer its LAN ports to the ISP's other customers; mesh traffic keeps its own rules on the mesh interface.
