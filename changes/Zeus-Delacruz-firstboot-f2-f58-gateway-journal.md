---
pr: pending
branch: Zeus-Delacruz/firstboot-f2-f58-gateway-journal
---
The first-boot battery now writes the gateway's journal into the log when F2 or F58 finds the gateway not answering on 127.0.0.1:8080. Two image schedule runs (16 and 18 December) saw it refuse connections right after F1 got an answer, and their logs said nothing about why. Verdicts are unchanged, and the run's fail-fast setting is restored after the dump.
