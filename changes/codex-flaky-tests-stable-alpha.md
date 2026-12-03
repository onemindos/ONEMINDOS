---
pr: pending
branch: codex/flaky-tests-stable-alpha
---
Stable tests for the alpha. The leaf supervisor no longer records its own shutdown as a failed health check (a healthy leaf could show link down with one restart when the stop landed mid-request), the recovery tests TD1 and TD2 wait up to 60 s for the DHCP lease before reading the guest address, and the F15 tty2 login asks for its answer again if the first command is lost and now prints which waits it met. Each fix comes with a test that fails without it. The other known flaky issues were already fixed on the joined branch.
