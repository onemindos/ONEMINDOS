---
pr: pending
branch: alpha/desktop-out
---
CI: the desktop release workflow uploads the installers from the folder its collect step writes them to (`out/`, not `desktop/out/`). Every run from 2026-12-02 to 2026-12-05 built the Mac, Windows and Linux installers and then failed with "No files were found", so no desktop installer was ever published. A unit test now checks that the upload path matches the collect folder.
