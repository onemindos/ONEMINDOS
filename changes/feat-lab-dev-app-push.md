---
pr: pending
branch: feat/lab-dev-app-push
---
Lab boxes: `scripts/lab-dev.sh app <host> apps/<id> [--image FILE.tar]` runs an app from a checkout as a throwaway side copy in its own `labdev-<id>` namespace with empty data. It skips the owner's approval and the image scan for that copy only; the gateway's install sandbox still checks it. `undo` and every boot (`onemind-labdev-clean.service`) remove the copies and the images they imported, and the DEV strip shows "app copy" meanwhile.
