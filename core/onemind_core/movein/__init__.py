# SPDX-License-Identifier: Apache-2.0
"""Move to OneMind (registry id `move-in`): bring a person's life over with honest progress.

Design: Codex-OneMind research/ONEMIND-EXPERIENCE.md §4 (founder decisions 2026-12-02, 1:05 PM ET).
Not the `migrate` feature, which moves Kubernetes apps from a cluster onto the box.

Rules this package keeps, each with a test in core/tests/test_move_in.py:
- **Three real numbers per kind.** `found` (what the source holds), `verified` (stored on the box and
  read back with a matching SHA-256), `in_verified_backup` (stored before a backup snapshot that later
  passed a restore check). A number moves only when the box confirms it.
- **Never deletes at the source.** There is no delete path here at all. Clean-up is a guide the person
  follows in the company's own app, and it stays locked until every found item is in a verified backup.
- **Trial box:** works with a banner; clean-up stays locked.
- **Nothing dropped silently:** an entry that cannot come over is kept as an item with its reason.
"""
