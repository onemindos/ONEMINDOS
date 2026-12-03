---
branch: codex/i26-mtr-check-connection
pr: pending
---
"Check my connection": the Network screen and `onemind network check` run ten probes from the box to an address or name (default 1.1.1.1) and show every hop with the loss at each, in plain words, or say clearly when the box has no network. The image adds mtr-tiny; the host service runs it in its own sandboxed unit with only raw-socket permission.
