---
pr: pending
branch: train/lanes-mp
---
Fixes the three failures on the Map, phone, agents train. The one-time dialogs (new API token, invite code) end with a Done button instead of a second Close next to the corner close icon, as the Files share dialog already does. Files gets a History view for each file in the dashboard and on the phone, listing the earlier copies from `GET /v1/files/versions` with an honest empty state; the dashboard can restore one beside the original, the phone shows them read only. The golden-path suite now runs the first-owner setup spec (04) in its own `landing` project after the rest, because once a household account exists a Files share approval needs fresh proof that a headless browser cannot give.
