---
pr: pending
branch: Zeus-Delacruz/f39-waits-for-settle
---
The power-cut test of a damaged image store (F39) no longer fails by mistake. It now waits, for at most 15 minutes, until the box has finished the k3s setup that the case before it started, and only then makes the damage. Before, that setup could still mark itself as finished after the damage, so the next start rightly skipped the repair the test looks for. A setup that failed, was skipped or never ended fails the test before anything is damaged. Test code only.
