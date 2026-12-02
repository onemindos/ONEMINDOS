---
pr: pending
branch: codex/x9-vault-import
---
Passwords into the Vault from a Chrome, Edge, Google Password Manager, Apple Passwords, Bitwarden or 1Password CSV export, as part of Move to OneMind. The device seals the export to the box key in parts; the box opens it in memory, never writes it to a file and overwrites the opened buffer once read. One owner request (POST /v1/vault/imports) carries only the count, the entry names and a keyed fingerprint; the passwords stay encrypted in staging until the owner approves with the usual step-up, and all entries are added in one transaction or none. A second import never overwrites an entry. Rows that cannot come over (cards, secure notes, passkey-only entries, entries too long for the Vault) stay in the source with their reason. With a Move to OneMind job, the passwords count as verified only after they were read back from the Vault, and they reach "in a verified backup" with the gateway database's system unit.
