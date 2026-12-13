---
pr: pending
branch: fix/f6-secrets-status-wait
---
The first-boot check F6 (Secrets encrypted at rest, H-12) no longer fails at random when k3s is slow to answer (#2395): k3s reports "Encryption Status: Enabled" only once its server core is up and the node carries its encryption-hash annotation, which k3s writes in a background loop after the node registers, so F6 now asks again every 2 seconds for at most 120 seconds (pre-registered as CRITERIA-FIRSTBOOT section 54). The check stays as strict: a box with encryption off still fails, and the datastore must still hold the encrypted envelope and never the plain value. F6's result now shows the real k3s status text and how many tries it took; before, it showed only the echoed command.
