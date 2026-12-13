---
pr: pending
branch: Zeus-Delacruz/fix-2341-kit-handoff-followups
---
The setup-kit disk key step (#2341) now keeps the disk header tidy and safer: each restart before setup replaces the previous unsaved handoff key instead of adding slots (the first boot's key is always kept), it asks the gateway again before handing a key off and wipes it if setup finished meanwhile, it trusts only an answer from the gateway's own listener, and its sandbox allows the kernel crypto sockets cryptsetup needs. QEMU battery cases K1–K2 are pre-registered for it.
