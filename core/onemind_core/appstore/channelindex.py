# SPDX-License-Identifier: Apache-2.0
"""The signed catalogue release's index.json decides whether a channel app may be installed (second review N-03).

A channel release (sdk/tools/catalogue-build, verified and unpacked by internal/update/catalog.go) leaves the
committed scan.json out, so for a channel app the box's own scan (boxscan.py) is the only scan record. That scan
re-checks CVEs, secrets and malware, but not what else the nightly CI gate judged: the cosign signature check, the
smoke test, the manifest and pinning checks, the licence. catalogue-build therefore marks an app the gate failed
for one of those reasons "withdrawn" in the signed index, with the reason, and this module refuses to install or
update a channel app whose index entry is withdrawn or incompatible. It also reads the per-image CI observation
itself, so a release built before that rule still cannot pass a failed signature or smoke test to the box.

An app from the image's own apps folder, a community source or a custom repository is not a channel app; its own
scan record decides (scan.py). A channel app whose release has no readable index.json, or whose id the index does
not list, is refused: catalog.go never activates such a release, so it means the folder was changed by hand.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from pathlib import Path

from ..catalog import AppEntry
from ..errors import ApiError

log = logging.getLogger("onemind.appstore.channelindex")

INDEX = "index.json"
MAX_BYTES = 8 << 20
INSTALLABLE = ("listed", "deprecated")  # withdrawn and incompatible are refused; an unknown state too
CHECKED = ("app.install", "app.update")


def _count(value: object) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else 0


def release_of(channel_dir: Path | None, app: AppEntry) -> Path | None:
    """The channel release folder an app was loaded from, or None for an app that is not a channel app."""
    if channel_dir is None or type(app) is not AppEntry:
        return None
    try:
        releases = (channel_dir / "releases").resolve()
        here = app.dir.resolve()
    except OSError:
        return None
    if not here.is_relative_to(releases) or here.parent.name != "apps":
        return None
    return here.parent.parent


def read_index(release: Path) -> dict | None:
    path = release / INDEX
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_BYTES:
            return None
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        log.warning("ignoring %s: %s", path, exc.__class__.__name__)
        return None
    return doc if isinstance(doc, dict) and isinstance(doc.get("apps"), dict) else None


def channel_problem(channel_dir: Path | None, app: AppEntry) -> str | None:
    """Why the signed index says this channel app may not be installed now, or None."""
    release = release_of(channel_dir, app)
    if release is None:
        return None
    index = read_index(release)
    if index is None:
        return f"app {app.id!r} comes from the catalogue channel, but its release has no readable {INDEX}"
    entry = index["apps"].get(app.id)
    if not isinstance(entry, dict):
        return f"app {app.id!r} is not listed in the signed catalogue {INDEX}"
    state = entry.get("state")
    if state not in INSTALLABLE:
        reason = str(entry.get("reason") or "")[:300]
        return f"app {app.id!r} is {state!s} in the signed catalogue" + (f": {reason}" if reason else "")
    images = [i for i in entry.get("images") or [] if isinstance(i, dict)]
    for img in images:
        if (img.get("provenance") or {}).get("cosign") == "failed":
            return f"app {app.id!r}: the catalogue's cosign verify of {img.get('ref')!s} failed (possible tampering)"
    seen = [o for o in (i.get("ci_observation") for i in images) if isinstance(o, dict)]
    for obs in seen:
        if obs.get("smoke") not in (None, "pass", "skipped"):
            return f"app {app.id!r} failed the catalogue's smoke test ({obs.get('smoke')!s})"
        if _count(obs.get("clamav")) or _count(obs.get("secrets")):
            return f"app {app.id!r}: the catalogue scan found malware or secrets"
    if any(o.get("result") == "fail" for o in seen) and not any(_count(o.get("critical_fixable")) for o in seen):
        # A fail that a fixable CRITICAL does not explain is something the box scan does not re-check.
        return f"app {app.id!r} failed the catalogue's CI gate for a reason this box does not re-check"
    return None


class ChannelIndexCheck:
    """An ActionService.app_checks hook: runs at request and again at approve (the release may change between)."""

    def __init__(self, channel_dir: Callable[[], Path | None]):
        self.channel_dir = channel_dir

    def __call__(self, action_type: str, params: dict, app: AppEntry, phase: str) -> None:
        if action_type not in CHECKED:
            return
        problem = channel_problem(self.channel_dir(), app)
        if problem:
            raise ApiError(409, "stale_precondition", problem, reason="catalogue_withdrawn")
