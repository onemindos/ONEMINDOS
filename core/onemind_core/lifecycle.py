# SPDX-License-Identifier: Apache-2.0
"""App lifecycle (umbrel-parity PD-03..PD-07; contract §12.4 and §12.5).

What lives here, in plain words:

- the table of app action types: which app states each may start from, what state the app is in
  while it runs, what it becomes afterwards, how risky it is and who may even ask for it;
- the **plan**: a description of what an action would do (versions, bundle fingerprint, data at
  risk), rendered with no side effects. `plan_sha256` is a fingerprint of that plan. The owner
  approves *that fingerprint*; if the app's files changed in between, the approval is refused
  instead of running something the owner never saw (the "approve what you read" rule);
- sealed app credentials (PD-07): a generated password per app, encrypted at rest, shown only to
  the owner on demand, never to an agent, never written to a plan, event or audit line.

Nothing in this module changes the outside world; executors.py does, after approval.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import secrets
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from collections.abc import Callable

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from sqlalchemy import DateTime, String, Text, delete, select
from sqlalchemy.orm import Mapped, mapped_column

from .catalog import AppEntry
from .keyfile import create_once
from .ledger import AppRuntime, Base
from .store import Database, FeatureSchema, SqlRepository

# ---- the action types ---------------------------------------------------------------------


@dataclass(frozen=True)
class LifecycleType:
    claim: str  # app status while the action runs
    allowed: frozenset[str]  # statuses it may start from
    allow_absent: bool  # may the app have no state row at all (a fresh install)
    final: str | None  # status after success (None = the state row is deleted)
    risk: str  # contract §12.3 risk class
    agent_may_request: bool = True


_S = frozenset
TYPES: dict[str, LifecycleType] = {
    "app.install": LifecycleType("installing", _S({"failed", "unknown", "removed"}), True, "installed", "sensitive"),
    "app.start": LifecycleType("starting", _S({"stopped", "failed", "unknown"}), False, "installed", "write"),
    "app.stop": LifecycleType("stopping", _S({"installed", "failed", "unknown"}), False, "stopped", "write"),
    "app.restart": LifecycleType("restarting", _S({"installed", "failed", "unknown"}), False, "installed", "write"),
    "app.update": LifecycleType("updating", _S({"installed", "failed"}), False, "installed", "write"),
    # Back to the app's previous release (appstore/releases.py): its kept manifest, images and settings, and
    # with params.restore_data its data from just before the update. Write; restore_data makes it sensitive
    # (automation/registry.py). The OS and other apps are never touched.
    "app.rollback": LifecycleType("rolling_back", _S({"installed", "failed"}), False, "installed", "write"),
    "app.configure": LifecycleType("configuring", _S({"installed"}), False, "installed", "write"),
    # Remove keeps the data (contract §12.5): the app is gone, its volumes stay. `removed` is shown
    # to clients as status not_installed with data_kept true.
    "app.remove": LifecycleType(
        "removing", _S({"installed", "stopped", "failed", "unknown"}), False, "removed", "sensitive"
    ),
    # Deleting the data is its own request: owner only, typed confirmation, never an agent.
    "app.delete_data": LifecycleType("deleting_data", _S({"removed"}), False, None, "destructive", False),
}
ACTION_TYPES = tuple(TYPES)
TRANSIENT = frozenset(t.claim for t in TYPES.values())  # statuses that mean "an action is running"
# Types that deploy a release of the app: rendered, checked against the install rules and health-gated.
DEPLOYS = frozenset({"app.install", "app.update", "app.rollback"})

SETTING_NAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_.-]{0,63}$")
# Settings are plain configuration. Anything that looks like a secret must go through the sealed
# path instead (contract §12.1 "Secrets"), so it never lands in params, plans or the audit log.
SECRETISH_RE = re.compile(r"pass|secret|token|credential|private|api[_-]?key|auth", re.IGNORECASE)
MAX_SETTINGS = 50
MAX_SETTING_VALUE = 1024


def settings_problem(settings: dict) -> str | None:
    if len(settings) > MAX_SETTINGS:
        return f"at most {MAX_SETTINGS} settings"
    for k, v in settings.items():
        if not isinstance(k, str) or not SETTING_NAME_RE.match(k):
            return f"setting name {k!r} is not valid"
        if SECRETISH_RE.search(k):
            return f"setting {k!r} looks like a secret; secrets are never sent as settings"
        if isinstance(v, bool) or (isinstance(v, (int, float)) and math.isfinite(v)):
            continue  # typed by the app's spec.settings (§12.22); checked against the field there
        if not isinstance(v, str) or len(v) > MAX_SETTING_VALUE:
            return f"setting {k!r} must be a string of at most {MAX_SETTING_VALUE} characters"
    return None


# ---- the plan -----------------------------------------------------------------------------


def canonical(obj: object) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def plan_hash(action_type: str, params: dict, target: dict, objects: list) -> str:
    """sha256 of the canonical JSON of {type, params, target, objects} (contract §12.4)."""
    body = canonical({"type": action_type, "params": params, "target": target, "objects": objects})
    return "sha256:" + hashlib.sha256(body.encode()).hexdigest()


def bundle_sha256(app: AppEntry) -> str | None:
    """Fingerprint of the app's manifest and every regular file under its manifests folder."""
    h = hashlib.sha256()
    try:
        root = app.manifests_dir
    except ValueError:
        return None
    files = [app.dir / "onemind.app.yaml"]
    if root.is_dir():
        files += sorted(p for p in root.rglob("*") if p.is_file() and not p.is_symlink())
    if "extensions" in (app.manifest.get("spec") or {}):
        from .plugins.bundle import fingerprint_files
        try:
            files += fingerprint_files(app)
        except (OSError, ValueError, TypeError):
            return None
    base = app.dir.resolve()
    for p in files:
        try:
            rel = p.resolve().relative_to(base).as_posix()
            data = p.read_bytes()
        except (OSError, ValueError):
            continue
        h.update(rel.encode() + b"\0" + hashlib.sha256(data).digest())
    return "sha256:" + h.hexdigest()


_SUMMARY = {
    "app.install": "Install {name} {to}.",
    "app.start": "Start {name}: bring its workloads back up from the stopped state.",
    "app.stop": "Stop {name}: scale its workloads to zero. Its data is untouched.",
    "app.restart": "Restart {name}: roll its workloads one by one.",
    "app.update": "Update {name} from {frm} to {to}. If it is not healthy afterwards, the previous revision is restored.",
    "app.rollback": "Roll {name} back from {frm} to {to}: its earlier manifest, images and settings return.",
    "app.configure": "Change the settings of {name}, then restart it.",
    "app.remove": "Remove {name}. Its workloads are deleted; its data stays on the box.",
    "app.delete_data": "Permanently delete all stored data of {name}. This cannot be undone.",
}


# Action types whose executor opens the app's dependency network paths (§12.22).
OPENS_PATHS = frozenset({"app.install", "app.update", "app.rollback", "app.configure"})


def _plugin_grants(app: AppEntry) -> list[str]:
    """The scopes a plugin principal's token would carry, or [] for a non-plugin app."""
    if not (app.manifest.get("spec") or {}).get("plugin"):
        return []
    from .plugins.workload import declaration
    try:
        parsed = declaration(app)
    except ValueError:
        return []  # the app check refuses an invalid declaration before anything is issued
    return parsed[1] if parsed else []


def plugin_tools(app: AppEntry) -> list[dict]:
    """Each declared REST tool with its declared effect, sorted. The owner approves these labels."""
    tools = ((app.manifest.get("spec") or {}).get("extensions") or {}).get("tools")
    rows = []
    for item in tools if isinstance(tools, list) else []:
        if isinstance(item, dict) and isinstance(item.get("name"), str):
            rows.append({"name": item["name"], "effect": str(item.get("effect")),
                         "rest": bool((item.get("exposure") or {}).get("rest"))
                         if isinstance(item.get("exposure"), dict) else False})
    return sorted(rows, key=lambda r: r["name"])


def _describe_grant(grant: str) -> str:
    prefix = "actions:request:"
    if grant.startswith(prefix):
        return f"may ask for the action {grant[len(prefix):]}, which still needs your approval"
    return {"actions:read:own": "may read the status of its own requests",
            "apps:read": "may read the list of apps", "nodes:read": "may read the list of machines"
            }.get(grant, f"holds the grant {grant}")


def plan_images(app: AppEntry) -> list[str]:
    """The container images the app's manifests name, read as data (no render). The executor refuses a render
    that runs an image not in this list (I-02), so the plan cannot show one image and deploy another."""
    from .appstore.sources import static_scan
    return static_scan(app)[1]


def plan_images_problem(app: AppEntry) -> str | None:
    """Why plan_images(app) may not be the images that would run (kustomize `images:`, an image-changing patch or
    replacement; second review V-1614-1), or None. An install or update with a problem is refused at plan time, so
    the approval card never shows one image while the box would run another."""
    from .appstore.sources import image_rewrites
    found = image_rewrites(app)
    if not found:
        return None
    return ("the images this app would run cannot be read from its manifests, so the approval could not show them: "
            + "; ".join(found))


def plan_egress(app: AppEntry) -> list[str]:
    """spec.network.egress as declared, or the rule file's default (`internet`). The executor refuses a CIDR into the
    LAN, the mesh or link-local unless reviewed for the app (policy.egress_entries, X-02)."""
    net = (app.manifest.get("spec") or {}).get("network")
    declared = net.get("egress") if isinstance(net, dict) else None
    return [str(e) for e in declared] if isinstance(declared, list) else ["internet"]


def _egress_warning(entry: str) -> str:
    if entry == "internet":
        return "Network access: the internet, but not your home network, the mesh or cloud metadata addresses."
    if entry == "none":
        return "Network access: none outside the app itself."
    return f"Network access: also {entry}, which the app named itself."


def render_plan(action_type: str, params: dict, app: AppEntry, runtime: AppRuntime | None, status: str | None,
                network: tuple[list[dict], list[str]] | None = None,
                streams: list[dict] | None = None, sched: dict | None = None,
                rollback: dict | None = None, data_note: str | None = None) -> dict:
    """The plan for one action, with `plan_sha256`. Pure: no cluster call, no write.

    network: (paths, warnings) from the dependency resolver (§12.22); an app without dependencies
    passes None or empty lists, and its plan and fingerprint stay exactly as before.
    rollback: app.rollback only, the kept release it returns to (appstore/releases.py Release.plan_facts):
    {revision, settings, data_tag, data_taken_at, data_reason}; `app` is that release's kept copy.
    data_note: app.update only, what happens to the app's data (a snapshot first, or why not). It is shown,
    not hashed: it depends on the disk, not on what the owner approves to run.
    """
    md = app.manifest.get("metadata") or {}
    to_version = str(md.get("version")) if md.get("version") is not None else None
    frm = runtime.version if runtime else None
    name = md.get("name") or app.id
    ns = f"app-{app.id}"
    bundle = bundle_sha256(app)
    obj: dict = {"kind": "App", "id": app.id, "action": action_type, "bundle_sha256": bundle}
    warnings: list[str] = []
    volumes: list[dict] = []
    if action_type in DEPLOYS:
        obj["to_version"] = to_version
    if action_type == "app.update":
        obj["from_version"] = frm
        if frm is not None and frm == to_version and runtime and runtime.bundle_sha256 == bundle:
            warnings.append("The catalog offers the version that is already installed; nothing would change.")
        warnings.append(
            "Health-gated: the update is kept only if every workload becomes ready; otherwise the previous "
            "revision is restored."
        )
        warnings.append(data_note or "Data: no snapshot of the app's data is taken before this update.")
        warnings.append("The version running now is kept, so you can roll the app back to it later.")
    if action_type == "app.rollback":
        rb = rollback or {}
        restore = bool(params.get("restore_data"))
        obj["from_version"] = frm
        obj["to_revision"] = rb.get("revision")
        obj["restore_data"] = restore
        obj["data_snapshot"] = rb.get("data_tag") if restore else None
        obj["settings"] = dict(rb.get("settings") or {})
        warnings.append(f"Returns {name} to version {to_version or '?'} (kept release {rb.get('revision')}): the manifest, "
                        "images and settings it ran with before. Nothing else on the box changes.")
        if restore:
            volumes.append({"kind": "PersistentVolumeClaim", "namespace": ns, "selector": "all", "effect": "restored",
                            "snapshot": rb.get("data_tag")})
            warnings.append(f"Data: the app is stopped, its current data is kept as a snapshot, and its data from just "
                            f"before the update (taken {rb.get('data_taken_at') or 'at that update'}) is put back. What "
                            "changed since then stays in the kept snapshot, so nothing is lost.")
        elif rb.get("data_tag"):
            volumes.append({"kind": "PersistentVolumeClaim", "namespace": ns, "selector": "all", "effect": "kept"})
            warnings.append("Data is not touched. A snapshot from just before the update exists: choose to restore "
                            "data if the newer version changed it in a way the older one cannot read.")
        else:
            volumes.append({"kind": "PersistentVolumeClaim", "namespace": ns, "selector": "all", "effect": "kept"})
            warnings.append("Data is not touched, and data rollback is not available for this release: "
                            f"{rb.get('data_reason') or 'no snapshot was taken before the update'}.")
        warnings.append("Secrets and the app's login stay as they are now.")
        warnings.append("Health-gated: the earlier version must become ready. If it does not, the app is marked "
                        "failed and both copies of the data stay on the box.")
    if action_type == "app.configure":
        obj["settings"] = dict(params.get("settings") or {})
    if action_type in ("app.remove", "app.stop"):
        volumes.append({"kind": "PersistentVolumeClaim", "namespace": ns, "selector": "all", "effect": "kept"})
    if action_type == "app.delete_data":
        volumes.append({"kind": "PersistentVolumeClaim", "namespace": ns, "selector": "all", "effect": "deleted"})
        obj["namespace"] = ns
        warnings.append("All files and databases of this app are deleted. There is no undo.")
    if action_type in DEPLOYS:
        grants = _plugin_grants(app)
        if grants:
            # Hashed with the plan: the owner approves these exact grants, and a different set
            # is a different plan. They are what the plugin's own token can later request.
            obj["plugin_grants"] = grants
            for grant in grants:
                warnings.append(f"Plugin permission: {_describe_grant(grant)}.")
            tools = plugin_tools(app)
            if tools:
                obj["plugin_tools"] = tools  # hashed: a flipped effect is a different plan
                for tool in tools:
                    warnings.append(f"Plugin tool {tool['name']} ({tool['effect']}): " + (
                        "runs at once with no approval, so only approve it if it truly changes nothing."
                        if tool["effect"] == "read" else "waits for your approval each time it is used."))
    images: list[str] = []
    if action_type in DEPLOYS:
        # S-02 (rv6): hashed with the plan, so the owner approves what the app runs, what it reaches and who it acts as.
        images = plan_images(app)
        obj["images"] = images
        unknown = plan_images_problem(app)
        if unknown:  # V-1614-1: refused before approval (ActionService.render and create say so)
            obj["images_unknown"] = unknown
            warnings.append("Refused: " + unknown)
        obj["egress"] = plan_egress(app)
        warnings.extend(_egress_warning(e) for e in obj["egress"])
        agent = app.agent
        if agent is not None:
            obj["agent"] = {"principal": agent.principal_id, "secret": agent.secret}
            warnings.append(f"Agent: the app gets its own principal {agent.principal_id} and a token in Secret "
                            f"{agent.secret}. It can reach the hub and ask for actions; each still needs your approval.")
    paths: list[dict] = []
    if network is not None and action_type in OPENS_PATHS:
        paths, net_warnings = network
        if paths:
            obj["network_paths"] = paths  # hashed: another provider or port is a different plan
        for path in paths:
            warnings.append(f"Opens a network path: {path['from']} → {path['to']} on TCP {path['port']} "
                            f"(needs {path['requirement']}).")
        warnings.extend(net_warnings)
    if streams and action_type in DEPLOYS:
        obj["streams"] = streams  # hashed: a different limit or subject is a different plan
        for s in streams:
            warnings.append(f"Creates an event stream on the hub: {s['name']} keeps up to {s['max_bytes']} bytes "
                            f"for {s['max_age_s']} seconds on {', '.join(s['subjects'])}; the oldest events are dropped at the limit.")
    nodes: list[dict] = []
    if sched and action_type in DEPLOYS:
        # hashed: another machine, GPU request or data disk is a different plan; free space is shown, not hashed
        obj["placement"] = {k: v for k, v in sched.items() if k != "free_gb"}
        nodes.append({"node_id": sched["node_id"], "pinned": sched["pin"], "gpu": sched["gpu"]})
        disk = sched.get("storage")  # only when the owner chose the machine (placement.target)
        if disk is not None:
            free = f"{sched['free_gb']:g} GB free" if sched.get("free_gb") is not None else "free space not reported"
            warnings.append(f"{name}'s data will live on machine {sched['node_id']} ({free}, "
                            f"{disk['kind'] or 'disk kind not reported'}).")
            if disk["allow_sd"] and disk["kind"] in ("sd", "emmc"):
                warnings.append(f"You chose to keep the data on machine {sched['node_id']}'s {disk['kind']} storage, "
                                "which wears out under steady writes.")
        if sched.get("scan_arch"):
            warnings.append(f"Machine {sched['node_id']} runs the {sched['scan_arch']} build of {name}'s images: the box "
                            "scans that build itself before approval, and the approval needs it to pass.")
        if sched["pin"]:
            warnings.append(f"Runs on machine {sched['node_id']}, not the hub: the pods are pinned to it.")
        elif disk is not None:
            warnings.append(f"Runs on the hub ({sched['node_id']}), the machine you chose.")
        elif sched["node_id"] and sched["gpu"] is None:
            warnings.append(f"Best machine is {sched['node_id']}, but it reported no hostname, so the pods are not pinned.")
        if sched["gpu"]:
            warnings.append(f"Uses {sched['gpu']['count']} graphics card(s) on machine {sched['node_id']}.")
    if bundle is None:
        warnings.append("The app's manifest folder could not be read.")
    objects = [obj]
    target = {"kind": "app", "id": app.id}
    plan = {
        "summary": _SUMMARY[action_type].format(name=name, to=to_version or "", frm=frm or "the current version"),
        "objects": objects, "images": images, "volumes": volumes, "nodes": nodes, "warnings": warnings,
        "app_status": status or "not_installed",
    }
    if paths:
        plan["network_paths"] = paths
    if "egress" in obj:
        plan["egress"] = obj["egress"]
    if "agent" in obj:
        plan["agent"] = obj["agent"]
    return {"plan": plan, "plan_sha256": plan_hash(action_type, params, target, objects), "target": target}


# ---- what an executor receives and may report --------------------------------------------

_PROGRESS: ContextVar[Callable[[str, int], None] | None] = ContextVar("onemind_progress", default=None)


def report_progress(step: str, pct: int) -> None:
    """Called by an executor: tell the owner what step it is on. A no-op outside an action."""
    cb = _PROGRESS.get()
    if cb is not None:
        cb(step, max(0, min(100, int(pct))))


def set_progress_callback(cb: Callable[[str, int], None] | None):
    return _PROGRESS.set(cb)


def reset_progress_callback(token) -> None:
    _PROGRESS.reset(token)


@dataclass(frozen=True)
class AppCredentialGrant:
    """The generated login handed to the executor so it can create the app's Secret. Never logged."""

    secret_name: str
    username: str | None
    password: str = field(repr=False, default="")


@dataclass(frozen=True)
class ExecContext:
    params: dict = field(default_factory=dict)
    settings: dict = field(default_factory=dict)  # settings to apply (configure: new; others: stored)
    credentials: AppCredentialGrant | None = None
    restart: bool = True  # app.configure: roll the workloads after the settings are written (§12.22 restart: false)
    # The app's declared secrets with their current values (executors.AppSecret; appsecrets/).
    # Never shown in a repr, step, result or log line.
    secrets: tuple = field(default=(), repr=False)
    # §12.22 dependency network paths: the approved (provider, Service port) pairs to open (the
    # plan's network_paths). dependency_sync: the executor reconciles the app's paths (opens these,
    # closes the ones its own onemind-dependencies policy names but these do not; app.remove closes all).
    dependency_paths: tuple[tuple[str, int], ...] = ()
    dependency_sync: bool = False
    # CORE-FABRIC-4 (#171): placement.schedule for an install or update (pin to a machine, GPU request).
    placement: dict | None = None
    # app.update and app.rollback (appstore/releases.py): run while the app is stopped, after its workloads
    # are scaled to zero and before the release is applied. It takes the pre-update data snapshot (update)
    # or keeps the current data and puts the pre-update data back (rollback). It returns None when done,
    # or why it could not; the executor then starts the app again as it was and the action fails.
    data_step: Callable[[list[dict]], str | None] | None = field(default=None, repr=False)


# ---- sealed credentials (PD-07) ----------------------------------------------------------


class CredentialRow(Base):
    __tablename__ = "app_credentials"
    app_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    username: Mapped[str | None] = mapped_column(String(128), nullable=True)
    sealed: Mapped[str] = mapped_column(Text)  # hex(nonce || AES-256-GCM ciphertext)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


CREDENTIALS_SCHEMA = FeatureSchema("credentials")


def credentials_spec(app: AppEntry) -> dict | None:
    c = (app.manifest.get("spec") or {}).get("credentials")
    return c if isinstance(c, dict) else None


class CredentialStore(SqlRepository):
    """Generated app passwords, encrypted with AES-256-GCM under a key file next to the audit log.

    The key file is created 0600 on first use. The app id is bound in as associated data, so a
    row copied to another app does not decrypt. Backups must include the key file with the
    database (docs/leap/core/APP-LIFECYCLE.md).
    """

    def __init__(self, db: Database, key_path: Path):
        super().__init__(db)
        self.key_path = key_path

    def _key(self) -> bytes:
        try:
            return bytes.fromhex(self.key_path.read_text().strip())
        except FileNotFoundError:
            pass
        self.key_path.parent.mkdir(parents=True, exist_ok=True)
        key = secrets.token_bytes(32)
        # Write the whole key to a private temp file, flush it to the disk, then hard-link it into
        # place (keyfile.py): the link is atomic and fails if the key exists, so neither a concurrent
        # reader nor the next start after a power cut sees a half-written key, and nobody overwrites
        # a key that already sealed passwords.
        if not create_once(self.key_path, key.hex().encode()):  # another request created it first
            return bytes.fromhex(self.key_path.read_text().strip())
        return key

    def has(self, app_id: str) -> bool:
        with self.db.session() as s:
            return s.get(CredentialRow, app_id) is not None

    def ensure(self, app: AppEntry, now: datetime) -> tuple[AppCredentialGrant | None, bool]:
        """The app's login: the stored one, or a freshly generated one. (grant, generated_now)."""
        spec = credentials_spec(app)
        if spec is None:
            return None, False
        username = spec.get("username") if isinstance(spec.get("username"), str) else None
        with self.db.session() as s:
            row = s.get(CredentialRow, app.id)
        generated = row is None
        if row is None:
            password = secrets.token_urlsafe(24)
            nonce = secrets.token_bytes(12)
            ct = AESGCM(self._key()).encrypt(nonce, password.encode(), app.id.encode())
            with self.db.session.begin() as s:
                s.execute(
                    self.db.insert()(CredentialRow)
                    .values(app_id=app.id, username=username, sealed=(nonce + ct).hex(), created_at=now)
                    .on_conflict_do_nothing(index_elements=[CredentialRow.app_id])
                )
            with self.db.session() as s:  # re-read: a concurrent writer may have won
                row = s.get(CredentialRow, app.id)
        return AppCredentialGrant(f"{app.id}-credentials", row.username, self._open(row)), generated

    def _open(self, row: CredentialRow) -> str:
        raw = bytes.fromhex(row.sealed)
        return AESGCM(self._key()).decrypt(raw[:12], raw[12:], row.app_id.encode()).decode()

    def reveal(self, app_id: str) -> dict | None:
        with self.db.session() as s:
            row = s.get(CredentialRow, app_id)
        if row is None:
            return None
        return {"username": row.username, "password": self._open(row)}

    def delete(self, app_id: str) -> bool:
        with self.db.session.begin() as s:
            return s.execute(delete(CredentialRow).where(CredentialRow.app_id == app_id)).rowcount > 0

    def stored_ids(self) -> set[str]:
        with self.db.session() as s:
            return set(s.scalars(select(CredentialRow.app_id)))
