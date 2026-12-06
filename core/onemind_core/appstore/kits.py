# SPDX-License-Identifier: Apache-2.0
"""Market 3.0 task 13: a kit is a catalogue entry that names several apps (apps/_bundles/<id>/bundle.json).

Reading a kit installs nothing. It lists each member app with what this box knows (in the catalogue, installed,
its tier and risk level). Members are installed either one by one (each its own app.install that waits for an
owner) or together under one approval with kit.install (kitinstall.py). Members the catalogue does not hold are
shown as missing; a kit file that is not valid is skipped and named.
"""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime
from pathlib import Path

from ..catalog import APP_ID_RE, AppEntry

log = logging.getLogger("onemind.appstore")
KIT_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")
MAX_KIT_BYTES = 64 * 1024


def read_kits(apps_dir: Path) -> tuple[dict[str, dict], list[str]]:
    """Every valid kit file by id, and the ids of the folders whose kit file was refused."""
    kits: dict[str, dict] = {}
    bad: list[str] = []
    root = apps_dir / "_bundles"
    if not root.is_dir():
        return kits, bad
    for folder in sorted(p for p in root.iterdir() if p.is_dir()):
        file = folder / "bundle.json"
        if not file.is_file():
            continue  # a folder with only a README is not a kit yet
        try:
            if file.stat().st_size > MAX_KIT_BYTES:
                raise ValueError("too large")
            doc = json.loads(file.read_text(encoding="utf-8"))
            apps = doc["apps"]
            if doc["id"] != folder.name or not KIT_ID_RE.match(doc["id"]) or not isinstance(doc["name"], str):
                raise ValueError("id")
            if not isinstance(apps, list) or not apps or len({a["id"] for a in apps}) != len(apps):
                raise ValueError("apps")
            if not all(isinstance(a, dict) and isinstance(a["id"], str) and APP_ID_RE.match(a["id"]) for a in apps):
                raise ValueError("app id")
        except (OSError, ValueError, KeyError, TypeError) as exc:
            log.warning("kit %s refused: %s", folder.name, exc)
            bad.append(folder.name)
            continue
        kits[doc["id"]] = doc
    return kits, bad


def view(doc: dict, catalog: dict[str, AppEntry], statuses: dict[str, str], visible, describe, now: datetime) -> dict:
    members = []
    for m in doc["apps"]:
        app: AppEntry | None = catalog.get(m["id"])
        if app is not None and not visible(m["id"]):
            app = None
        row = {"id": m["id"], "optional": m.get("optional") is True, "why": str(m.get("why") or ""),
               "in_catalog": app is not None, "status": statuses.get(m["id"], "not_installed"),
               "tier": app.manifest_tier if app else None, "risk": None, "installable": False}
        if app is not None:
            risk = describe(app, now)
            row["risk"], row["installable"] = risk["level"], bool(risk["approvable"])
        members.append(row)
    required = [r for r in members if not r["optional"]]
    return {"id": doc["id"], "name": doc["name"], "description": str(doc.get("description") or ""),
            "profiles": sorted((doc.get("profiles") or {}).keys()), "apps": members,
            "ready": all(r["installable"] or r["status"] == "installed" for r in required)}
