# SPDX-License-Identifier: Apache-2.0
"""Desktop app updates served from the owner's own box (founder decision 2026-12-02 #5; desktop/docs/UPDATER.md §3 C).

The box hands the desktop app what sits in its update folder and nothing else:

    <gateway state>/desktop-updates/<channel>/latest.json   the signed release's manifest (Tauri's static format)
    <gateway state>/desktop-updates/<channel>/<artifact>    the files it names, by file name

The box never signs anything and cannot forge an update: the app checks the Ed25519 signature of every download
against the public key built into it before installing. Until the update-signing key exists (the key ceremony, Step 5)
no folder is filled and the app keeps its updater off with an honest note. What the box can do is hold an update back,
which is the point: the household stays on what the owner put on the box, with no outside account.

GET /v1/desktop/update/{channel}/{platform} answers Tauri's dynamic format for one platform (`darwin-aarch64`, ...)
with the download pointing back at the box, or 204 when the box has nothing for it. The app compares versions itself
(newer only) and fetches the file over the same pinned connection.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, Request, Response
from fastapi.responses import FileResponse, JSONResponse

from ..auth import Principal
from ..context import Gateway
from ..errors import ApiError, error_responses
from ..identity.scopes import register_route_scope

ORDER = 302
CHANNELS = ("stable", "dev")
PLATFORM_RE = re.compile(r"^(darwin|windows|linux)-(aarch64|x86_64|armv7|i686)$")
FILE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,159}$")
VERSION_RE = re.compile(r"^\d+\.\d+\.\d+(-[0-9A-Za-z.-]+)?(\+[0-9A-Za-z.-]+)?$")
MAX_MANIFEST = 64 * 1024

register_route_scope("GET,HEAD", r"/v1/desktop/update/[^/]+/[^/]+", ("instance:read",))
register_route_scope("GET,HEAD", r"/v1/desktop/update/files/[^/]+/[^/]+", ("instance:read",))


def update_dir(gw: Gateway) -> Path:
    return Path(gw.settings.audit_path).parent / "desktop-updates"


def offer(root: Path, channel: str, platform: str, base: str) -> dict | None:
    """The one platform's entry of `<root>/<channel>/latest.json`, its URL rewritten to the box, or None.

    Every field is checked: a version that is not semver, a missing signature, or a URL whose file name is unsafe or
    not in the folder makes the manifest count as absent (the app is told nothing rather than something odd)."""
    path = root / channel / "latest.json"
    try:
        if path.stat().st_size > MAX_MANIFEST:
            return None
        m = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(m, dict) or not isinstance(m.get("platforms"), dict):
        return None
    entry = m["platforms"].get(platform)
    version = m.get("version")
    if not isinstance(entry, dict) or not isinstance(version, str) or not VERSION_RE.match(version):
        return None
    sig, url = entry.get("signature"), entry.get("url")
    if not isinstance(sig, str) or not sig.strip() or not isinstance(url, str):
        return None
    name = url.rstrip("/").rsplit("/", 1)[-1]
    if not FILE_RE.match(name) or not (root / channel / name).is_file():
        return None
    out = {"version": version, "url": f"{base}/v1/desktop/update/files/{channel}/{name}", "signature": sig.strip()}
    for k in ("notes", "pub_date"):
        if isinstance(m.get(k), str):
            out[k] = m[k][:4000]
    return out


def register(app: FastAPI, gw: Gateway) -> None:
    principal = gw.principal

    @app.get("/v1/desktop/update/{channel}/{platform}", operation_id="desktop.update_check", tags=["desktop"],
             responses={204: {"description": "The box has no desktop update for this channel and platform"},
                        **error_responses(401, 403, 422)},
             openapi_extra={"security": [{"bearer": ["instance:read"]}]})
    def update_check(channel: Literal["stable", "dev"], platform: str, request: Request, _: Principal = Depends(principal)):
        """The desktop app's update offer from this box: version, signature, notes and a download on this box. The app
        verifies the signature with its built-in key and installs only a newer version, and only after a click."""
        if not PLATFORM_RE.match(platform):
            raise ApiError(422, "conflict", "platform must look like darwin-aarch64", reason="bad_platform")
        # The download points back at this box as the request reached it. The desktop app keeps only the path and joins
        # it to the box address it is using (home, mesh, domain or relay), so the file comes over the same pinned path.
        found = offer(update_dir(gw), channel, platform, str(request.base_url).rstrip("/"))
        if found is None:
            return Response(status_code=204)
        return JSONResponse(found, headers={"Cache-Control": "no-store"})

    @app.get("/v1/desktop/update/files/{channel}/{name}", operation_id="desktop.update_file", tags=["desktop"],
             response_class=FileResponse,
             responses={200: {"description": "A signed desktop update file",
                              "content": {"application/octet-stream": {"schema": {"type": "string", "format": "binary"}}}},
                        **error_responses(401, 403, 404)},
             openapi_extra={"security": [{"bearer": ["instance:read"]}]})
    def update_file(channel: Literal["stable", "dev"], name: str, _: Principal = Depends(principal)):
        """One file of a desktop update, by name, from this box's update folder only."""
        path = update_dir(gw) / channel / name
        if not FILE_RE.match(name) or name == "latest.json" or not path.is_file():
            raise ApiError(404, "not_found", "This box has no such desktop update file.")
        return FileResponse(path, media_type="application/octet-stream", filename=name)
