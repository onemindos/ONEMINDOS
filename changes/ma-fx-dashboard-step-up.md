---
pr: pending
branch: ma/fx-dashboard-step-up
---
Every dashboard screen now calls the hub through the shared gateway client, so the passkey, verification and box-code checks complete in place on the SMB password, maintenance windows, app passwords, recovery contacts and every other screen that used a private client. The shared client also sends the protocol header and retries a paced read. Backup, migration and media calls pass their idempotency key per call. Messages that told the owner to sign out and in again are gone, and a test fails if a page builds its own client.
