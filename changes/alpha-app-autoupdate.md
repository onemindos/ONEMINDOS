---
pr: pending
branch: alpha/app-autoupdate
---
App pipeline step 4: automatic app updates. A new switch on the update policy page, "Update apps automatically from the OneMind catalogue", is off by default. Turning it on creates one standing approval through the owner's step-up (the password counts under D-046), listed and revocable under Standing approvals.
- **What it covers:** catalogue updates of installed apps whose signed catalogue entry says `auto: true`. The update is filed inside the maintenance window and runs after the pre-update data snapshot.
- **Health check:** the box watches the app's pods and the manifest's health path. An update that stays unhealthy is rolled back by itself (code and settings; the data stays as it is).
- **Notifications:** one per update: updated, rolled back and why, or did not update and why.
- **What it never covers:** apps without `auto: true`, blocked tiers, failing scans, or updates the update policy holds back. Agents cannot turn it on.
- **Catalogue:** the catalogue build now carries `auto`, `health` and `dataVolumes` into `index.json`.
- **CLI:** `onemind apps autoupdate on`, `off` or `status`.
