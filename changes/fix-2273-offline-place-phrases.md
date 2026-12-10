---
pr: pending
branch: fix/2273-offline-place-phrases
---
Offline setup lookup searches complete place names and their prefixes. A search for New York can find New York City without selecting York, England. Numbered addresses and comma-separated state or country qualifiers still work with the existing offline index.
