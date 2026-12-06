---
pr: pending
branch: alpha/starter-apps
---
Four starter apps now install with no internet: memos, vikunja, adguard-home and ntfy (about 147 MB on amd64). The image build fetches their container images for the board's CPU, checks every byte against the pinned digest, and k3s loads them at start from the image, the way it loads its own air-gap images. The install plan says "Installs offline". For these preloaded apps the scan shipped with the OS release counts for that release when it was fresh on the release date; otherwise the owner confirms the scan date by typing the app id (dashboard dialog, onemind actions approve --accept-scan). Downloaded images keep the strict 7-day scan rule. QEMU check F47 installs memos offline.
