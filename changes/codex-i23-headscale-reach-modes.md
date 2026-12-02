---
pr: pending
branch: codex/i23-headscale-reach-modes
---
Make the Headscale config safe for every reach mode (lan, relay, direct). The mesh relay (DERP) no longer advertises the hub's LAN address to devices away from home: lan keeps the LAN address, relay advertises none so devices use the control name through the owner's relay, and direct uses the owner's public address when given (`install.sh --reach`, `--public-addr`; first boot reads the same from its state). A mirror of Headscale's own server_url safety check refuses, at render time and with the reason, a control name Headscale would refuse at start; the control-on-:443 case stays an expected failure until the founder picks a control name (dive-mesh R1). hub.onemind.internal now resolves on the mesh through Headscale's extra-records file, the deprecated ephemeral-timeout key moved to its new place, and the image build runs `headscale configtest` on the config of every reach mode.
