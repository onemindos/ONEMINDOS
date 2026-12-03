# SPDX-License-Identifier: Apache-2.0
"""Move to OneMind (`move-in`): /v1/move/*. Not /v1/migrate, which moves apps from a cluster."""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Response
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints

from ..auth import Principal
from ..context import Gateway
from ..errors import error_responses
from ..identity.scopes import register_route_scope
from ..jsonbody import JsonBody
from ..movein.parsers import Entry
from ..movein.service import MoveService
from ..movein.settings import MoveInSettings
from ..movein.store import MoveRepository

ORDER = 185  # after builtin_apps (136) and photos (180), whose services this reads
SCOPE = ("builtin-records:write",)  # person-only: owner, adult, teen and child hold it; the handler checks the Home
register_route_scope("GET,HEAD,POST,PUT", r"/v1/move/(kinds|jobs)(/.*)?", SCOPE)
SECURITY = {"security": [{"bearer": list(SCOPE)}]}

Kind = Literal["photos", "contacts", "calendar", "notes", "files", "passwords"]
Path = Literal["phone", "file", "connector"]
Text = Annotated[str, StringConstraints(max_length=1024)]
SourceId = Annotated[str, StringConstraints(min_length=1, max_length=1024)]


class KindPath(BaseModel):
    path: Path
    state: Literal["ready", "coming", "unavailable"]
    reason: str | None = Field(description="Why a path is not ready, in words the app shows as they are")


class MoveKindOption(BaseModel):
    kind: Kind
    lands_in: str = Field(description="The built-in app the kind lands in")
    paths: list[KindPath] = Field(description="Most private path first")


class MoveProblem(BaseModel):
    label: str
    problem: str | None = Field(description="Why this entry is not on the box")
    note: str | None = Field(description="What changed on the way, for an entry that did come over")


class MoveCleanup(BaseModel):
    locked: bool = Field(description="Unlocked only when every found item is in a verified backup, never in a trial box")
    safe_to_remove: int
    reason: str


class MoveKindProgress(BaseModel):
    kind: Kind
    path: Path
    found: int = Field(description="What the source holds, as the source reported it or as read from the export")
    verified: int = Field(description="Stored on the box and read back with a matching SHA-256")
    in_verified_backup: int = Field(description="Stored before a backup snapshot that passed a restore check")
    failed: int
    problems: list[MoveProblem]
    cleanup: MoveCleanup
    updated_at: str


class MoveJob(BaseModel):
    id: str
    trial: bool
    banner: str | None = Field(description="Shown on every Move to OneMind screen while set")
    created_at: str
    updated_at: str
    as_of: str
    kinds: list[MoveKindProgress]


class FoundReport(JsonBody):
    model_config = ConfigDict(extra="forbid")
    kind: Kind
    path: Path
    found: int = Field(ge=0, le=10_000_000, strict=True)
    photos_source_id: Annotated[str, StringConstraints(max_length=40)] | None = Field(
        default=None, description="photos only: this phone's /v1/photos/sources id; its receipts are the counts")


class ContactIn(JsonBody):
    model_config = ConfigDict(extra="forbid")
    source_id: SourceId = Field(description="The phone's own id for this contact, stable between runs")
    name: Annotated[str, StringConstraints(max_length=200)] = ""
    phones: list[Annotated[str, StringConstraints(max_length=80)]] = Field(default_factory=list, max_length=20)
    emails: list[Annotated[str, StringConstraints(max_length=254)]] = Field(default_factory=list, max_length=20)
    addresses: list[Text] = Field(default_factory=list, max_length=10)
    organization: Annotated[str, StringConstraints(max_length=200)] = ""
    notes: Annotated[str, StringConstraints(max_length=20_000)] = ""


class EventIn(JsonBody):
    model_config = ConfigDict(extra="forbid")
    source_id: SourceId = Field(description="The phone's id for this event (plus the start, for one time of a repeat)")
    title: Annotated[str, StringConstraints(max_length=200)] = ""
    starts_at: AwareDatetime
    ends_at: AwareDatetime
    all_day: bool = False
    location: Text = ""
    notes: Annotated[str, StringConstraints(max_length=20_000)] = ""


class ItemsIn(JsonBody):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["contacts", "calendar"]
    found: int | None = Field(default=None, ge=0, le=10_000_000, description="What the phone holds in all")
    contacts: list[ContactIn] = Field(default_factory=list, max_length=500)
    events: list[EventIn] = Field(default_factory=list, max_length=500)


class FileIn(JsonBody):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["contacts", "calendar"]
    file_name: Annotated[str, StringConstraints(max_length=200)] = ""
    text: str = Field(max_length=256 * 1024**2, description="The .vcf or .ics file as text; read on the box only")
    time_zone: Annotated[str, StringConstraints(max_length=64)] | None = Field(
        default=None, description="The person's device time zone (IANA), for all-day and floating times")


def _contact_entry(c: ContactIn) -> Entry:
    label = c.name or (c.emails[:1] or c.phones[:1] or ["Unnamed contact"])[0]
    extra = ([f"Organization: {c.organization}"] if c.organization else []) + [f"Phone: {p}" for p in c.phones[1:]]
    extra += [f"Email: {e}" for e in c.emails[1:]] + [f"Address: {a}" for a in c.addresses[1:]]
    entry = Entry(c.source_id, label[:200], {"name": label[:200], "phone": (c.phones[:1] or [""])[0],
                                              "email": (c.emails[:1] or [""])[0],
                                              "address": (c.addresses[:1] or [""])[0],
                                              "notes": "\n".join([c.notes, *extra]).strip()})
    if not (c.name or c.phones or c.emails):
        entry.problem = "This contact has no name, phone number or email"
    return entry


def _event_entry(e: EventIn) -> Entry:
    title = e.title or "Untitled event"
    notes = "\n".join(x for x in ([f"Location: {e.location}"] if e.location else []) + [e.notes]
                      + (["All day"] if e.all_day else []) if x)
    return Entry(e.source_id, title, {"title": title, "starts_at": e.starts_at, "ends_at": e.ends_at, "notes": notes})


def register(app: FastAPI, gw: Gateway) -> None:
    settings = gw.settings.section(MoveInSettings)
    svc = MoveService(gw, settings, MoveRepository(gw.db), app.state.builtin_apps, getattr(app.state, "photos", None))
    gw.events.subscribe("backup.verify.finished", svc.on_backup_verify)
    gw.events.subscribe("backup.snapshot.removed", svc.on_snapshot_removed)
    app.state.move_in = svc
    common = error_responses(401, 403, 404, 409, 422)

    @app.get("/v1/move/kinds", tags=["move"], openapi_extra=SECURITY, operation_id="move.kinds", response_model=list[MoveKindOption],
             responses=error_responses(401, 403))
    def kinds(p: Principal = Depends(gw.principal)):
        """What can come over and by which path, with the honest reason for anything not ready yet."""
        return svc.catalog(p)

    @app.get("/v1/move/jobs", tags=["move"], openapi_extra=SECURITY, operation_id="move.list_jobs", response_model=list[MoveJob],
             responses=error_responses(401, 403))
    def list_jobs(p: Principal = Depends(gw.principal)):
        return svc.jobs(p)

    @app.post("/v1/move/jobs", tags=["move"], openapi_extra=SECURITY, operation_id="move.start", status_code=201, response_model=MoveJob,
              responses={200: {"model": MoveJob, "description": "The person's move already exists"},
                         **error_responses(401, 403)})
    def start(response: Response, p: Principal = Depends(gw.principal)):
        """Start (or return) the caller's own move. One move per person; it never deletes anything anywhere."""
        job, created = svc.start(p)
        if not created:
            response.status_code = 200
        return job

    @app.get("/v1/move/jobs/{job_id}", tags=["move"], openapi_extra=SECURITY, operation_id="move.get_job", response_model=MoveJob,
             responses=common)
    def get_job(job_id: str, p: Principal = Depends(gw.principal)):
        return svc.view(p, job_id)

    @app.put("/v1/move/jobs/{job_id}/found", tags=["move"], openapi_extra=SECURITY, operation_id="move.report_found", response_model=MoveJob,
             responses=common)
    def report_found(job_id: str, body: FoundReport, p: Principal = Depends(gw.principal)):
        """The source's own count for one kind (the phone counts its contacts, events or photos)."""
        return svc.report_found(p, job_id, body.kind, body.path, body.found, body.photos_source_id)

    @app.post("/v1/move/jobs/{job_id}/items", tags=["move"], openapi_extra=SECURITY, operation_id="move.import_items", response_model=MoveJob,
              responses=common)
    def import_items(job_id: str, body: ItemsIn, p: Principal = Depends(gw.principal)):
        """Contacts or events read on the phone, up to 500 per call; a repeat of the same source id is not copied twice."""
        entries = ([_contact_entry(c) for c in body.contacts] if body.kind == "contacts"
                   else [_event_entry(e) for e in body.events])
        return svc.import_entries(p, job_id, body.kind, "phone", entries, body.found)

    @app.post("/v1/move/jobs/{job_id}/files", tags=["move"], openapi_extra=SECURITY, operation_id="move.import_file", response_model=MoveJob,
              responses=error_responses(401, 403, 404, 409, 413, 422))
    def import_file(job_id: str, body: FileIn, p: Principal = Depends(gw.principal)):
        """A vCard (.vcf) or iCalendar (.ics) export, read on the box. The file itself is not kept."""
        return svc.import_file(p, job_id, body.kind, body.text, body.time_zone)
