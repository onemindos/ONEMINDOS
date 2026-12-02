---
pr: pending
branch: codex/i25-relay-wireguard
---
Add the fixed WireGuard link for the owner's relay and site-to-site links (NETWORKING.md §4.4, CORE-NET-7): plain kernel WireGuard set up by systemd-networkd, not wg-quick and not the mesh. `onemindd relay link key` makes this side's key once (0640 root:systemd-network, never written into a config), `onemindd relay link set` saves and renders the `.netdev`/`.network` pair (the hub dials out with keepalive 25, the relay listens), a boot unit renders the saved link into /run/systemd/network on the read-only image, and `onemindd relay status` now shows the link's last handshake age, endpoint and traffic from `wg show`. The image gains wireguard-tools from Debian main (0.32 MB) for `wg show` only. NetworkManager boards are refused with the reason.
