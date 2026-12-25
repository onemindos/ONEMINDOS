---
pr: pending
branch: wo/56-gate-agent-check
---
After an update, a worker that runs the hub's Kubernetes agent is now judged by a check of its own (onemind-agent-check). Before, the health gate looked for a cluster on the machine itself, so it would have turned away every update on such a worker. The new check wants the machine's own services healthy on this boot, and the hub's cluster to show the machine ready. If only the second part fails, it asks the hub: when the hub answers, the image is bad and goes back for good; when the hub is silent, the gate waits, up to its usual 15 minutes, and then goes back but marks it as the environment, so the update is offered again up to three times. A silent hub never lets an update through. No machine changes today: the check is used only when the settings file /data/onemind/etc/k3s-agent.yaml exists, and no program writes it yet. Hubs and edges are judged exactly as before.
