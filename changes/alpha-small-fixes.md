---
pr: pending
branch: alpha/small-fixes
---
Two small alpha fixes. The desktop release workflow now builds the built-in mesh client (onemind-meshd) for each desktop platform and bundles it into the app (a universal binary on macOS), so the same Apple signing and notarization and the same Windows signing cover it; before, the release builds shipped without it. The phone app now sends an Idempotency-Key header with every SSH session report so a retried report is recorded once. The NS1 and F15 battery flakes and the F08 end-to-end step were checked: NS1 and F15 are already fixed on main, and no race was found in F08.
