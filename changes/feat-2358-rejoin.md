---
pr: pending
branch: feat/2358-rejoin
---
A worker or leaf can join again without erasing, for example after its hub was reinstalled: `onemind-firstboot rejoin --code-file FILE [--hub-addr IP]`, run as root on the box, sets what the last join wrote aside under /data/onemind/firstboot/left (never deleted), keeps every other file and starts the join with the new code. Codes for the other role are refused; worker to leaf and promoting a worker to hub are separate steps (founder standard D-047, #2358).
