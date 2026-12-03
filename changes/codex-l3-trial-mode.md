---
pr: pending
branch: codex/l3-trial-mode
---
Trial mode (Lane L3). A box that first booted from a trial image (a VM download of the real OS) now says so. At first boot onemind-firstboot writes a small flag file when onemind.conf on the ESP (or its .applied copy) has trial = yes, or the kernel command line has onemind.trial=1; the file is written once and a factory reset marks the box again from the same source. The gateway is told where the flag is (ONEMIND_TRIAL_FILE in gateway.env) and GET /v1/os/about gains a trial field (null on a real box). The dashboard shows a Trial box pill on every screen only when the hub says so; it explains the trial, links the existing factory reset (still needs the typed phrase and the owner approval) and says honestly that box export to a real box is not built yet. No fake data: demo mode, a real box and a refused question show nothing.
