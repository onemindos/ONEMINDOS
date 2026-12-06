---
pr: pending
branch: alpha/blk-os
---
Four fixes from the alpha lab box that blocked daily use. Apps can install again: the gateway's AppArmor profile now lets it run the k3s kubectl that k3s extracts under /var/lib/rancher/k3s (433 refusals before), and a new first-boot check (F41) fails on any refusal. The map packs list and the About page no longer answer 500: first boot makes /data/onemind/maps and /data/onemind/firstboot reachable for the gateway on every boot (old boxes are repaired), the gateway answers a clear 503 or treats the folder as a real box, and the Map screen keeps Map data with Try again when the list fails. A Proxmox VM from the recipe gets a real display, so the six-digit box code is visible in the noVNC console, and the box code also goes to a serial system console when the owner opted in (#1724).
