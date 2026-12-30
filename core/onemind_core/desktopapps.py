# SPDX-License-Identifier: Apache-2.0
"""Desktop apps from Flathub (issue #1097, D-026, D-027): trust the source, search, install, update, remove, launch.

Debian 13 packages Flatpak, so OneMind builds none of it. The box side is `onemindd host serve`
(internal/flatpak): it drives one Flatpak installation on /data, so the apps survive a reboot and an A/B update,
and writes every app's sandbox (no host files, no home folder, one granted folder). This module is the gateway's
half, and it holds no desired state of its own: Flatpak's installation is the truth, read from the host each time.

Rules this module keeps:
- Installing, updating, removing and launching require owner approval (risk "actuate").
  The request and approval are checked against the host so a stale card is refused.
- Flathub is a trusted source only after its own owner-approved request (`desktop.source.trust`, founder
  2026-12-06: "app downloads go through the gateway, with trusted-source rules"). Only an owner may ask for it (an
  agent cannot), the host adds the remote only for that action, and an install is refused while it is missing.
- A launch opens the app on the box's own screen (the desktop session) by default, or in the streaming session.
- The host's list of Flathub apps is read through the gateway, never from the browser, so the dashboard needs no
  new network rule and the box's own remote is the only one used.
- When the host service or Flatpak is missing the routes say `available: false` with the reason; a request is
  refused instead of filed (nothing is approved that could not run).
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel, Field

from .actions import FeatureAction
from .auth import Principal
from .context import Gateway
from .desktopapp_params import DESKTOP_APP_INSTALL, FlatpakAppParams, LaunchParams, SourceParams
from .errors import ApiError
from .executors import ExecResult
from .sections import config_section
from .storage import StorageClient, StorageTimeout, StorageUnavailable

log = logging.getLogger("onemind.desktopapps")
TYPES = {"install": DESKTOP_APP_INSTALL, "update": "desktop.app.update", "remove": "desktop.app.remove"}
LAUNCH = "desktop.app.launch"
SOURCE_TYPES = {"trust": "desktop.source.trust", "untrust": "desktop.source.untrust"}
FLATHUB = "flathub"
STREAM_APP = "desktop-apps"  # the Neko app that streams the session (apps/_bases/desktop, #799)
UNAVAILABLE = ("flatpak_unavailable",
               "This box cannot run desktop apps yet: the host service that drives Flatpak is not reachable.")
SANDBOX = ["no files of the box except one folder of its own", "no home folder", "no way back out to the box"]


@config_section("desktopapps")
@dataclass(frozen=True)
class DesktopAppsSettings:
    host_socket: Path = Path("/run/onemind/host.sock")   # ONEMIND_DESKTOPAPPS_HOST_SOCKET
    host_timeout_s: float = 1200.0                       # ONEMIND_DESKTOPAPPS_HOST_TIMEOUT_S: an install downloads
    read_timeout_s: float = 60.0                         # ONEMIND_DESKTOPAPPS_READ_TIMEOUT_S: search and list

    def validate(self) -> None:
        if not self.host_socket.is_absolute():
            raise ValueError("ONEMIND_DESKTOPAPPS_HOST_SOCKET must be an absolute path")
        if not 1 <= self.host_timeout_s <= 3600 or not 1 <= self.read_timeout_s <= 600:
            raise ValueError("ONEMIND_DESKTOPAPPS_HOST_TIMEOUT_S must be 1-3600 and ..._READ_TIMEOUT_S 1-600")


class FlatpakHostError(Exception):
    """The host refused or could not do it: a stable `reason` and a sentence for the owner."""

    def __init__(self, reason: str, message: str):
        super().__init__(message)
        self.reason, self.message = reason, message


class FlatpakHost(Protocol):
    def status(self) -> tuple[bool, str, str, list[dict]]:
        """(available, reason, message, installed apps)."""

    def sources(self) -> list[str]:
        """The remotes the box's installation trusts (read from the host each time)."""

    def search(self, q: str) -> list[dict]: ...
    def install(self, app_id: str) -> None: ...
    def update(self, app_id: str) -> None: ...
    def remove(self, app_id: str) -> None: ...
    def launch(self, app_id: str, where: str = "screen", launch_generation: str | None = None) -> None: ...
    def trust(self, source: str) -> None: ...
    def untrust(self, source: str) -> None: ...


class HostFlatpakClient:
    """The real FlatpakHost: JSON over the host service's Unix socket (internal/host/flatpak.go)."""

    def __init__(self, s: DesktopAppsSettings):
        self.read = StorageClient(s.host_socket, s.read_timeout_s)
        self.write = StorageClient(s.host_socket, s.host_timeout_s)

    def _call(self, client: StorageClient, method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
        try:
            status, doc = client.call(method, path, body)
        except StorageUnavailable:
            raise FlatpakHostError(*UNAVAILABLE) from None
        except StorageTimeout:
            raise FlatpakHostError("host_timeout", "The host service did not answer in time; check the app list before trying again.") from None
        return status, doc if isinstance(doc, dict) else {}

    def _ok(self, status: int, doc: dict) -> dict:
        if status == 200:
            return doc
        if status == 409 and isinstance(doc.get("reason"), str):
            raise FlatpakHostError(doc["reason"], str(doc.get("message") or "The host refused."))
        raise FlatpakHostError("host_error", "The host service could not do it; see the box's journal.")

    def status(self) -> tuple[bool, str, str, list[dict]]:
        try:
            status, doc = self._call(self.read, "GET", "/v1/flatpak")
        except FlatpakHostError as e:
            return False, e.reason, e.message, []
        if status == 200 and doc.get("available") is True:
            return True, "", "", [a for a in doc.get("installed") or [] if isinstance(a, dict)]
        why = doc.get("unavailable_reason") if status == 200 else None
        return False, "flatpak_unavailable", f"This box cannot run desktop apps yet: {why or 'the host service gave no answer.'}", []

    def sources(self) -> list[str]:
        try:
            status, doc = self._call(self.read, "GET", "/v1/flatpak")
        except FlatpakHostError:
            return []
        names = doc.get("trusted_sources") if status == 200 else None
        return [n for n in names if isinstance(n, str)] if isinstance(names, list) else []

    def search(self, q: str) -> list[dict]:
        from urllib.parse import quote
        doc = self._ok(*self._call(self.read, "GET", f"/v1/flatpak/search?q={quote(q, safe='')}"))
        return [a for a in doc.get("results") or [] if isinstance(a, dict)]

    def install(self, app_id: str) -> None:
        self._ok(*self._call(self.write, "POST", f"/v1/flatpak/apps/{app_id}/install"))

    def update(self, app_id: str) -> None:
        self._ok(*self._call(self.write, "POST", f"/v1/flatpak/apps/{app_id}/update"))

    def remove(self, app_id: str) -> None:
        self._ok(*self._call(self.write, "DELETE", f"/v1/flatpak/apps/{app_id}"))

    def launch(self, app_id: str, where: str = "screen", launch_generation: str | None = None) -> None:
        body = {"launch_generation": launch_generation} if launch_generation else None
        self._ok(*self._call(self.read, "POST", f"/v1/flatpak/apps/{app_id}/launch?where={where}", body))

    def trust(self, source: str) -> None:
        self._ok(*self._call(self.write, "POST", f"/v1/flatpak/sources/{source}"))

    def untrust(self, source: str) -> None:
        self._ok(*self._call(self.write, "DELETE", f"/v1/flatpak/sources/{source}"))


class FlathubApp(BaseModel):
    """One app: from the Flathub search, or installed (then `installed`, `update_available` and `folder` are set)."""

    app_id: str
    name: str = ""
    summary: str = ""
    version: str = ""
    icon_png: str | None = Field(default=None, max_length=32 * 1024, description="Base64 PNG from the local AppStream cache.")
    installed: bool = False
    update_available: bool = False
    folder: str | None = None


class CuratedApp(BaseModel):
    """A desktop app OneMind suggests (Market 2.0 task 8), with what Flathub says about it and the risk the owner sees."""

    app_id: str
    name: str
    category: str
    licence: str
    verified_by: str | None = Field(default=None, description="Who Flathub verified the app for; null for an unverified build.")
    risk: str = Field(description="green: verified on Flathub and open licence; amber: anything else, shown before approval")
    note: str
    installed: bool = False


# Checked against the Flathub API (https://flathub.org/api/v2/appstream/<id>) on 2026-12-02: id, licence and the
# flathub::verification metadata. Google Chrome (com.google.Chrome, LicenseRef-proprietary, not verified, downloads the
# vendor .deb at install) is not offered until the founder decides MARKET-Z4; any app can still be installed by its ID.
CURATED: tuple[dict, ...] = (
    {"app_id": "com.brave.Browser", "name": "Brave", "category": "browser", "licence": "MPL-2.0", "verified_by": "Brave Software",
     "note": "Verified on Flathub by its publisher."},
    {"app_id": "org.mozilla.firefox", "name": "Firefox", "category": "browser", "licence": "MPL-2.0", "verified_by": "Mozilla",
     "note": "Verified on Flathub by its publisher."},
    {"app_id": "org.chromium.Chromium", "name": "Chromium", "category": "browser", "licence": "BSD-3-Clause and others",
     "verified_by": None, "note": "Community build, not verified on Flathub."},
)


def curated(installed_ids: set[str]) -> list[dict]:
    return [{**c, "risk": "green" if c["verified_by"] else "amber", "installed": c["app_id"] in installed_ids} for c in CURATED]


# Desktop apps people ask for that have no native Linux build to install yet, said plainly with what to use instead.
# Hermes Desktop, checked 2026-12-06: the GitHub releases of NousResearch/hermes-agent (v0.23.6 and the canary builds)
# attach no files (https://api.github.com/repos/NousResearch/hermes-agent/releases); the official desktop guide says
# "Linux AppImages are built on canary and opt-in --with linux stable releases, but no download page lists them yet"
# and points Linux at a source install (https://hermes-agent.nousresearch.com/docs/user-guide/desktop); Flathub has no
# Hermes app (search of https://flathub.org/api/v2/search). So nothing is pinned or downloaded: OneMind installs a
# build only from a pinned, checked source. The card offers the path that works today.
NOT_NATIVE: tuple[dict, ...] = (
    {"name": "Hermes Desktop", "upstream": "https://github.com/NousResearch/hermes-agent", "checked": "2026-12-06",
     "why": "Nous Research publishes no Linux download of Hermes Desktop yet (no AppImage, Flatpak or .deb on its "
            "releases or download page), so the box has nothing it can check and install.",
     "alternative_app": "hermes-agent", "alternative_name": "Hermes Agent",
     "alternative": "Install Hermes Agent from the Market: it runs on the box and its web dashboard opens in a OneMind "
                    "window. Hermes Desktop on a Mac or Windows computer can also connect to the box's Hermes."},
)


def not_native(app_states: dict) -> list[dict]:
    out = []
    for c in NOT_NATIVE:
        st = app_states.get(c["alternative_app"])
        out.append({**c, "native_linux": False, "alternative_installed": bool(st and st.status == "installed")})
    return out


class ServiceInfo(BaseModel):
    available: bool
    reason: str | None = None
    message: str | None = None
    remote: str
    sandbox: list[str]
    trusted_sources: list[str] = Field(default=[], description="Remotes an owner approved (desktop.source.trust). Installs need `flathub` here.")


class NotNativeApp(BaseModel):
    """A desktop app with no native Linux build to install yet, the reason, and the path that works today."""

    name: str
    upstream: str
    checked: str
    why: str
    native_linux: bool = False
    alternative_app: str
    alternative_name: str
    alternative: str
    alternative_installed: bool = False


class StreamInfo(BaseModel):
    app_id: str
    installed: bool


class DesktopAppsView(BaseModel):
    service: ServiceInfo
    installed: list[FlathubApp]
    stream: StreamInfo
    curated: list[CuratedApp] = []
    not_native: list[NotNativeApp] = []


class SearchResult(BaseModel):
    results: list[FlathubApp]


class DesktopAppsService:
    def __init__(self, gw: Gateway, host: FlatpakHost | None = None, screen_generation=lambda: None):
        self.gw = gw
        self.host: FlatpakHost = host or HostFlatpakClient(gw.settings.section(DesktopAppsSettings))
        self.screen_generation = screen_generation

    # ---- reads -----------------------------------------------------------------------------
    def stream(self) -> dict:
        st = self.gw.repo.list_app_states().get(STREAM_APP)
        return {"app_id": STREAM_APP, "installed": bool(st and st.status == "installed")}

    def view(self) -> dict:
        ok, reason, message, apps = self.host.status()
        return {"service": {"available": ok, "reason": None if ok else reason, "message": None if ok else message,
                            "remote": FLATHUB, "sandbox": SANDBOX, "trusted_sources": self.host.sources() if ok else []},
                "installed": apps, "stream": self.stream(),
                "curated": curated({str(a.get("app_id")) for a in apps}),
                "not_native": not_native(self.gw.repo.list_app_states())}

    def search(self, q: str) -> dict:
        try:
            return {"results": self.host.search(q)}
        except FlatpakHostError as e:
            raise ApiError(409, "policy_refused", e.message, reason=e.reason) from None

    # ---- approvals ------------------------------------------------------------------------
    def refusal(self, kind: str, params: dict) -> tuple[str, str] | None:
        """Why this change cannot be filed or approved now, as (reason, message), or None."""
        ok, reason, message, apps = self.host.status()
        if not ok:
            return reason, message
        if kind in SOURCE_TYPES:
            trusted = FLATHUB in self.host.sources()
            if kind == "trust" and trusted:
                return "already_trusted", "Flathub is already a trusted source on this box."
            if kind == "untrust" and not trusted:
                return "source_not_trusted", "Flathub is not a trusted source on this box."
            if kind == "untrust" and apps:
                return "source_in_use", "Remove the desktop apps installed from Flathub first."
            return None
        have = {a.get("app_id") for a in apps}
        app_id = params["app_id"]
        if kind == "install" and app_id not in have and FLATHUB not in self.host.sources():
            return ("source_not_trusted", "Flathub is not a trusted source on this box yet. Ask to trust it first; "
                    "an owner approves that once, then installs can be requested.")
        if kind == "install" and app_id in have:
            return "already_installed", f"{app_id} is already installed."
        if kind != "install" and app_id not in have:
            return "not_installed", f"{app_id} is not installed."
        if kind == "update" and not any(a.get("app_id") == app_id and a.get("update_available") for a in apps):
            return "up_to_date", f"{app_id} has no update."
        return None

    def check_request(self, kind: str):
        def check(params: dict, _: Principal) -> None:
            if (r := self.refusal(kind, params)) is not None:
                raise ApiError(409, "policy_refused", r[1], reason=r[0])
        return check

    def recheck(self, kind: str):
        def check(a) -> str | None:
            r = self.refusal(kind, a.params)
            return r[1] if r else None
        return check

    def runner(self, kind: str):
        done = {"install": "installed, sandboxed to its own folder", "update": "updated",
                "remove": "removed (its folder of files stays)", "launch": "opened",
                "trust": "is now a trusted source", "untrust": "is no longer a trusted source"}

        def run(a, finish) -> None:
            app_id = a.params.get("app_id") or a.params.get("source")
            try:
                if kind == "launch":
                    where = a.params.get("where") or "screen"
                    generation = self.screen_generation() if where == "screen" else None
                    if where == "screen" and generation is None:
                        raise FlatpakHostError("not_opened", "The app did not open because nobody is signed in on the screen.")
                    self.host.launch(app_id, where, generation)
                else:
                    getattr(self.host, kind)(app_id)
            except FlatpakHostError as e:
                reason, message = e.reason, e.message
            except Exception as e:  # noqa: BLE001 - an approved action must always end
                log.exception("desktop app %s of %s failed", kind, app_id)
                reason, message = "internal_error", f"The {kind} failed on the gateway ({type(e).__name__}); check the app list."
            else:
                if kind == "launch":
                    self.gw.audit.append("desktopapp.launched", None, a.id, {"app_id": app_id, "where": a.params.get("where") or "screen"})
                if kind in SOURCE_TYPES:
                    self.gw.audit.append(f"desktopapp.source.{kind}ed", None, a.id, {"source": app_id})
                finish(ExecResult("succeeded", f"{app_id} {done[kind]}.", steps=[{"step": f"flatpak {kind}", "app_id": app_id, "result": "ok"}]))
                return
            finish(ExecResult("failed", message, steps=[{"step": f"flatpak {kind}", "app_id": app_id, "result": reason}]))
        return run

    def register(self) -> None:
        for kind, action in TYPES.items():
            # "actuate": the box downloads and runs software. Owners ask; an agent may ask too; only an owner approves.
            self.gw.actions.register_type(action, FeatureAction(
                "actuate", self.runner(kind), frozenset({"agent"}), check=self.recheck(kind), params_model=FlatpakAppParams,
                check_request=self.check_request(kind), background=True))
        self.gw.actions.register_type(LAUNCH, FeatureAction(
            "actuate", self.runner("launch"), frozenset(), check=self.recheck("launch"), background=True,
            params_model=LaunchParams))
        for kind, action in SOURCE_TYPES.items():
            # The trusted-source rule itself: only an owner asks (no agent), only an owner approves.
            self.gw.actions.register_type(action, FeatureAction(
                "actuate", self.runner(kind), frozenset(), check=self.recheck(kind), params_model=SourceParams,
                check_request=self.check_request(kind), background=True))
