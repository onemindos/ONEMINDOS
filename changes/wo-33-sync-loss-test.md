---
pr: pending
branch: wo/33-sync-loss-test
---
The loss test for the file sync engine (#701, #700), written before the engine: the three interfaces through which the engine will see the box, the folder and its memory, a pretend box and two pretend computers with people who edit at any moment, and a judge that finds lost files, returned files and machines that end apart. A rough engine with one fault at a time proves that the judge catches each fault. Test code only; nothing uses it yet.
