---
pr: pending
branch: alpha/boot-screen
---
The owner recovery menu on tty3 now starts on a box's very first boot: it waited only for the gateway, which first boot starts later by hand, so it ran beside first boot, found the box not yet configured and stayed off until the next restart. It now waits for first boot, and first boot starts it with the hub's other services (also after the setup wizard). The first-boot test of the box's own screen (F58) read every gateway answer as empty because of how it split the reply's headers from its body; the test reads the body correctly now, with no criterion changed. The rescue terminal check (F48) now sends the console's own CSRF token when it tries to start a session, so it judges the owner step-up (401 or 503) rather than the CSRF guard (403, which it now checks separately), under a new pre-registered section 52; it also finds the switch's audit line whatever the order of its fields.
