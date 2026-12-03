---
pr: 1644
branch: train/market
---
The Market 3.0 train: tasks 2 to 12 in one branch so they share one CI run. Each merged branch keeps its own fragment. Train fixes: the re-check's SBOM ConfigMap in onemind-scan is now created right after its Job and owned by it (an ownerReference with the Job's uid, blockOwnerDeletion false), so Kubernetes removes it with the Job; the gateway still has no delete on ConfigMaps, and the delete call that could never succeed is gone. The shared app.needs_attention alert goes to owners and adults for both causes (drift and re-check), now pinned by a test.
