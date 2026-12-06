"""Gateway settings, read from the ONEMIND_* environment variables of contract section 1."""

from __future__ import annotations

import hashlib
import os
import socket
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, TypeVar
from urllib.parse import urlsplit

from .sections import load_section, load_sections, section_name

T = TypeVar("T")

# Repo-relative location of the app manifest schema (owned by the apps/sdk stream).
_REPO_SCHEMA = Path(__file__).resolve().parents[2] / "sdk" / "schema" / "onemind.app.schema.json"
# Location inside the container image (the Dockerfile copies sdk/schema there when it exists).
_IMAGE_SCHEMA = Path("/opt/onemind/sdk/schema/onemind.app.schema.json")


MACHINE_ID_PATHS = (Path("/etc/machine-id"), Path("/var/lib/dbus/machine-id"))


def _hash_id(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()[:12]


def derive_node_id(paths: tuple[Path, ...] = MACHINE_ID_PATHS, hostname: str | None = None) -> str:
    """Stable node id, the same chain onemindd uses (contract section 1); never the raw machine-id.

    sha256(/etc/machine-id), else sha256(/var/lib/dbus/machine-id), else sha256("hostname:" +
    hostname), first 12 hex characters each. Never None, so /v1/instance always has a string.
    """
    for path in paths:
        try:
            raw = path.read_text().strip()
        except OSError:
            continue
        if raw:
            return _hash_id(raw)
    return _hash_id("hostname:" + (hostname or socket.gethostname() or "unknown"))


def _opt_path(value: str | None) -> Path | None:
    return Path(value) if value else None


def _env_int(env, name: str, default: int | None) -> int | None:
    raw = (env.get(name) or "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        raise ValueError(f"{name} must be a whole number") from None
    if value < 0:
        raise ValueError(f"{name} must not be negative")
    return value


@dataclass(frozen=True)
class Settings:
    tokens_file: Path | None
    db_url: str
    apps_dir: Path
    dashboard_dist: Path | None
    executor: str
    nats_url: str | None
    audit_path: Path
    node_id: str | None
    instance_name: str
    app_schema_path: Path | None
    kubectl: str
    executor_timeout_s: float
    host: str
    port: int
    # §11.2: the gateway URL written into an app's agent Secret. None = derived (gateway_url()).
    public_url: str | None = None
    # ONEMIND_AGENT_URL: the gateway URL app pods use (written into the agent Secret). None = same
    # as gateway_url(). It exists because pods verify the gateway's HTTPS cert against the box CA:
    # that cert has DNS names only, so pods must dial a name (hub.onemind.internal), not a LAN IP.
    agent_url: str | None = None
    # §11.1 dev override: skip the §10.3 scan check. Only honoured with the noop executor.
    allow_unscanned: bool = False
    # ONEMIND_AUDIT_MAX_BYTES (default 0 = never rotate, until the backup unit also copies segments; set e.g. 16777216 to rotate) and ONEMIND_AUDIT_KEEP_SEGMENTS (unset = keep all).
    audit_max_bytes: int = 16 * 1024 * 1024
    audit_keep_segments: int | None = None
    # ONEMIND_CATALOG_DIR: where `onemind catalog sync` keeps the signed Market catalog (None = the
    # image's apps only).
    catalog_dir: Path | None = None
    # ONEMIND_PRELOADED_INDEX: the starter apps' images the OS image ships (os/rootfs/fetch-starter-images.py,
    # appstore/preloaded.py). A missing file means none; empty turns the feature off.
    preloaded_index: Path | None = Path("/usr/lib/onemind/starter-images/index.json")
    # The optional machines layer (os/rootfs/layers/machines): pinned KubeVirt and CDI manifests.
    machines_extension_dir: Path = Path("/usr/lib/onemind/extensions/machines")
    # ONEMIND_MACHINES_ALLOW_TAG_IMAGES: let Turn on apply operators whose images are tags, not digests.
    # Off by default until LT-MACH-2 records the digests; a lab switch, never set on a shipped box.
    machines_allow_tag_images: bool = False
    # ONEMIND_TRIAL_FILE: the flag onemind-firstboot writes when the box first booted from a trial image (a VM
    # download, Lane L3). The file exists = a trial box; a missing file or an unset variable = a real box.
    trial_file: Path | None = None
    # Per-feature sections (sections.py), keyed by section name. Read them with section().
    sections: dict[str, Any] = field(default_factory=dict, compare=False, repr=False)

    def section(self, cls: type[T]) -> T:
        """The loaded settings section `cls`; its defaults if Settings was built without it."""
        found = self.sections.get(section_name(cls))
        return found if found is not None else load_section(cls, {})

    def gateway_url(self) -> str:
        """ONEMIND_PUBLIC_URL, else http://<host>:<port>.

        A wildcard listen address is replaced by this machine's hostname: on the hub, k3s's
        CoreDNS resolves node hostnames (its NodeHosts entries), so app pods can reach it.
        """
        if self.public_url:
            return self.public_url
        host = self.host
        if host in ("", "0.0.0.0", "::", "[::]"):
            host = socket.gethostname() or "localhost"
        if ":" in host and not host.startswith("["):
            host = f"[{host}]"
        return f"http://{host}:{self.port}"

    def agent_gateway_url(self) -> str:
        """ONEMIND_AGENT_URL, else gateway_url(): the URL written into an app's agent Secret."""
        return self.agent_url or self.gateway_url()

    def check(self) -> None:
        """Startup refusals that do not depend on how Settings was built."""
        if self.allow_unscanned and self.executor != "noop":
            raise ValueError(
                "ONEMIND_ALLOW_UNSCANNED=1 is refused with the kubernetes executor "
                "(contract §11.1: nothing unscanned runs)"
            )

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "Settings":
        env = os.environ if env is None else env
        data_dir = Path(env.get("ONEMIND_DATA_DIR", "./data"))
        schema = _opt_path(env.get("ONEMIND_APP_SCHEMA"))
        if schema is None:
            schema = next((p for p in (_REPO_SCHEMA, _IMAGE_SCHEMA) if p.is_file()), None)
        executor = env.get("ONEMIND_EXECUTOR", "noop")
        if executor not in ("noop", "kubernetes"):
            raise ValueError(f"ONEMIND_EXECUTOR must be 'noop' or 'kubernetes', got {executor!r}")
        nats_url = env.get("ONEMIND_NATS_URL", "nats://127.0.0.1:4222")
        public_url = (env.get("ONEMIND_PUBLIC_URL") or "").strip().rstrip("/") or None
        if public_url is not None:
            parsed = urlsplit(public_url)
            if parsed.scheme not in ("http", "https") or not parsed.netloc:
                raise ValueError("ONEMIND_PUBLIC_URL must be an http:// or https:// URL")
        agent_url = (env.get("ONEMIND_AGENT_URL") or "").strip().rstrip("/") or None
        if agent_url is not None:
            parsed = urlsplit(agent_url)
            if parsed.scheme not in ("http", "https") or not parsed.netloc:
                raise ValueError("ONEMIND_AGENT_URL must be an http:// or https:// URL")
        allow = env.get("ONEMIND_ALLOW_UNSCANNED", "").strip().lower()
        if allow not in ("", "0", "false", "no", "1", "true", "yes"):
            raise ValueError("ONEMIND_ALLOW_UNSCANNED must be 1 or 0")
        settings = cls(
            tokens_file=_opt_path(env.get("ONEMIND_TOKENS_FILE")),
            db_url=env.get("ONEMIND_DB_URL", f"sqlite:///{data_dir / 'onemind.db'}"),
            apps_dir=Path(env.get("ONEMIND_APPS_DIR", "./apps")),
            dashboard_dist=_opt_path(env.get("ONEMIND_DASHBOARD_DIST")),
            executor=executor,
            nats_url=nats_url or None,
            audit_path=Path(env.get("ONEMIND_AUDIT_PATH", str(data_dir / "audit.jsonl"))),
            node_id=env.get("ONEMIND_NODE_ID") or derive_node_id(),
            instance_name=env.get("ONEMIND_INSTANCE_NAME", "OneMind"),
            app_schema_path=schema,
            kubectl=env.get("ONEMIND_KUBECTL", "kubectl"),
            executor_timeout_s=float(env.get("ONEMIND_EXECUTOR_TIMEOUT_S", "300")),
            host=env.get("ONEMIND_HOST", "0.0.0.0"),
            port=int(env.get("ONEMIND_PORT", "8080")),
            public_url=public_url,
            agent_url=agent_url,
            allow_unscanned=allow in ("1", "true", "yes"),
            audit_max_bytes=_env_int(env, "ONEMIND_AUDIT_MAX_BYTES", 0),
            audit_keep_segments=_env_int(env, "ONEMIND_AUDIT_KEEP_SEGMENTS", None),
            catalog_dir=_opt_path(env.get("ONEMIND_CATALOG_DIR")),
            preloaded_index=_opt_path(env.get("ONEMIND_PRELOADED_INDEX", "/usr/lib/onemind/starter-images/index.json")),
            machines_extension_dir=Path(env.get("ONEMIND_MACHINES_EXTENSION_DIR", "/usr/lib/onemind/extensions/machines")),
            machines_allow_tag_images=env.get("ONEMIND_MACHINES_ALLOW_TAG_IMAGES", "").strip().lower() in ("1", "true", "yes"),
            trial_file=_opt_path(env.get("ONEMIND_TRIAL_FILE")),
            sections=load_sections(env),
        )
        settings.check()
        return settings
