---
pr: pending
branch: codex/fr3-gateway-rbac
---
Final review 2 (C-01): the image's gateway no longer holds the built-in admin role in every namespace. Its k3s manifest is now the hardened identity of the developer install (deploy/k8s/gateway-rbac.yaml, H-03): cluster-wide only app namespaces and the per-app binding, onemind-app-deployer inside each app-* namespace, the scanner's onemind-scan, node join tokens, and the admission fence. Its token is a 24-hour bound token renewed every 6 hours (onemind-gateway-kube.timer), which also removes the old admin binding and never-expiring token Secret and binds the per-app role in app namespaces made before. The app role gains what stop and start, cold backups, restores, browser close, update revert and backup hooks call (scale, revision history read, pods/exec), on both installs. A unit test pins the rules and fails when the image and developer files differ.
