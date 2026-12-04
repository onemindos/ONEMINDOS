---
pr: 1658
branch: train/core-2
status_rows: []
---
Files upload no longer fails when the hub answers the create step with a pace limit (429 with Retry-After): it waits and asks again up to three times, as the chunk step already did. Found in the golden-path Files spec, where a busy desktop used up the owner's read budget.
