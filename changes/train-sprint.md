---
pr: pending
branch: train/sprint
---
Final sprint train: lands train core-2 plus 20 sprint PRs together (#1663, #1665, #1666, #1668 to #1682, #1684, #1685), each with its own fragment. On top of them, `net-mesh` becomes a blocking check (founder decision 2026-12-03, D-044): its M-5 and M-9 checks prove a box sends no packet to Tailscale company servers, so a PR that changes the mesh cannot merge while that proof fails. The permission tests now run on the product default (Always ask) unless a test opts into Auto mode with the `rules_may_fire` marker, and the OpenAPI spec is regenerated from the merged gateway.

The first-boot smoke leg list now includes FB1 (recovery bundle crypto, from #1680) in the position firstboot.py runs it, after F2; the smoke summary refused a leg that ran a case it did not list.
