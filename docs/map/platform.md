# Platform

Generated from `docs/map/features.json` by `scripts/featuremap.py`. Do not edit by hand.

| Feature | What | Status | Reach | Proof | Refs | Gap |
|---|---|---|---|---|---|---|
| Backups | Status, run, verify, list snapshots and request a restore for the box's backups; writes wait for an owner. | works | onemind backup status\|run\|verify\|snapshots\|restore; API /v1/backups | go test ./internal/backup/ (passes); core/tests/test_backups.py | cmd/onemind/cli/backup.go, internal/backup/, core/onemind_core/backups/ | Per-destination backup status is a noted follow-up. |
| Firewall | Show what is open and to whom; ask to open a port to the LAN or mesh, then confirm or remove it. | works | onemind firewall show\|allow\|confirm\|remove | go test ./internal/firewall/ (passes); core/tests/test_firewall_allow.py | cmd/onemind/cli/firewall.go, internal/firewall/, core/onemind_core/fwallow.py | - |
| App store | Install apps from sources through the gateway, with image scanning and approval. | partly | onemind apps; dashboard Market | core/tests/test_appstore.py, test_appstore_security.py (present; not re-run for this row) | core/onemind_core/appstore/, cmd/onemind/cli/apps.go | Market 2.0: installs that need no hand-managed images. |
