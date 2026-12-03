# Market 2.0

**Status: design proposal (2026-12-02), not yet a founder decision.** Source: `docs-map/MARKET-2.md`.

**The problem, measured:** of 82 app folders, 25 have a passing scan record, 45 fail and the rest have none. Only one passing record was under 7 days old, so a box would refuse almost every catalogue install as stale. Freshness depends on a CI bot opening a PR each day.

**The idea:** run the scan on the box, not in CI, so OneMind never hosts images or merges a rescan PR to keep the Market installable.

1. The box fetches an image by digest with `skopeo`, scans it offline (Trivy, ClamAV, signature check) and writes the scan record itself.
2. A daily timer rescans every installed app, so an app unblocks the day upstream fixes a CVE.
3. The catalogue becomes a signed list of upstream references, not image files.
4. "Bring any app" uses the same path: an image reference, a Compose file, a Helm chart or a Git repo, with one approval card and one risk level.
5. Desktop apps and browsers come from Flathub through the existing host service.

**Stays as is:** owner approval for every install, update and removal; an agent may request but never approve; nothing unscanned runs; failed updates roll back.

**Nine PR-sized tasks:** host image service, offline scan job, install by digest, daily rescan and update watcher, risk level and approval card, signed catalogue index, bring-any-app routes, browsers and desktop remotes, registry entry for every app plus sandboxed builds.

**Open calls for Zeus:** MARKET-Z1 (can a fixable critical CVE be overridden with a strong key?), Z2 (standing approvals for green updates), Z3 (which key signs the catalogue), Z4 (Google Chrome, which is proprietary).
