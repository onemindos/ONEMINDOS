# SPDX-License-Identifier: Apache-2.0
"""Contract §3: the open health check and GET /v1/instance."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from fastapi import Depends, FastAPI

from .. import __version__
from ..apimodels import DevLayer, Healthz, Instance, InstanceName
from ..auth import Principal
from ..context import Gateway
from ..errors import error_responses
from ..onboarding import OnboardingService


# Route order in the app and in /openapi.json (routers/__init__.py).
ORDER = 100

# Where scripts/lab-dev.sh puts dev code on a lab box (docs/learning/lab-live-loop.md). It exists only while dev code
# runs: `lab-dev.sh undo` deletes it, and so does every boot (usr/lib/tmpfiles.d/onemind-lab-dev.conf), which is when
# the /run drop-ins that load it are gone too. The parts lab-dev.sh knows, by folder name.
LAB_DEV_DIR = Path("/data/onemind/dev")
LAB_DEV_PARTS = {"core": "gateway", "bin": "daemon", "dashboard": "dashboard"}
# Written by `lab-dev.sh unlock` next to the sudo rule it adds under /run, removed by `lab-dev.sh lock`; /run is memory.
LAB_UNLOCK_STATE = Path("/run/onemind/lab-unlock.json")
# One file per app that `lab-dev.sh app` runs as a throwaway side copy; removed by `lab-dev.sh undo` and at every
# boot (onemind-labdev-clean.service). Outside LAB_DEV_DIR, which boot clears before k3s starts the copies again.
LAB_DEV_APPS = Path("/data/onemind/lab-dev-apps")


def lab_unlocked_until(state: Path | None = None, now: datetime | None = None) -> str | None:
    """The end of the lab unlock (UTC, RFC 3339) while it lasts, else None. sudo enforces the same end itself
    (NOTAFTER in the rule), so a past or unreadable value only means: say nothing."""
    state = LAB_UNLOCK_STATE if state is None else state
    try:
        if state.is_symlink() or state.stat().st_size > 4096:
            return None
        until = json.loads(state.read_text()).get("until")
        end = datetime.strptime(until, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except (OSError, ValueError, TypeError, AttributeError):
        return None
    if end <= (now or datetime.now(timezone.utc)):
        return None
    return end.strftime("%Y-%m-%dT%H:%M:%SZ")


def lab_app_copies(record: Path | None = None) -> bool:
    """True while a lab side copy of an app is recorded (it may still run until the boot clean-up removes it)."""
    record = LAB_DEV_APPS if record is None else record
    try:
        return record.is_dir() and not record.is_symlink() and any(record.iterdir())
    except OSError:
        return False


def dev_layer(root: Path | None = None) -> dict:
    """{active, parts}: active when the lab dev folder exists or an app side copy is recorded; parts names the dev
    code (gateway, daemon, dashboard, app copy). Only these fixed words leave the box, never a path, version or name."""
    root = LAB_DEV_DIR if root is None else root
    unlocked = lab_unlocked_until()
    apps = ["app copy"] if lab_app_copies() else []
    try:
        if not root.is_dir() or root.is_symlink():
            return {"active": bool(apps), "parts": apps, "unlocked_until": unlocked}
        parts = [label for name, label in LAB_DEV_PARTS.items() if (root / name).is_dir()]
    except OSError:
        return {"active": bool(apps), "parts": apps, "unlocked_until": unlocked}
    return {"active": True, "parts": parts + apps, "unlocked_until": unlocked}


def register(app: FastAPI, gw: Gateway) -> None:
    settings = gw.settings
    principal = gw.principal

    # ---- open ---------------------------------------------------------------------------
    @app.get("/healthz", tags=["meta"], operation_id="meta.healthz", responses={200: {"model": Healthz}})
    def healthz():
        return {"ok": True}

    # The sign-in screen says which box it belongs to ("Home OneMind"). Only the display name the
    # owner chose is served, nothing else: no version, no node id (those stay behind sign-in).
    @app.get(
        "/v1/instance/name", tags=["instance"], operation_id="instance.name",
        responses={200: {"model": InstanceName}},
    )
    def instance_name():
        return {"name": OnboardingService(gw.db).read()["box_name"] or settings.instance_name}

    # The box screen and every dashboard show a DEV banner while lab dev code runs (lab ring only), so nobody mistakes
    # a lab-dev build for the release. Open like the name above: the banner must show on the sign-in screen too.
    @app.get(
        "/v1/instance/dev-layer", tags=["instance"], operation_id="instance.dev_layer",
        responses={200: {"model": DevLayer}},
    )
    def instance_dev_layer():
        return dev_layer()

    # ---- instance -----------------------------------------------------------------------
    @app.get(
        "/v1/instance", tags=["instance"], operation_id="instance.get",
        responses={200: {"model": Instance}, **error_responses(401)},
    )
    def instance(_: Principal = Depends(principal)):
        name = OnboardingService(gw.db).read()["box_name"] or settings.instance_name
        return {"name": name, "version": __version__, "hub_node_id": settings.node_id}
