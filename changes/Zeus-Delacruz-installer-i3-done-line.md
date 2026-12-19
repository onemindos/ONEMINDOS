---
pr: pending
branch: Zeus-Delacruz/installer-i3-done-line
---
The installer battery's I3 step now waits for the whole "done" line, and for the whole read-back byte count, before it judges them. The image schedule run on 18 December read the "done" line while it was still arriving ("role=hu"), so I3 failed even though the read-back sha matched. This is the same serial race #2439 fixed for I5. The I3 check itself is unchanged.
