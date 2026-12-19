---
pr: pending
branch: Zeus-Delacruz/installer-i5-line-race
---
The USB installer test (I5) no longer fails on a healthy box when the serial console line arrives in two pieces: it now waits for the whole first-boot line ("source=esp") before checking it, instead of reading a cut-off "source=es".
