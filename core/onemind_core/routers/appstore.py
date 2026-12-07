# SPDX-License-Identifier: Apache-2.0
"""Contract §12.22 app store depth: settings, dependencies, host ports, exposure, Compose
plans and community sources (app logs are §12.15, routers/monitoring.py). The writes are action types (appstore/service.py); these routes
only read, except the plan routes (custom apps, Compose and Helm plans), which record a revision and install nothing.
The old convert-only POST /v1/deploy/compose is folded into POST /v1/deploy/compose/plan (alpha truth batch)."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from contextlib import suppress
from typing import Literal

from fastapi import Depends, FastAPI, Query, Request, Security
from fastapi.concurrency import run_in_threadpool
from fastapi.security import HTTPBearer
from pydantic import BaseModel, ConfigDict, Field

from ..apimodels import AppPlacement
from ..appstore import recheck
from ..appstore.compose import MAX_COMPOSE_BYTES
from ..appstore.service import AppStore
from ..jetstream import APPS_BUCKET
from ..auth import Principal
from ..catalog import APP_ID_RE
from ..context import Gateway
from ..jsonbody import JsonBody
from ..errors import ApiError, error_responses
from ..identity.scopes import register_route_scope
from .apps import app_visible


class CustomPlanBody(JsonBody):
    model_config = ConfigDict(extra="forbid")
    url: str = Field(min_length=9, max_length=500)
    ref: str = Field(min_length=1, max_length=100)


class ScanChecks(BaseModel):
    result: str
    scanned_at: str | None = None
    checks: dict | None = None


class CustomRevisionOut(BaseModel):
    """One recorded revision of a custom app (appstore/custom.py revision_json)."""

    revision: int
    commit: str
    ref: str
    version: str | None = None
    scan: ScanChecks
    created_by: str
    created_at: str | None = None
    deployed_at: str | None = None
    action_id: str | None = None
    current: bool
    deployed: bool


class CustomAppRow(BaseModel):
    """A linked repository with its revisions, newest first."""

    app_id: str
    url: str
    ref: str
    added_at: str | None = None
    status: str
    current_revision: int | None = None
    deployed_revision: int | None = None
    rollback_to: int | None = None
    revisions: list[CustomRevisionOut]


class CustomSignature(BaseModel):
    policy: str
    status: str
    detail: str


class CustomPlanResult(BaseModel):
    """POST /v1/custom-apps/plan: what was fetched and checked. Nothing is installed."""

    url: str
    ref: str
    commit: str
    app_id: str | None = None
    name: str | None = None
    version: str | None = None
    revision: int | None = None
    verdict: Literal["ready", "blocked"]
    problems: list[str]
    notes: list[str]
    images: list[str] = []
    scan: ScanChecks | None = None
    signature: CustomSignature | None = None
    action_type: Literal["app.install", "app.update"] | None = None
    next: str | None = None


class ComposePlanBody(JsonBody):
    model_config = ConfigDict(extra="forbid")
    app_id: str = Field(min_length=1, max_length=59, pattern=APP_ID_RE.pattern)
    name: str | None = Field(default=None, min_length=1, max_length=80)
    compose: str = Field(min_length=1, max_length=MAX_COMPOSE_BYTES)


class ImagePlanBody(JsonBody):
    model_config = ConfigDict(extra="forbid")
    image: str = Field(min_length=1, max_length=300, description="An image name such as nginx:1.27 or ghcr.io/owner/app:1.2; pinned to its digest on this box")
    app_id: str | None = Field(default=None, min_length=1, max_length=59, pattern=APP_ID_RE.pattern,
                               description="The new app's id; by default made from the image name")
    name: str | None = Field(default=None, min_length=1, max_length=80)
    port: int | None = Field(default=None, ge=1, le=65535, description="The port the app's web page listens on, if any")


class HelmPlanBody(JsonBody):
    model_config = ConfigDict(extra="forbid")
    app_id: str = Field(min_length=1, max_length=59, pattern=APP_ID_RE.pattern)
    name: str | None = Field(default=None, min_length=1, max_length=80)
    chart: str = Field(min_length=1, max_length=300, description="A chart name in `repo`, or an oci:// reference")
    version: str = Field(min_length=5, max_length=80, description="One exact chart version, never a range")
    repo: str | None = Field(default=None, min_length=9, max_length=300, description="https URL of the chart repository")


class ComposeRefusal(BaseModel):
    service: str | None = None
    rule: str
    field: str
    message: str


class PlanWorkload(BaseModel):
    kind: str
    name: str
    container: str
    image: str
    ports: list[int]


class PlanService(BaseModel):
    name: str
    type: str
    ports: list[int]


class PlanStorage(BaseModel):
    name: str
    size: str | None = None


class PlanFacts(BaseModel):
    """What will run, which ports open and what storage is claimed, read from the recorded files."""

    workloads: list[PlanWorkload] = []
    services: list[PlanService] = []
    storage: list[PlanStorage] = []


class DeployPlanResult(CustomPlanResult):
    """A Compose or Helm plan (Market 2.0 task 7): the custom app plan, plus what the conversion said."""

    source: Literal["compose", "helm", "image"]
    refusals: list[ComposeRefusal] = []
    warnings: list[str] = []
    facts: PlanFacts = PlanFacts()


class CustomRollbackResult(BaseModel):
    app_id: str
    from_revision: int | None = None
    to_revision: int
    commit: str
    version: str | None = None
    verdict: Literal["ready"]
    action_type: Literal["app.update"]
    scan: ScanChecks
    next: str


class CustomRollbackBody(JsonBody):
    model_config = ConfigDict(extra="forbid")
    revision: int | None = Field(default=None, ge=1)


class UpstreamImage(BaseModel):
    ref: str
    tag: str | None = None
    digest: str | None = None


class MarketCatalogueEntry(BaseModel):
    """One app of the signed catalogue (appstore/upstream.py): where it is signed and which upstream images it runs."""

    id: str
    name: str
    version: str | None = None
    licence: str | None = None
    licence_class: str
    source: str | None = None
    signed_by: Literal["image", "channel"]
    bundle_sha256: str | None = None
    images: list[UpstreamImage]


class UpdateCandidate(BaseModel):
    app_id: str
    name: str
    signed_by: Literal["image", "channel"]
    from_version: str | None = None
    to_version: str | None = None
    from_bundle: str
    to_bundle: str
    verdict: Literal["ready", "blocked"]
    reason: str | None = None
    action_id: str | None = None


class ProposedUpdate(BaseModel):
    app_id: str
    action_id: str
    state: str


class SkippedUpdate(BaseModel):
    app_id: str
    reason: str


class ProposeResult(BaseModel):
    filed: list[ProposedUpdate]
    skipped: list[SkippedUpdate]


class SystemAppRow(BaseModel):
    """One built-in app (appstore/system.py): the signed list joined with its catalog entry and switch."""

    id: str
    name: str
    kind: Literal["container", "native"]
    update: Literal["os", "own"]
    disable: Literal["allowed", "never"]
    enabled: bool
    can_disable: bool
    status: str | None = None          # the app's install state; null for a native app
    version: str | None = None
    license: str | None = None
    update_channel: str | None = None  # os | security | stable
    disabled_at: str | None = None
    action_id: str | None = None


# Same scope as the rest of the app list: `/v1/apps(/.*)?` does not match this path.
register_route_scope("GET,HEAD", r"/v1/system-apps", ("apps:read",))

# PLG-GIT-01: reading custom apps is the app list's scope; planning one fetches a repository and a
# rollback moves what the catalog serves, so both need the approver's scope (the handler also checks owner).
register_route_scope("GET,HEAD", r"/v1/custom-apps(/.*)?", ("actions:approve",))  # repository URLs: the owner's
register_route_scope("POST", r"/v1/custom-apps/plan", ("actions:approve",))
register_route_scope("POST", r"/v1/custom-apps/[^/]+/rollback", ("actions:approve",))
# Market 2.0 task 7: a Compose or Helm plan pins images and renders a chart on the box, then records a revision;
# the one-step image install (#1782) pins one image the same way.
register_route_scope("POST", r"/v1/deploy/(compose|helm|image)/plan", ("actions:approve",))

_BEARER = HTTPBearer(scheme_name="bearer", auto_error=False, description="A gateway token or a signed-in session (contract §3)")
CUSTOM_READ = [Security(_BEARER, scopes=["actions:approve"])]
CUSTOM_WRITE = [Security(_BEARER, scopes=["actions:approve"])]

log = logging.getLogger("onemind.appstore.recheck")
# Market 2.0 task 6: the signed catalogue and its proposed updates read like the app list; proposing files requests.
register_route_scope("GET,HEAD", r"/v1/market/(catalogue|updates)", ("apps:read",))
register_route_scope("POST", r"/v1/market/updates/propose", ("actions:approve",))

# Route order in the app and in /openapi.json (routers/__init__.py).
ORDER = 130

# CORE-FABRIC-4 (#171): the placement names every machine with its board, memory, role and GPU, which
# is what /v1/nodes shows, so it needs that route's scope, not only apps:read. A child (no nodes:read,
# contract §12.6) is refused rather than shown the machines through an app it can see.
register_route_scope("GET,HEAD", r"/v1/apps/[^/]+/placement", ("nodes:read",))


# Market 3.0 task 12: app state as the fabric sees it. It names machines by node id only.
register_route_scope("GET,HEAD", r"/v1/app-state", ("apps:read",))


class AppStateRow(BaseModel):
    """One value of the `apps` KV bucket (appstore/fabricmirror.py)."""

    app: str
    node: str | None = None
    state: Literal["running", "starting", "needs_attention", "unknown"]
    version: str | None = None
    update_available: bool
    risk: str | None = None
    revision: int
    drift: list[str]
    updated_at: str


class AppStateView(BaseModel):
    source: Literal["kv", "local"]  # kv: read from the bucket; local: NATS or the bucket is not up, read from the database
    items: list[AppStateRow]
    reason: str = ""


def register(app: FastAPI, gw: Gateway) -> None:
    store = AppStore(gw)
    store.install()
    store.watch.attach()  # proposes app updates from the signed catalogue every interval (MarketWatchSettings)
    app.state.appstore = store
    gw.appstore = store
    principal = gw.principal
    tasks: dict[str, asyncio.Task] = {}

    def bucket_ready() -> bool:
        core = gw.jetstream
        return core is not None and core.state == "ready" and any(b.bucket == APPS_BUCKET for b in core.plan.buckets)

    @gw.on_startup
    def _start_mirror() -> None:
        mon = getattr(app.state, "monitoring", None)
        if mon is not None:  # the reconciler looks at the pods the monitoring pass already reads
            mon.app_observers.append(store.desired.observe)
        if gw.bus.url:
            tasks["mirror"] = asyncio.create_task(store.mirror.run(gw.bus, bucket_ready), name="apps-mirror")

    @gw.on_shutdown
    async def _stop_mirror() -> None:
        t = tasks.pop("mirror", None)
        if t is not None:
            t.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await t

    @app.get("/v1/app-state", operation_id="apps.state", tags=["apps"], response_model=AppStateView,
             dependencies=[Security(_BEARER, scopes=["apps:read"])], responses=error_responses(401, 403))
    async def app_state(request: Request, p: Principal = Depends(principal)):
        """Which app runs where, in what state. Read from the `apps` JetStream bucket, the copy phones and other
        machines read; when it cannot be reached, from the database, and `source` says so."""
        reason = "NATS is not connected" if not gw.bus.connected else "the apps bucket is not ready"
        items = None
        if gw.bus.connected and bucket_ready():
            try:
                items = await store.mirror.read(gw.bus.nc)
                reason = ""
            except Exception as exc:  # the bucket answered with an error: fall back, say why
                reason = f"{exc.__class__.__name__}: {exc}"[:200]
        source = "kv" if items is not None else "local"
        if items is None:
            items = sorted(store.mirror.records().values(), key=lambda r: r["app"])
        return {"source": source, "reason": reason,
                "items": [r for r in items if all(f(request, p, r["app"]) for f in gw.app_filters)]}

    # Market 3.0 task 8: the daily and weekly re-check. It sleeps first, so a gateway start never scans;
    # which job is due is kept in the database (appstore_recheck_runs), not in this loop.
    recheck_task: asyncio.Task | None = None

    async def recheck_loop() -> None:
        while True:
            await asyncio.sleep(recheck.POLL_S)
            try:
                await run_in_threadpool(store.recheck.run_due, gw.clock())
            except Exception:
                log.exception("the app re-check failed")

    @gw.on_startup
    async def start_recheck() -> None:
        nonlocal recheck_task
        recheck_task = asyncio.create_task(recheck_loop(), name="app-recheck")

    @gw.on_shutdown
    async def stop_recheck() -> None:
        if recheck_task is not None:
            recheck_task.cancel()
            with suppress(asyncio.CancelledError):
                await recheck_task

    @app.get("/v1/apps/{app_id}/settings", operation_id="apps.settings", tags=["apps"], responses=error_responses(401, 404, 409))
    def app_settings(app_id: str, request: Request, p: Principal = Depends(principal)):
        app_visible(gw, app_id, request, p)
        return store.settings_view(p, app_id)

    @app.get("/v1/apps/{app_id}/dependencies", operation_id="apps.dependencies", tags=["apps"], responses=error_responses(401, 404))
    def app_dependencies(app_id: str, request: Request, p: Principal = Depends(principal)):
        app_visible(gw, app_id, request, p)
        return store.dependencies_view(app_id)

    @app.get("/v1/apps/{app_id}/host-ports", operation_id="apps.host_ports", tags=["apps"], responses=error_responses(401, 404))
    def app_host_ports(app_id: str, request: Request, node_id: str | None = Query(default=None, pattern=r"^[a-z0-9-]{1,64}$"),
                       p: Principal = Depends(principal)):
        app_visible(gw, app_id, request, p)
        return store.host_ports_view(app_id, node_id)

    @app.get("/v1/apps/{app_id}/placement", operation_id="apps.placement", tags=["apps"],
             responses={200: {"model": AppPlacement}, **error_responses(401, 403, 404)})
    def app_placement(app_id: str, request: Request, p: Principal = Depends(principal)):
        """Where the app would run (CORE-FABRIC-4): here, on another machine, or nowhere, with each node's reasons."""
        app_visible(gw, app_id, request, p)
        return store.placement_view(app_id)

    @app.get("/v1/apps/{app_id}/exposure", operation_id="apps.exposure", tags=["apps"], responses=error_responses(401, 404))
    def app_exposure(app_id: str, request: Request, p: Principal = Depends(principal)):
        app_visible(gw, app_id, request, p)
        return store.exposure_view(app_id)

    def not_builtin(p: Principal, app_id: str) -> None:
        if not p.is_owner:
            raise store._deny(p, "plan an app")
        registry = getattr(getattr(app.state, "builtin_apps", None), "registry", None) or {}
        if app_id in registry:
            raise ApiError(409, "stale_precondition", "the app ID belongs to a built-in app", reason="app_id_taken")

    @app.post("/v1/deploy/compose/plan", operation_id="deploy.compose_plan", tags=["deploy"], dependencies=CUSTOM_WRITE,
              response_model=DeployPlanResult, responses=error_responses(401, 403, 409, 422))
    def plan_compose(body: ComposePlanBody, p: Principal = Depends(principal)):
        """Convert a Compose file, pin tag-only images to the digests this box finds, and check and scan the result
        like a Git repo. Nothing is installed: an owner approves the app.install the plan names."""
        not_builtin(p, body.app_id)
        return store.bring.plan_compose(p, body.app_id, body.name, body.compose)

    @app.post("/v1/deploy/image/plan", operation_id="deploy.image_plan", tags=["deploy"], dependencies=CUSTOM_WRITE,
              response_model=DeployPlanResult, responses=error_responses(401, 403, 409, 422))
    def plan_image(body: ImagePlanBody, p: Principal = Depends(principal)):
        """One-step image install: paste an image name. The box pins it to the digest it finds, checks and scans it
        like any app and returns the plan. Nothing is installed: an owner approves the app.install the plan names."""
        from ..appstore.bringany import image_app_id
        not_builtin(p, body.app_id or image_app_id(body.image.strip()))
        return store.bring.plan_image(p, body.image, body.app_id, body.name, body.port)

    @app.post("/v1/deploy/helm/plan", operation_id="deploy.helm_plan", tags=["deploy"], dependencies=CUSTOM_WRITE,
              response_model=DeployPlanResult, responses=error_responses(401, 403, 409, 422))
    def plan_helm(body: HelmPlanBody, p: Principal = Depends(principal)):
        """Render a Helm chart in a sandboxed Job (never through the HelmChart CRD), pin its images, and check and
        scan the objects like a Git repo: ClusterRoles, hostPath and the rest are refused with their rule id."""
        not_builtin(p, body.app_id)
        return store.bring.plan_helm(p, body.app_id, body.name, body.chart, body.version, body.repo)
    @app.get("/v1/market/catalogue", operation_id="market.catalogue", tags=["apps"], response_model=list[MarketCatalogueEntry],
             openapi_extra={"security": [{"bearer": ["apps:read"]}]}, responses=error_responses(401))
    def market_catalogue(request: Request, p: Principal = Depends(principal)):
        """The signed catalogue as upstream references: every app the OS image or the signed catalog channel offers,
        with the registry reference, tag and digest of each image. Community, Git, Compose and Helm apps are not on it."""
        return [r for r in store.watch.references() if all(f(request, p, r["id"]) for f in gw.app_filters)]

    @app.get("/v1/market/updates", operation_id="market.updates", tags=["apps"], response_model=list[UpdateCandidate],
             openapi_extra={"security": [{"bearer": ["apps:read"]}]}, responses=error_responses(401))
    def market_updates(request: Request, p: Principal = Depends(principal)):
        """Installed apps the signed catalogue has other bytes for, each ready (scanned, not blocked) or blocked with why,
        and the open app.update request if one is filed."""
        return [c for c in store.watch.candidates() if all(f(request, p, c["app_id"]) for f in gw.app_filters)]

    @app.post("/v1/market/updates/propose", operation_id="market.updates_propose", tags=["apps"], dependencies=CUSTOM_WRITE,
              response_model=ProposeResult, responses=error_responses(401, 403))
    def market_updates_propose(p: Principal = Depends(principal)):
        """File the proposals now instead of at the next interval (owner only). Each is an app.update request that
        waits for an owner's approval; nothing is approved or applied here."""
        owner_only(p, "propose app updates")
        return store.watch.propose()

    @app.get("/v1/system-apps", operation_id="apps.system", tags=["apps"], response_model=list[SystemAppRow],
             responses=error_responses(401))
    def system_apps(request: Request, p: Principal = Depends(principal)):
        """The Built in area: every system app on the signed list, whether it is on, and its version,
        licence and update channel. A switched-off app is only listed here, not in GET /v1/apps."""
        # §12.6 sharing, as in GET /v1/apps: a child or agent sees only the apps shared with them.
        return [r for r in store.system.view() if all(f(request, p, r["id"]) for f in gw.app_filters)]

    def owner_only(p: Principal, what: str) -> None:
        if not p.is_owner:
            gw.audit.append("authz.denied", p.as_dict(), None, {"attempted": what, "reason": "permission_denied"})
            raise ApiError(403, "permission_denied", f"{p.kind}/{p.role} may not {what}")

    @app.get("/v1/custom-apps", operation_id="customapps.list", tags=["custom-apps"], dependencies=CUSTOM_READ,
             response_model=list[CustomAppRow],
             responses=error_responses(401, 403))
    def list_custom_apps(p: Principal = Depends(principal)):
        """Apps linked from a Git repository, each with its revisions and what a rollback would go back to."""
        owner_only(p, "read custom apps")
        return store.custom.view()

    @app.get("/v1/custom-apps/{app_id}", operation_id="customapps.get", tags=["custom-apps"], dependencies=CUSTOM_READ,
             response_model=CustomAppRow,
             responses=error_responses(401, 403, 404))
    def get_custom_app(app_id: str, p: Principal = Depends(principal)):
        owner_only(p, "read a custom app")
        if not APP_ID_RE.match(app_id):
            raise ApiError(404, "not_found", "no such custom app")
        return store.custom.view_one(app_id)

    @app.post("/v1/custom-apps/plan", operation_id="customapps.plan", tags=["custom-apps"], dependencies=CUSTOM_WRITE,
              response_model=CustomPlanResult,
              responses=error_responses(401, 403, 409, 422))
    def plan_custom_app(body: CustomPlanBody, p: Principal = Depends(principal)):
        """Fetch a repository at a ref in a sandbox, check it like a Market app and record a revision.
        Installs nothing: the install or update that follows is an ordinary action an owner approves."""
        owner_only(p, "plan a custom app")
        return store.custom.plan(p, body.url, body.ref)

    @app.post("/v1/custom-apps/{app_id}/rollback", operation_id="customapps.rollback", tags=["custom-apps"],
              dependencies=CUSTOM_WRITE, response_model=CustomRollbackResult,
              responses=error_responses(401, 403, 404, 409, 422))
    def rollback_custom_app(app_id: str, body: CustomRollbackBody, p: Principal = Depends(principal)):
        """Point the catalog at the previously deployed revision. The app.update that applies it waits for an owner."""
        owner_only(p, "roll back a custom app")
        if not APP_ID_RE.match(app_id):
            raise ApiError(404, "not_found", "no such custom app")
        return store.custom.rollback(p, app_id, body.revision)

    @app.get("/v1/sources", operation_id="sources.list", tags=["sources"], responses=error_responses(401))
    def list_sources(_: Principal = Depends(principal)):
        return store.sources_view()

    @app.get("/v1/sources/{source_id}", operation_id="sources.get", tags=["sources"], responses=error_responses(401, 404))
    def get_source(source_id: str, _: Principal = Depends(principal)):
        return store.source_view(source_id)
