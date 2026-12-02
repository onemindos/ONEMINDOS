---
pr: pending
branch: codex/G9-phone-ssh
---
Owner terminal on the phone (G9): a Terminal screen under Me for owners. It makes an Ed25519 key on the phone, locks it behind fingerprint or face in the secure store, asks the box to trust it through an ssh.key.add approval that waits in Needs you, dials only the box's mesh name, and reports each session to the audit log through a new owner-only POST /v1/ssh/sessions. The SSH engine itself is a seam with no engine plugged in yet, so the screen says so and never connects until one is chosen.
