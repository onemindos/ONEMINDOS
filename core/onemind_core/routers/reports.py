# SPDX-License-Identifier: Apache-2.0
"""Report a problem: the owner's one-line reports from the dashboard, kept in an owner-only inbox on the hub.

POST /v1/system/reports        owner: file a report; the gateway adds its own recent log lines and errors
GET  /v1/system/reports        owner: the inbox, newest first (summaries, no screenshots or logs)
GET  /v1/system/reports/{id}   owner: one report whole

A report holds what the owner typed (one line), the dashboard route, the last dashboard actions (what was clicked
or opened, never what was typed), a picture of the dashboard view the browser drew itself (not the box's screen,
with form contents blanked and secret-looking text masked before it was drawn) and the gateway's recent log lines
and errors (reports/logring.py). Every text part passes through reports/redact.py when it is filed and again when it
is read. Reports stay on the hub: nothing here installs an app or sends anything off the box.

Owner only, reading too: logs name the box's devices and the household's activity."""

from __future__ import annotations

import base64
import binascii
import hashlib
import re
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Header
from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..auth import Principal
from ..context import Gateway
from ..errors import ApiError, error_responses
from ..identity.scopes import register_route_scope
from ..jsonbody import JsonBody
from ..reports import logring
from ..reports.redact import redact_text, redact_tree
from ..reports.store import ID_RE, ReportsSettings, ReportStore, new_id

ORDER = 177  # next to the box's screen settings (176)

MAX_SUMMARY = 500
MAX_ROUTE = 512
MAX_ACTIONS = 50
MAX_TARGET = 200
MAX_SCREENSHOT = 200_000  # characters of the data: URL; the guard caps the whole body at 256 KiB
_SHOT_RE = re.compile(r"^data:image/(png|jpeg|webp);base64,([A-Za-z0-9+/=]+)$")
_MAGIC = {"png": (b"\x89PNG\r\n\x1a\n",), "jpeg": (b"\xff\xd8\xff",), "webp": (b"RIFF",)}

register_route_scope("GET,HEAD", r"/v1/system/reports", ("instance:read",))
register_route_scope("GET,HEAD", r"/v1/system/reports/[^/]+", ("instance:read",))
register_route_scope("POST", r"/v1/system/reports", ("users:admin",))


class ReportAction(JsonBody):
    model_config = ConfigDict(extra="forbid")
    at: str = Field(max_length=40, description="when, as the browser's clock wrote it (ISO 8601)")
    kind: Literal["navigate", "click", "submit", "key", "error"]
    target: str = Field(max_length=MAX_TARGET, description="what: a route, a button's label, an error message; never typed text")


class ReportFile(JsonBody):
    """POST /v1/system/reports."""

    model_config = ConfigDict(extra="forbid")
    summary: str = Field(min_length=1, max_length=MAX_SUMMARY, description="the owner's one line: what went wrong")
    route: str = Field(max_length=MAX_ROUTE, description="the dashboard page the owner was on, path and query")
    actions: list[ReportAction] = Field(default_factory=list, max_length=MAX_ACTIONS,
                                        description="the last dashboard actions, oldest first")
    screenshot: str | None = Field(default=None, max_length=MAX_SCREENSHOT,
                                   description="a data:image/png, jpeg or webp URL of the dashboard view, drawn by the browser")
    viewport: str | None = Field(default=None, max_length=20, pattern=r"^[0-9]{1,5}x[0-9]{1,5}$")
    user_agent: str | None = Field(default=None, max_length=300)

    @field_validator("summary")
    @classmethod
    def _one_line(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("say in a few words what went wrong")
        return v

    @field_validator("screenshot")
    @classmethod
    def _image(cls, v: str | None) -> str | None:
        if v is None:
            return v
        m = _SHOT_RE.match(v)
        if not m:
            raise ValueError("the screenshot must be a data:image/png, jpeg or webp base64 URL")
        try:
            head = base64.b64decode(m.group(2)[:64] + "=" * (-len(m.group(2)[:64]) % 4), validate=True)
        except (binascii.Error, ValueError) as e:
            raise ValueError("the screenshot is not valid base64") from e
        if not head.startswith(_MAGIC[m.group(1)]):
            raise ValueError(f"the screenshot is not a {m.group(1)} picture")
        return v


class ReportLogLine(BaseModel):
    at: str
    level: str
    logger: str
    message: str


class ReportHub(BaseModel):
    logs: list[ReportLogLine] = Field(description="the gateway's recent log lines, oldest first, redacted")
    errors: list[ReportLogLine] = Field(description="the gateway's recent warnings and errors, oldest first, redacted")


class ReportSummary(BaseModel):
    id: str
    created_at: str
    summary: str
    route: str
    actions: int
    errors: int
    has_screenshot: bool


class ReportList(BaseModel):
    reports: list[ReportSummary]
    max_reports: int


class Report(BaseModel):
    id: str
    created_at: str
    filed_by: str
    summary: str
    route: str
    actions: list[ReportAction]
    screenshot: str | None
    viewport: str | None
    user_agent: str | None
    hub: ReportHub


def _summary(r: dict) -> ReportSummary:
    return ReportSummary(id=r["id"], created_at=r["created_at"], summary=redact_text(r.get("summary", "")),
                         route=redact_text(r.get("route", "")), actions=len(r.get("actions") or []),
                         errors=len((r.get("hub") or {}).get("errors") or []), has_screenshot=bool(r.get("screenshot")))


def _clean(r: dict) -> dict:
    """The stored report with every text part redacted (again); the screenshot is an image and passes as is."""
    shot = r.get("screenshot")
    out = redact_tree({k: v for k, v in r.items() if k != "screenshot"})
    out["screenshot"] = shot
    return out


def register(app: FastAPI, gw: Gateway) -> None:
    store = ReportStore(gw.settings.section(ReportsSettings))
    ring = logring.install()

    def owner_only(p: Principal, what: str) -> None:
        if not p.is_owner:
            gw.audit.append("authz.denied", p.as_dict(), None, {"attempted": what, "reason": "permission_denied"})
            raise ApiError(403, "permission_denied", f"{p.kind}/{p.role} may not {what}: problem reports are the owner's")

    @app.post("/v1/system/reports", tags=["system"], operation_id="system.reports.file", status_code=201,
              response_model=ReportSummary, responses=error_responses(401, 403, 413, 422, 503),
              openapi_extra={"security": [{"bearer": ["users:admin"]}]})
    def file_report(body: ReportFile, p: Principal = Depends(gw.principal),
                    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key", min_length=1, max_length=200)] = None):
        """File a problem report. The gateway adds its own recent log lines and errors; every text part is redacted.
        A repeat with the same Idempotency-Key answers the report already filed and files nothing new."""
        owner_only(p, "file a problem report")
        idem = hashlib.sha256(f"{p.id}\n{idempotency_key}".encode()).hexdigest() if idempotency_key else None
        if idem:
            for earlier in store.list():
                if earlier.get("idempotency") == idem:
                    return _summary(earlier)
        lines, errors = ring.snapshot()
        report = _clean({
            "id": new_id(), "created_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"), "filed_by": p.id,
            "summary": body.summary, "route": body.route, "actions": [a.model_dump() for a in body.actions],
            "screenshot": body.screenshot, "viewport": body.viewport, "user_agent": body.user_agent,
            "hub": {"logs": lines, "errors": errors},
        })
        if idem:
            report["idempotency"] = idem  # a hash: the key itself is never stored
        try:
            store.save(report)
        except OSError as e:
            raise ApiError(503, "unavailable", f"the report cannot be saved on this box: {e.strerror}") from e
        gw.audit.append("report.filed", p.as_dict(), None, {"report": report["id"], "actions": len(report["actions"]),
                                                            "screenshot": bool(report["screenshot"])})
        return _summary(report)

    @app.get("/v1/system/reports", tags=["system"], operation_id="system.reports.list", response_model=ReportList,
             responses=error_responses(401, 403), openapi_extra={"security": [{"bearer": ["instance:read"]}]})
    def list_reports(p: Principal = Depends(gw.principal)):
        """The problem-report inbox, newest first."""
        owner_only(p, "read problem reports")
        return ReportList(reports=[_summary(r) for r in store.list()], max_reports=store.max_reports)

    @app.get("/v1/system/reports/{report_id}", tags=["system"], operation_id="system.reports.get", response_model=Report,
             responses=error_responses(401, 403, 404), openapi_extra={"security": [{"bearer": ["instance:read"]}]})
    def get_report(report_id: str, p: Principal = Depends(gw.principal)):
        """One problem report whole: the line, the route, the actions, the screenshot and the hub's logs."""
        owner_only(p, "read problem reports")
        r = store.get(report_id) if ID_RE.match(report_id) else None
        if r is None:
            raise ApiError(404, "not_found", "no such report")
        return _clean(r)
