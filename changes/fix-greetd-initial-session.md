---
pr: pending
branch: fix/greetd-initial-session
---
The PC's own screen shows the desktop again instead of a sign-in prompt (live bug #1849, root cause found in the x86 lab on the signed release). Three settings each broke it on every PC: the screen service capped its locked memory, so the login could not load pam_systemd and the session ended at once; its sandbox left /tmp read-only, so labwc could not start Xwayland; and the browser lockdown's allowlist used a "/*" suffix that Chromium does not treat as a wildcard, so the dashboard showed "This page is blocked". A screen without a usable GPU (a virtual machine) now falls back to software rendering. The image build checks all three.
