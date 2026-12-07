# SPDX-License-Identifier: Apache-2.0
"""The one switch-off gate for built-in apps (builtins.py, #603).

GET /v1/builtins was provisional and is removed (alpha truth batch): GET /v1/surfaces serves the same apps,
Settings pages, backup units and tools for every enabled manifest, built-in and Market alike.

After the app store (ORDER 130), because the signed list and the on/off switch live there; before
/mcp (ORDER 140), which builds its request-only built-in tools from the same registry.
"""

from __future__ import annotations

from fastapi import FastAPI
from starlette.middleware import Middleware

from .. import builtins
from ..context import Gateway

# Route order in the app and in /openapi.json (routers/__init__.py).
ORDER = 135


def register(app: FastAPI, gw: Gateway) -> None:
    system = app.state.appstore.system.list
    found, errors = builtins.load(system, schema=builtins.schema_path(gw.settings.app_schema_path))
    registry = builtins.Builtins(found, lambda: gw.disabled_apps(), errors)
    app.state.builtins = registry
    # Innermost (appended, not inserted): the guard's limits and headers still wrap a 409 from the gate.
    app.user_middleware.append(Middleware(builtins.BuiltinGate, builtins=registry,
                                          principal=lambda request: gw.principal(request)))
