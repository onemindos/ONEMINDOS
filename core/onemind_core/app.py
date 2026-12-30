"""FastAPI application: the REST surface of contract §3, the MCP endpoint of §11.3, and the dashboard.

Route groups live in routers/<area>.py; ROUTERS below is the one registry (one import and one
entry per feature, `static` last). How to add a feature: docs/leap/core/PLUMBING.md.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime

from fastapi import Depends, FastAPI

from . import __version__, ledger, lazyfields
from .actions import ActionService
from .audit import AuditLog, load_key as load_audit_key
from .auth import TokenStore
from .bus import NatsBus
from .catalog import Catalog
from .config import Settings
from .context import UNAUTH_AUDIT_INTERVAL_S, Gateway, principal_dependency
from .errors import install_handlers
from .events import EventHub
from .lifecycle import CredentialStore
from .executors import Executor, NoopExecutor, make_executor, mesh_static_hosts
from .ledger import ActionRepository, SqlActionRepository
from .netconf import FabricSettings, NetSettings
from .nodes import NodeRegistry
from .netconf import MeshSettings
from .policy import SandboxSettings
from .querystrict import one_value_per_query_parameter
from .routers import Register, discover
from .routers.static import API_EXACT, API_TREES, is_api_path
from .store import Database, migrate

__all__ = ["API_EXACT", "API_TREES", "ROUTERS", "UNAUTH_AUDIT_INTERVAL_S", "create_app", "is_api_path", "utcnow"]

log = logging.getLogger("onemind.gateway")

# FastAPI builds each route field's pydantic validator on first use, not at registration (#2313:
# about 14 MiB of the gateway's idle memory). Before ROUTERS: nothing registers routes earlier.
lazyfields.install()
lazyfields.install_v1_guard()

# The router registry: every module in routers/, in ORDER (routers/__init__.py). A feature adds
# its own router module and never edits this file (CI-06, #231).
ROUTERS: list[Register] = discover()


def utcnow() -> datetime:
    return datetime.now(UTC)


def create_app(
    settings: Settings | None = None,
    *,
    clock: Callable[[], datetime] = utcnow,
    executor: Executor | None = None,
    repo: ActionRepository | None = None,
) -> FastAPI:
    settings = settings or Settings.from_env()
    settings.check()  # refuses ONEMIND_ALLOW_UNSCANNED with the kubernetes executor
    tokens = TokenStore(settings.tokens_file)
    registry = NodeRegistry(clock)
    bus = NatsBus(settings.nats_url, registry, nkey_seed=settings.section(FabricSettings).nats_nkey_seed)
    audit = AuditLog(
        settings.audit_path, clock, publish=bus.publish_event_copy,
        max_bytes=settings.audit_max_bytes or None, keep_segments=settings.audit_keep_segments,
        # Keyed chain and signed checkpoints (audit.py): the box's own key, beside the log, made once.
        key=load_audit_key(settings.audit_path.with_name("audit.key")),
    )
    catalog = Catalog(settings.apps_dir, settings.app_schema_path, settings.catalog_dir)
    owns_repo = repo is None
    repo = repo or SqlActionRepository.from_url(settings.db_url)
    # Feature tables share the ledger's engine; a repo without one (a test double) gets its own.
    engine = getattr(repo, "engine", None)
    owns_engine = engine is None
    db = Database(engine if engine is not None else ledger.make_engine(settings.db_url))
    # C-02: after an update that upgraded the schema rolled back, migrate restores the copy kept before it.
    migrate(db.engine, on_restore=lambda note: audit.append("gateway.schema_restored", None, None, note))
    mesh = settings.section(MeshSettings)
    executor = executor or make_executor(
        settings.executor, settings.kubectl, settings.executor_timeout_s, settings.section(SandboxSettings),
        static_hosts=mesh_static_hosts(mesh), dashboard_url=settings.agent_gateway_url(),
        tor_port=settings.section(NetSettings).tor_port,
    )
    # §11.1: the scan check is skipped only on explicit request, and only when nothing real runs.
    skip_scan = settings.allow_unscanned and settings.executor == "noop" and isinstance(executor, NoopExecutor)
    if settings.allow_unscanned and not skip_scan:
        raise ValueError("ONEMIND_ALLOW_UNSCANNED=1 is honoured only with the noop executor")
    if skip_scan:
        log.warning(
            "ONEMIND_ALLOW_UNSCANNED=1: installs are approved WITHOUT a passing scan (dev only, noop executor)"
        )
    gateway_url = settings.agent_gateway_url()
    if settings.agent_url is None and settings.public_url is None:
        log.info("ONEMIND_PUBLIC_URL not set; app agent Secrets will use %s", gateway_url)
    actions = ActionService(
        repo, catalog, executor, audit, clock, gateway_url=gateway_url, require_scan=not skip_scan,
        credentials=CredentialStore(db, settings.audit_path.parent / "credentials.key"),
    )
    from .appstore.preloaded import Preloaded

    actions.preloaded = Preloaded(settings.preloaded_index)  # alpha item 9: starter apps install offline
    gw = Gateway(
        settings=settings, clock=clock, tokens=tokens, registry=registry, bus=bus, audit=audit,
        events=EventHub(audit, clock, publish=bus.publish_event_copy, instance_id=settings.node_id),
        catalog=catalog, repo=repo, db=db, executor=executor, actions=actions, skip_scan=skip_scan,
    )
    from .appstore.imagescan import make_image_scanner
    from .appstore.service import AppStoreSettings

    store_settings = settings.section(AppStoreSettings)
    gw.image_scanner = make_image_scanner(store_settings.scanner, executor.name, settings.kubectl,
                                          store_settings.clamav_mirror)
    gw.principal = principal_dependency(gw)
    # PD-03: what an executor reports while it works becomes an event (and is stored on the action).
    actions.progress_listeners.append(lambda action_id, p: gw.events.publish_event(
        "action", "progress", {k: p[k] for k in ("type", "app_id", "step", "pct")},
        action_id=action_id, resource={"kind": "app", "id": p["app_id"]},
    ))

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        await bus.start()
        audit.append(
            "gateway.started", None, None,
            {"version": __version__, "executor": executor.name, "scan_check": not skip_scan},
        )
        try:
            await gw.run_startup()
            yield
        finally:
            await gw.run_shutdown()
            await bus.stop()
            if owns_repo and hasattr(repo, "close"):
                repo.close()
            if owns_engine:
                db.engine.dispose()

    app = FastAPI(
        title="OneMind OS Core gateway",
        version=__version__,
        description="Contract: sdk/contracts/poc-v0.md section 3. AI never actuates without human approval.",
        lifespan=lifespan,
        # Contract section 3: only /healthz (and /openapi.json) are open; no Swagger/ReDoc UIs.
        docs_url=None,
        redoc_url=None,
        # A repeated single-valued query parameter is refused, not read as its last copy (querystrict.py).
        dependencies=[Depends(one_value_per_query_parameter)],
    )
    install_handlers(app)
    app.state.settings = settings
    app.state.registry = registry
    app.state.audit = audit
    app.state.catalog = catalog
    app.state.actions = actions
    app.state.repo = repo
    app.state.bus = bus
    app.state.tokens = tokens
    app.state.gateway = gw
    app.state.events = gw.events

    for register in ROUTERS:
        register(app, gw)
    from .mode_effects import ModeEffects

    app.state.mode_effects = ModeEffects(app, gw)
    # Finish what a crashed or killed process left mid-dispatch; after the routers, so the action
    # types and app claims features registered are known.
    actions.reconcile_interrupted()
    return app
