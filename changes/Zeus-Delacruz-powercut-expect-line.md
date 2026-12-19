---
pr: pending
branch: Zeus-Delacruz/powercut-expect-line
---
The power-cut smoke test no longer fails by mistake when the box's "already configured" line reaches the test in two pieces. It now waits for the whole line before reading the node id, as the recovery checks already do. Part of epic #2454.
