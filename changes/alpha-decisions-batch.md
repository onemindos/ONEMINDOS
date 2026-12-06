---
pr: pending
branch: alpha/decisions-batch
---
Two founder decisions of 2026-12-06. The box CA now vouches only for the box's own LAN subnet (read from the interface with iproute2, else the /24 around its address, never wider than its RFC 1918 block) plus the mesh ranges, instead of every private range; a box that later moves to another network keeps being served and paired by name, and the CA is never silently widened (CAs made since #1720 keep all private ranges until a CA rotation). The WK-1 WebKit ratchets in ui-quality become informational, so neither a stalled nor a healthy CI WebKit turns the webkit job, visual-recheck or merge-gate red, while every other WebKit test still gates.
