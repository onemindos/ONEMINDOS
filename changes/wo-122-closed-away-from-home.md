---
pr: pending
branch: wo/122-closed-away-from-home
---
Away from home, the hub closes its doors. On images that use NetworkManager every network card starts closed and opens when a connection with the home mark, or with no mark, comes up on it, so every box in use today answers at home exactly as before. On a network marked away (connection.zone away) nothing in the same network can reach the box or an app on it, over IPv4 or IPv6, except the mesh's own port and basics such as ping, and the box no longer announces its name or its services there. The mesh itself is unchanged. A mark that cannot be read counts as away and the system log says so. Restarts of the firewall, of NetworkManager and of the box keep the card closed. An update that would leave a connected home network closed goes back by itself. GET /v1/network and "onemind network show" say for each connection whether it is home or away and whether its doors are open. Images that use networkd close nothing.
