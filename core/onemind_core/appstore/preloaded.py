# SPDX-License-Identifier: Apache-2.0
"""Starter apps whose images ship inside the OS image: the offline install plan and the release scan rule.

Alpha worklist item 9 (founder 2026-12-06: "ship more with the image so it is 100% offline"). The image build
(os/rootfs/fetch-starter-images.py) writes /usr/lib/onemind/starter-images/: one OCI archive per image of each app
in os/rootfs/starter-apps.txt, for this board's CPU, and index.json describing them. k3s imports the archives at
every start (k3s.service links them into /data/k3s/agent/images), so a pod that pins one of those digests starts
with nothing pulled. Plain-language guide: docs/learning/offline-starter-apps.md.

Two things here read index.json; neither runs, downloads or approves anything:

1. **The install plan says "installs offline"** when every image the app's manifests pin (lifecycle.plan_images)
   is in the index for the CPU the app will run on and its archive is on the slot. The facts go in
   `plan.offline` and a warning line on the approval card. They are not hashed into plan_sha256: they describe
   the box, not what the owner approves.

2. **The release scan rule.** An approval normally needs a passing scan at most 7 days old (scan.py). A box with
   no internet cannot rescan, so a shipped app would be refused forever once its scan ages. For an app whose
   images are ALL preloaded, the scan the image shipped for exactly those digests (index.json `apps[].scan`,
   copied from apps/<id>/scan.json at build time and signed with the image) is used like this:
   - it was at most 7 days old on the release date (index.json `released_at`, the commit time): it is valid for
     this release, the 7-day rule anchored at the moment the release was signed;
   - otherwise the approval card shows the scan date, and the owner, in person, types the app id
     (`accept_scan`) to install with that scan. A standing approval never covers it;
   - an on-box rescan still runs first whenever the box has a scanner (boxscan.py); a fresh box result wins
     (scan.pick_scan), and a failed scan, a malware hit, a blocked tier or a KEV CVE are never lifted;
   - none of this applies to an image that would be downloaded: those keep the strict 7-day rule.
"""

from __future__ import annotations

import json
import logging
import re
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ..filesig import cache_signature
from ..scan import MAX_AGE, MAX_FUTURE_SKEW
from .imagescan import host_arch

log = logging.getLogger("onemind.appstore.preloaded")

DEFAULT_INDEX = Path("/usr/lib/onemind/starter-images/index.json")
INDEX_VERSION = 1
MAX_INDEX_BYTES = 1024 * 1024
DIGEST_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
FILE_RE = re.compile(r"^[a-z0-9][a-z0-9.-]{0,200}\.tar$")
APP_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")


def digest_name(ref: str) -> str | None:
    """`<registry>/<repository>@sha256:<digest>` for a digest-pinned ref, normalised as the container runtime
    (and os/rootfs/fetch-starter-images.py) does; None for a ref that pins no digest."""
    if "@" not in ref:
        return None
    name, digest = ref.rsplit("@", 1)
    if not DIGEST_RE.match(digest):
        return None
    if ":" in name.rsplit("/", 1)[-1]:
        name = name.rsplit(":", 1)[0]
    parts = name.split("/")
    if len(parts) > 1 and ("." in parts[0] or ":" in parts[0] or parts[0] == "localhost"):
        registry, repo = parts[0], "/".join(parts[1:])
    else:
        registry, repo = "docker.io", name
    if registry in ("docker.io", "index.docker.io"):
        registry = "docker.io"
        if "/" not in repo:
            repo = "library/" + repo
    return f"{registry}/{repo}@{digest}"


def _ts(raw: object) -> datetime | None:
    if not isinstance(raw, str):
        return None
    try:
        ts = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
    return ts if ts.tzinfo is not None else None


@dataclass(frozen=True)
class ShippedApp:
    images: frozenset[str]  # digest names
    scanned_at: datetime


@dataclass(frozen=True)
class PreloadedIndex:
    arch: str
    released_at: datetime | None
    folder: Path
    images: dict[str, tuple[str, int]]  # digest name -> (archive file name, bytes)
    apps: dict[str, ShippedApp]


def parse_index(doc: object, folder: Path) -> PreloadedIndex | None:
    """index.json read strictly: anything malformed means "nothing is preloaded" (never a guessed image)."""
    if not isinstance(doc, dict) or doc.get("version") != INDEX_VERSION or not isinstance(doc.get("arch"), str):
        return None
    released = doc.get("released_at")
    released_at = _ts(released) if released is not None else None
    if released is not None and released_at is None:
        return None
    images: dict[str, tuple[str, int]] = {}
    for img in doc.get("images") or []:
        if not isinstance(img, dict):
            return None
        name, file, size = digest_name(str(img.get("ref", ""))), img.get("file"), img.get("bytes")
        if (name is None or name != img.get("name") or not isinstance(file, str) or not FILE_RE.match(file)
                or not isinstance(size, int) or isinstance(size, bool) or size <= 0):
            return None
        images[name] = (file, size)
    apps: dict[str, ShippedApp] = {}
    for app in doc.get("apps") or []:
        if not isinstance(app, dict) or not isinstance(app.get("id"), str) or not APP_RE.match(app["id"]):
            return None
        refs = app.get("images")
        scan = app.get("scan")
        names = {digest_name(str(r)) for r in refs} if isinstance(refs, list) and refs else {None}
        if None in names or not names <= images.keys() or not isinstance(scan, dict):
            return None
        scanned_at = _ts(scan.get("scanned_at"))
        if scan.get("result") != "pass" or scan.get("malware") != 0 or scanned_at is None:
            return None  # the build only ships passing, malware-counted scans; anything else is not from it
        apps[app["id"]] = ShippedApp(frozenset(n for n in names if n), scanned_at)
    return PreloadedIndex(doc["arch"], released_at, folder, images, apps)


class Preloaded:
    """This box's preloaded starter images (index.json on the read-only slot), read once per file change."""

    def __init__(self, path: Path | None = DEFAULT_INDEX, arch: Callable[[], str] = host_arch):
        self.path, self._arch = path, arch
        self._lock = threading.Lock()
        self._cached: tuple[tuple, PreloadedIndex | None] | None = None
        self._warned = False

    def index(self) -> PreloadedIndex | None:
        if self.path is None:
            return None
        try:
            st = self.path.stat()
        except OSError:
            return None  # an image built without starter images (or a dev box): nothing is preloaded
        sig = cache_signature(st)
        with self._lock:
            if sig is not None and self._cached is not None and self._cached[0] == sig:
                return self._cached[1]
        idx = None
        try:
            if st.st_size <= MAX_INDEX_BYTES:
                idx = parse_index(json.loads(self.path.read_text(encoding="utf-8")), self.path.parent)
        except (OSError, ValueError):
            idx = None
        if idx is not None and idx.arch != self._arch():
            idx = None  # an index for another CPU names nothing this box can run
        if idx is None and not self._warned:
            log.warning("%s is unreadable, malformed or for another CPU; no app counts as preloaded", self.path)
            self._warned = True
        with self._lock:
            self._cached = (sig, idx) if sig is not None else None
        return idx

    def _present(self, idx: PreloadedIndex, name: str | None) -> int | None:
        """The archive's size when `name` is preloaded and its archive is on the slot, else None."""
        hit = idx.images.get(name or "")
        if hit is None:
            return None
        try:
            return hit[1] if (idx.folder / hit[0]).stat().st_size == hit[1] else None
        except OSError:
            return None

    def facts(self, app_id: str, images: list[str], now: datetime, arch: str | None = None) -> dict | None:
        """`plan.offline` for an install or update of `app_id` running `images` on a machine of CPU `arch` (None =
        the hub), or None when this image ships no starter images at all."""
        idx = self.index()
        if idx is None:
            return None
        other_cpu = arch is not None and arch != idx.arch
        sizes = [None if other_cpu else self._present(idx, digest_name(ref)) for ref in images]
        offline = bool(images) and all(s is not None for s in sizes)
        out: dict = {"installs_offline": offline, "images": len(images),
                     "images_on_box": sum(s is not None for s in sizes), "bytes": sum(s or 0 for s in sizes)}
        shipped = idx.apps.get(app_id)
        if offline and shipped is not None and shipped.images == {digest_name(r) for r in images}:
            age = now - shipped.scanned_at
            valid = (idx.released_at is not None and -MAX_FUTURE_SKEW <= idx.released_at - shipped.scanned_at <= MAX_AGE)
            out["scan"] = {
                "source": "release",
                "scanned_at": shipped.scanned_at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "age_days": max(age // timedelta(days=1), 0),
                "released_at": idx.released_at.strftime("%Y-%m-%dT%H:%M:%SZ") if idx.released_at else None,
                "valid_for_release": valid,
                "needs_confirm": not valid,
            }
        return out


def plan_warnings(facts: dict | None, name: str) -> list[str]:
    """The approval card's lines for `plan.offline` (empty when nothing is preloaded or the app downloads)."""
    if not facts or not facts.get("installs_offline"):
        return []
    lines = [f"Installs offline: every image {name} runs ships with this OS ({facts['bytes'] / 1e6:.0f} MB), "
             "so nothing is downloaded."]
    scan = facts.get("scan")
    if scan:
        when = f"scanned {scan['scanned_at'][:10]} ({scan['age_days']} days ago)"
        if scan["valid_for_release"]:
            lines.append(f"Security scan: shipped with this OS release, {when}; valid for this release.")
        else:
            lines.append(f"Security scan: shipped with this OS release, {when}, more than 7 days before the "
                         "release. Approving asks you to confirm that scan date.")
    return lines
