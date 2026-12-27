---
pr: pending
branch: wo/55-image-worker-agent
---
A joined worker built from the image can run the hub's Kubernetes agent instead of its own empty server. Nothing changes yet: the new service k3s-agent.service stays skipped until the settings file /data/onemind/etc/k3s-agent.yaml exists, and no program writes that file. When it does exist on a worker, the next restart moves the worker's old, empty server to /data/onemind/k3s-recovery (never deleted) and starts the agent, which waits for the hub as long as it takes. If an app lives in the old server, nothing moves and the console says why. Removing the file and restarting brings back an empty server. The heartbeat calls such a worker ready only when its own app engine answers. The design for workers that run apps is now in docs/architecture/WORKERS-RUN-APPS.md.
