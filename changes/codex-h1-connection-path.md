---
pr: pending
branch: codex/h1-connection-path
---
Desktop app, Lane H1: the app reaches a box over the home network or the box's mesh address and shows which one with a badge. The join link's away address is saved as the box's mesh address. In Auto the app tries the home address first and switches to the mesh when home does not answer; the owner can also fix the path to Home or Mesh. Both paths use the same client that trusts only the box CA pinned at join, so the mesh path is never trusted more than home, and nothing is sent to a box whose certificate does not match. Boxes joined without an away address keep a single path and show no badge. Rust unit tests cover the path choice and link parsing; JS tests cover the badge and choices.
