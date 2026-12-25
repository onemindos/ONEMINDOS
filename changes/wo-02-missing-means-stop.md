---
pr: pending
branch: wo/02-missing-means-stop
---
A missing part of the gateway now counts as stopped. Before one of the owner's rules may approve a request, the gateway checks safety facts such as "are the agents stopped" and "does the owner have a passkey". If the part that should answer was missing or answered nothing, that used to be read as safe, and a rule could approve the request. Now it is read as stopped, paused, locked out or no passkey, and without the permission engine no rule approves anything: the request waits for a person. No way to reach this was found on a normally started gateway. This also brings in the permission rules proof: the 30 rules checked over 48,168,960 combinations, with its tests and two reports.
