---
pr: pending
branch: Zeus-Delacruz/relay-link-nm
---
The box can dial out to the owner's own relay on NetworkManager boards too (the Dell boxes): the saved WireGuard link is handed to NetworkManager's own WireGuard support at boot, and a check every minute brings a quiet link up again so a relay whose address changed is found again, waiting longer after each failed try (1 to 30 minutes). The private key stays in its own file and NetworkManager's 0600 runtime keyfile; it never reaches a command line, the environment, a log or the connection listing.
