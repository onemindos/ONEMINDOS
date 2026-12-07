---
pr: 1844
branch: fix/release-preflight-1
---
Security nightly: the first signed release no longer fails in its publish job. The tuf job copied every `.json` in the TUF repo into the metadata artifact, including each board's SBOM (`.spdx.json`) and CVE report (`.cve-report.json`) that `tuf-repo.py build` puts there as targets. The publish job then passed those files twice to `gh release create`, once from the release folder and once from the metadata, and GitHub refuses a second asset of the same name. The release would have failed after its tag was already pushed. The metadata artifact now holds only the TUF metadata (the numbered roots, root, targets, snapshot and timestamp). Found by the release preflight rehearsal (publish steps run against a stand-in gh). `test/unit/test_nightly_publish_assets.py` runs the two steps as written and fails on any repeated or missing asset.
