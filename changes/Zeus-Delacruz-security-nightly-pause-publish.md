---
pr: 2388
branch: Zeus-Delacruz/security-nightly-pause-publish
---
Scheduled security-nightly builds now publish with the staged rollout paused, so a nightly release reaches no box until it has passed the R530 proof and is resumed by hand (a dispatch with `rollout_version`). Before, a scheduled run has no inputs, so `rollout_paused` read as false and run 49131963219 published 0.1.20261213123020 to every box at once. A dispatched build keeps the `rollout_paused` it is given, and pausing or resuming a published release works as before.
