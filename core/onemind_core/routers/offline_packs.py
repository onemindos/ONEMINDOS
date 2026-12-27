# SPDX-License-Identifier: Apache-2.0
"""Offline packs on this box (offline first boot, founder call 2026-12-07): see what is there and whether it is genuine.

- GET /v1/packs: every pack folder in the packs directory with its state (signature, format, CPU, file sizes),
  how many pack-signing keys the OS trusts, and a plain message. Cheap: files are not hashed here, but a file
  the full check already hashed (and that did not change since) counts.
- GET /v1/packs/{folder}: the full check of one pack, hashing every file, with a result per file.

Owner only, read only. Adopting a verified pack (models into Legacy, books into the Library, maps, app images)
is the next step and will be an owner-approved action; nothing here moves or installs a file.
"""

from __future__ import annotations

from fastapi import Depends, FastAPI

from ..auth import Principal
from ..context import Gateway
from ..errors import ApiError, error_responses
from ..identity.scopes import register_route_scope
from ..offline_packs import PackCheck, PackChecker, PackList, PacksSettings

ORDER = 312
register_route_scope("GET,HEAD", r"/v1/packs", ("system:admin",))
register_route_scope("GET,HEAD", r"/v1/packs/[^/]+", ("system:admin",))


def register(app: FastAPI, gw: Gateway) -> None:
    checker = PackChecker(gw.settings.section(PacksSettings))
    app.state.offline_packs = checker
    security = {"security": [{"bearer": ["system:admin"]}]}

    def owner(p: Principal, what: str) -> None:
        if not p.is_owner:
            gw.audit.append("authz.denied", p.as_dict(), None, {"attempted": what, "reason": "permission_denied"})
            raise ApiError(403, "permission_denied", "only an owner may see the offline packs on this box")

    @app.get("/v1/packs", tags=["storage"], operation_id="packs.list", response_model=PackList,
             responses=error_responses(401, 403), openapi_extra=security)
    def packs_list(p: Principal = Depends(gw.principal)) -> PackList:
        """The offline packs on this box and the state of each (signature, format, CPU, sizes). Files are not
        hashed here; GET /v1/packs/{folder} does the full check. Owner only."""
        owner(p, "list offline packs")
        return checker.list()

    @app.get("/v1/packs/{folder}", tags=["storage"], operation_id="packs.check", response_model=PackCheck,
             responses=error_responses(401, 403, 404), openapi_extra=security)
    def packs_check(folder: str, p: Principal = Depends(gw.principal)) -> PackCheck:
        """The full check of one pack: the signature, the format, and the size and sha256 of every file, with a
        result per file. A large pack takes as long as reading it once; unchanged files are not hashed again. Owner only."""
        owner(p, "check an offline pack")
        found = checker.check(folder)
        if found is None:
            raise ApiError(404, "not_found", "no offline pack folder with that name")
        return found
