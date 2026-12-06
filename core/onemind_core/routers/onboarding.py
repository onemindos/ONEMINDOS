# SPDX-License-Identifier: Apache-2.0
"""Contract §12.41: owner-only first-run software settings."""
import asyncio
import logging
import secrets
from contextlib import suppress
from datetime import timedelta
from typing import Annotated, Literal
from zoneinfo import available_timezones

from fastapi import Depends, FastAPI, Header, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from ..auth import Principal
from ..backups.service import Unavailable
from ..boxbundle.sovereign import BOX_ID, HEX, KEY, Completion
from ..context import Gateway
from ..errors import ApiError, error_responses
from ..identity.scopes import register_route_scope
from ..jsonbody import JsonBody
from ..ledger import utc
from ..onboarding import OnboardingService

log = logging.getLogger("onemind.onboarding")
REMINDER_POLL_SECONDS = 300

# Owner only (#323): the row asks for every scope, the same answer as the fail-closed fallback.
register_route_scope("GET", r"/v1/onboarding/state", ("*",))
register_route_scope("POST", r"/v1/onboarding/restore/copy", ("*",))


class OnboardingSettingsBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    box_name: str = Field(min_length=1, max_length=63, pattern=r"^[a-z0-9](?:[a-z0-9-]*[a-z0-9])?$")
    time_zone: str = Field(min_length=1, max_length=128)
    backup_choice: Literal["usb", "peer", "s3", "later"] = Field(description="Choose an existing destination, or explicitly skip with 'later'.")
    backup_destination_id: str | None = Field(default=None, pattern=r"^dst_[0-9a-f]{16}$",
                                              description="Required for usb, peer and s3. Omit for 'later'.")

    @field_validator("time_zone")
    @classmethod
    def iana_zone(cls, value: str) -> str:
        if value not in available_timezones():
            raise ValueError("choose an installed IANA time zone")
        return value


class RestoreCandidatesBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    destination_id: str = Field(pattern=r"^dst_[0-9a-f]{16}$")
    box_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9._:-]{1,128}$")
    # The owner recovery key from the kit (its QR carries key= and box=). An old box's repository is sealed with
    # that box's own device key, so a box id alone cannot open it; the key is used once, in memory, never stored.
    recovery_key: str | None = Field(default=None, min_length=32, max_length=256, pattern=r"^[^\r\n]+$",
                                     json_schema_extra={"writeOnly": True})

    @model_validator(mode="after")
    def _other_box_needs_its_key(self):
        if self.box_id and not self.recovery_key:
            raise ValueError("restoring another box's backup needs the owner recovery key from the kit")
        if self.recovery_key and not self.box_id:
            raise ValueError("recovery_key goes with the box_id it opens")
        return self


class RestoreAppBody(JsonBody):
    """Put one app's data back from another box's backup. The app is installed first, then this restores its data."""
    model_config = ConfigDict(extra="forbid")
    destination_id: str = Field(pattern=r"^dst_[0-9a-f]{16}$")
    box_id: str = Field(pattern=r"^[A-Za-z0-9._:-]{1,128}$")
    recovery_key: str = Field(min_length=32, max_length=256, pattern=r"^[^\r\n]+$", json_schema_extra={"writeOnly": True})
    run_id: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9._:-]+$")
    app_id: str = Field(min_length=1, max_length=59, pattern=r"^[a-z0-9](?:[a-z0-9-]*[a-z0-9])?$")
    reason: str | None = Field(default=None, max_length=500)
    approve: bool = False


class RestorePoint(BaseModel):
    run_id: str | None
    taken_at: str | None
    reason: str | None
    system: bool
    apps: list[str]
    snapshot_ids: list[str]


class RestoreCandidatesView(BaseModel):
    destination_id: str
    points: list[RestorePoint]


class DiscoverCopyBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    destination_id: str = Field(pattern=r"^dst_[0-9a-f]{16}$")
    box_id: str = Field(pattern=BOX_ID)
    root_fingerprint: str = Field(pattern=HEX)
    recovery_key: str = Field(pattern=KEY, json_schema_extra={"writeOnly": True})


class DiscoverCopyView(BaseModel):
    candidate: Completion | None
    rejected_candidates: int


class OnboardingSettingsView(BaseModel):
    box_name: str | None
    time_zone: str | None
    backup_choice: Literal["usb", "peer", "s3", "later"]
    backup_destination_id: str | None
    saved: bool


class TimeZoneRequest(BaseModel):
    """What saving the first-run zone did to the box clock. Saving never changes the clock by itself: the
    change is the owner-approved `system.set_timezone` action (routers/clock.py), filed here.
    in_use: the box already runs in that zone, nothing filed; not_filed: the request could not be filed
    (message says why), the clock keeps its old zone; otherwise the filed action's state (awaiting_approval
    until the owner approves it)."""
    state: str = Field(description="in_use, not_filed, or the filed action's state (awaiting_approval, succeeded, ...)")
    action_id: str | None = Field(description="The system.set_timezone action to approve; null when none was filed")
    message: str | None = Field(description="Why nothing was filed (state not_filed)")


class OnboardingSettingsSaved(OnboardingSettingsView):
    time_zone_request: TimeZoneRequest


class OnboardingKit(BaseModel):
    state: Literal["missing", "issued", "confirmed"]
    confirmed_at: str | None
    fingerprint: str | None
    positions: list[int]


class OnboardingBackup(BaseModel):
    state: Literal["required", "configured", "skipped", "removed"]
    next_reminder_at: str | None


class OnboardingStateView(BaseModel):
    """What the first-run wizard needs to decide whether to open: no browser flag involved."""
    complete: bool
    settings_saved: bool
    backups_enabled: bool
    destinations: int
    kit: OnboardingKit
    backup: OnboardingBackup | None = Field(default=None, description="The backup destination step and its next inbox reminder.")


# Route order in the app and in /openapi.json (routers/__init__.py).
ORDER = 210


def register(app: FastAPI, gw: Gateway) -> None:
    svc = OnboardingService(gw.db)
    app.state.onboarding = svc
    reminder_task: asyncio.Task | None = None

    async def check_backup_reminder() -> None:
        try:
            await run_in_threadpool(svc.remind_about_backup, app.state.notify, gw.clock())
        except Exception:
            log.exception("could not check the onboarding backup reminder")

    async def reminder_loop() -> None:
        while True:
            await asyncio.sleep(REMINDER_POLL_SECONDS)
            await check_backup_reminder()

    @gw.on_startup
    async def start_backup_reminders() -> None:
        nonlocal reminder_task
        if app.state.backups.enabled:
            await check_backup_reminder()
            reminder_task = asyncio.create_task(reminder_loop())

    @gw.on_shutdown
    async def stop_backup_reminders() -> None:
        if reminder_task is not None:
            reminder_task.cancel()
            with suppress(asyncio.CancelledError):
                await reminder_task

    def owner(p: Principal = Depends(gw.principal)) -> Principal:
        if not p.is_owner:
            gw.audit.append("authz.denied", p.as_dict(), None,
                            {"attempted": "onboarding.settings", "reason": "permission_denied"})
            raise ApiError(403, "permission_denied", "first-run settings require the owner")
        # Identity credentials also pass the existing route-scope guard (unknown route needs *).
        return p

    @app.get("/v1/onboarding/state", operation_id="onboarding.state", tags=["onboarding"],
             response_model=OnboardingStateView, responses=error_responses(401, 403))
    def state(response: Response, _: Principal = Depends(owner)):
        """Completion requires saved settings and a backup destination or an explicit skip. With a destination,
        completion also requires the confirmed emergency kit. The response contains no recovery key."""
        response.headers["Cache-Control"] = "no-store"
        backups = app.state.backups
        settings = svc.read()
        saved = settings["saved"]
        kit = backups.kit_state()
        dests = len(backups.destinations())
        if dests:
            backup_state = "configured"
        elif saved and settings["backup_choice"] == "later":
            backup_state = "skipped"
        elif settings["backup_destination_id"] is not None:
            backup_state = "removed"  # later removal does not reopen the first-run wizard
        else:
            backup_state = "required"
        complete = saved and backup_state != "required"
        return {"complete": complete and (dests == 0 or kit["state"] == "confirmed"), "settings_saved": saved,
                "backups_enabled": bool(backups.enabled), "destinations": dests,
                "backup": {"state": backup_state,
                           "next_reminder_at": settings["backup_reminder_at"] if backup_state == "skipped" and backups.enabled else None},
                "kit": {k: kit[k] for k in ("state", "confirmed_at", "fingerprint", "positions")}}

    @app.post("/v1/onboarding/restore/copy", operation_id="onboarding.restore.copy", tags=["onboarding"],
              response_model=DiscoverCopyView, openapi_extra={"security": [{"bearer": ["*"]}]},
              responses=error_responses(401, 403, 404, 409, 422, 503))
    def discover_copy(body: DiscoverCopyBody, response: Response, p: Principal = Depends(owner)):
        """Find the newest complete copy that verifies against the owner's kit. Changes no box data."""
        if body.box_id in (".", ".."):
            raise ApiError(422, "conflict", "invalid source box ID")
        if svc.read()["saved"]:
            raise ApiError(409, "stale_precondition", "sovereign copy discovery is for a fresh box")
        copy, refused = app.state.sovereign_copies.discover(
            body.destination_id, body.box_id, body.root_fingerprint, body.recovery_key)
        gw.audit.append("onboarding.restore.copy", p.as_dict(), None,
                        {"destination_id": body.destination_id, "box_id": body.box_id,
                         "copy_id": copy.copy_id if copy else None, "rejected_candidates": refused})
        response.headers["Cache-Control"] = "no-store"
        return DiscoverCopyView(candidate=copy, rejected_candidates=refused)

    @app.get("/v1/onboarding/settings", operation_id="onboarding.settings.get", tags=["onboarding"],
             response_model=OnboardingSettingsView, responses=error_responses(401, 403))
    def read(response: Response, _: Principal = Depends(owner)):
        response.headers["Cache-Control"] = "no-store"
        return svc.read()

    def request_zone(p: Principal, zone: str) -> dict:
        """File the saved zone as system.set_timezone for the owner to approve (never applied here). The key
        matches the dashboard's own first-run request, so its later POST replays this action."""
        from .clock import ACTION, REQUEST_TTL, known_zone, parse_time  # same module family; avoids an import cycle
        link = app.state.hostlink
        unreachable = {"state": "not_filed", "action_id": None,
                       "message": "the host service is not reachable, so the box clock keeps its old time zone; "
                                  "set it in Settings, Date and time"}
        if link.problem(ACTION) is not None:
            return unreachable
        try:
            status, body = link.client.call("GET", "/v1/time")
        except Exception:  # unreachable or timed out: say so, never guess the zone
            return unreachable
        current = parse_time(body, gw.clock()) if status == 200 else None
        if current is not None and current.available and current.zone == zone:
            return {"state": "in_use", "action_id": None, "message": None}
        if not known_zone(zone):
            return {"state": "not_filed", "action_id": None, "message": f"this box does not know the time zone {zone}"}
        try:
            action, _ = gw.actions.request_feature(
                p, ACTION, {"zone": zone}, idempotency_key=f"first-run-zone-{zone}",
                expires_at=gw.clock() + REQUEST_TTL, reason="Time zone chosen in first-run setup")
        except ApiError as e:
            return {"state": "not_filed", "action_id": None, "message": e.message}
        return {"state": action["state"], "action_id": action["id"], "message": None}

    @app.put("/v1/onboarding/settings", operation_id="onboarding.settings.save", tags=["onboarding"],
             response_model=OnboardingSettingsSaved, responses=error_responses(401, 403, 422))
    def save(body: OnboardingSettingsBody, response: Response, p: Principal = Depends(owner)):
        dest = body.backup_destination_id
        if dest is None and body.backup_choice != "later":
            raise ApiError(422, "conflict", "choose a backup destination or skip for now",
                           reason="backup_destination_required")
        if dest is not None:
            kind = {"usb": "usb", "peer": "box", "s3": "s3"}.get(body.backup_choice)
            if kind is None or not any(d["id"] == dest and d["kind"] == kind
                                       for d in app.state.backups.destinations()):
                raise ApiError(422, "conflict", "choose an existing backup destination matching the choice")
        values = body.model_dump()
        result = svc.save(values, now=gw.clock())
        gw.audit.append("onboarding.settings.saved", p.as_dict(), None, values)
        response.headers["Cache-Control"] = "no-store"
        return {**result, "time_zone_request": request_zone(p, values["time_zone"])}

    @app.post("/v1/onboarding/restore/apps", operation_id="onboarding.restore.app", tags=["onboarding"], status_code=202,
              responses=error_responses(401, 403, 404, 409, 422, 503))
    def restore_app(body: RestoreAppBody, request: Request, p: Principal = Depends(owner),
                    idem: Annotated[str | None, Header(alias="Idempotency-Key", min_length=1, max_length=200)] = None):
        """Restore one installed app's data from another box's backup point (new hardware, UMB-P08).

        Files the ordinary `backup.restore` action (undo snapshot, stop, swap, start, health gate, roll back), with the
        owner recovery key held in memory for that one action only: never in the action, the audit log or a response.
        An unclaimed installation can approve in the same call. A household owner approves the filed action
        at POST /v1/actions/{id}/approve with the verification it asks for."""
        backups = app.state.backups
        if not backups.enabled:
            raise Unavailable("backups are not switched on (ONEMIND_BACKUPS_ENABLED=1)", "backups_disabled")
        action, created = backups.request_first_run_restore(
            p, body.model_dump(), idempotency_key=idem or "auto:" + secrets.token_hex(16),
            expires_at=utc(gw.clock() + timedelta(hours=24)), reason=body.reason)
        if body.approve and created:
            identity = getattr(app.state, "identity", None)
            if identity is None or not identity.account_setup_exists():
                for guard in gw.approval_guards:
                    guard(p, action["id"], {}, request)
                action = gw.actions.approve(p, action["id"])
        restore = next((r for r in backups.restores() if r["action_id"] == action["id"]), None)
        headers = {"Location": f"/v1/actions/{action['id']}", "Cache-Control": "no-store"}
        if not created:
            headers["OneMind-Idempotent-Replay"] = "true"
        return JSONResponse(status_code=202, content={**action, "restore": restore}, headers=headers)

    @app.post("/v1/onboarding/restore/candidates", operation_id="onboarding.restore.candidates", tags=["onboarding"],
              response_model=RestoreCandidatesView, responses=error_responses(401, 403, 404, 409, 422, 503))
    def restore_candidates(body: RestoreCandidatesBody, response: Response, p: Principal = Depends(owner)):
        """The first-run wizard's "restore from a backup" step: list what a destination holds. Read-only.

        Backup made by this box's hardware: send only `destination_id`. Backup made by another (dead or replaced) box:
        also send its `box_id` and the owner `recovery_key` from the recovery kit (the kit QR carries both); a fresh box
        has no way to discover the old box id, and its own device key cannot open the old repository."""
        backups = app.state.backups
        if not backups.enabled:
            raise Unavailable("backups are not switched on (ONEMIND_BACKUPS_ENABLED=1)", "backups_disabled")
        points = backups.restore_candidates(body.destination_id, body.box_id, body.recovery_key)
        gw.audit.append("onboarding.restore.candidates", p.as_dict(), None,
                        {"destination_id": body.destination_id, "box_id": body.box_id, "points": len(points)})
        response.headers["Cache-Control"] = "no-store"
        return {"destination_id": body.destination_id, "points": points}
