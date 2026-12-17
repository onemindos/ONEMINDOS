---
pr: 2397
branch: fix/f6-secrets-status-wait
---
F6 now gives k3s up to 120 seconds to answer its secrets-encryption status check (#2395, H-12, CRITERIA-FIRSTBOOT section 65). It requires a successful command with exactly one unambiguous Enabled status line and reports the exit code, attempt count and actual status output. F6 also requires successful Secret creation, readback and deletion, an AES-CBC envelope in the datastore, and zero plaintext hits.
