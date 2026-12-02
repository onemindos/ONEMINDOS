---
branch: ma/n13-bring-any-app
---
Market 3.0 task 13, bring any app and kits. An owner can plan a Compose file or a Helm chart through the same gated path as a Git repo (`POST /v1/deploy/compose/plan`, `POST /v1/deploy/helm/plan`, `onemind app deploy --compose|--helm-chart`): images are pinned by digest on the box, the sandbox rules and the on-box scan run, and the ordinary app.install waits for one owner approval (from Market 2.0 task 7, PR #1514). Kits are now catalogue entries: `GET /v1/kits`, `GET /v1/kits/{id}` and `onemind apps kits [ID]` list the apps of each kit in `apps/_bundles/<id>/bundle.json` with each member's status, tier and risk level. A kit installs nothing; each member is its own app.install request that an owner approves. Without a kit file the list is empty.
