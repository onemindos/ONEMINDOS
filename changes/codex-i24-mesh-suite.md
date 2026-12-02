---
pr: pending
branch: codex/i24-mesh-suite
---
Add the pre-registered mesh suite M-1 to M-8 next to net-2vm (`test/net/CRITERIA-MESH.md`, its hash committed before the harness). The harness `test/net/mesh_vm.py` reuses the 2-VM setup and checks that Headscale accepts the box's config in every reach mode and agrees with our safety-check mirror, that every DERP map lists only the hub's relay, that traffic still flows over that relay when direct UDP is dropped, that MagicDNS names resolve without taking over the machine's own DNS, that neither machine looks up or contacts Tailscale Inc during the whole run, that a phone-style sign-in goes through the owner's approval and removing it cuts it off, and, weekly, that the newest Tailscale client joins the pinned Headscale. The new `net-mesh` workflow has net-2vm's strictness and is informational in the merge gate like net-2vm; criteria whose feature is not merged yet report BLOCKED with the reason, never PASS.
