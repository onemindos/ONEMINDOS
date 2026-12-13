---
pr: pending
branch: Zeus-Delacruz/fix-install-sh-k3s
---
Debian install: the k3s Secrets rewrite no longer trips over k3s updating its own node-password Secret. Each Secret is rewritten on its own (on a Conflict it is read again and replaced again, up to six times with a short backoff), and the install then reads the k3s datastore and fails unless every live Secret carries the encryption envelope (H-12, #2398).
