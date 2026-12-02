---
pr: pending
branch: codex/i10-index-freshness
---
Search now hears record changes. A record app's change event marks that one record dirty and the next search re-reads only that file, so an edited note title is searchable at once without a stat walk of every record file. The full walk still runs at start-up and every 10 minutes, so an event the bus dropped is fixed by the timer.
