---
pr: pending
branch: wo/146-tak-parser-completion
---
The TAK bridge test (D-032, #2410) waits for the last incoming frame to be rejected before it checks the exact counts for ignored tasking and refused messages. The first map marker can appear while the bridge is still processing the rest of the frames.
