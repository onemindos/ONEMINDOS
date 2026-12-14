# SPDX-License-Identifier: Apache-2.0
"""Scopes, role defaults, grant bundles and the route → scope table (contract §12.6, API.md §8.2).

Effective access of an identity principal = (role defaults for a session, or the token's scopes)
∩ what its kind allows ∩ its owning person's current role. Static-file tokens are not checked here:
they keep contract v0 behaviour (the `v0` bundle).

A narrowed scope (`actions:read:own`, `actions:request:app.install`, `logs:read:<app>`) satisfies only
a route that asks for exactly it. Routes here ask for the broad scope, so a narrowed grant is refused
at the route (fail closed) until the module that can filter by owner or type checks it itself.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

from ..auth import MCP_SCOPES

# The grammar and the per-kind limits live in scope_rules.py (no gateway imports, for the catalogue check);
# every name stays importable from here.
from ..scope_rules import _KIND_ONLY, _PERSON_ONLY, _SUFFIX, ALL, BASE_SCOPES, allowed_for_kind, base_of, parse_scope  # noqa: F401

READ_SCOPES = frozenset(s for s in BASE_SCOPES if s.endswith(":read"))

ROLE_SCOPES: dict[str, frozenset[str]] = {
    "owner": frozenset({ALL}),
    "adult": frozenset((READ_SCOPES - {"users:read"}) | {
        "logs:read", "notifications:write", "tokens:self", "actions:request", "files:share", "data:write", "work:write",
        "files:use", "photos:use", "builtin-records:write",
    }),
    # Every household role carries the data ceiling so a grant the owner approved for that person works
    # in their own session; with no grant they still see `public` only (datagrants/ access()).
    "guest": frozenset({"instance:read", "nodes:read", "apps:read", "notifications:read",
                        "notifications:write", "alerts:read", "data:read", "data:write",
                        "files:use", "builtin-records:read"}),  # a guest has no Home and no photo library: shared, read-only, by the handler
    "child": frozenset({"instance:read", "apps:read", "notifications:read", "alerts:read",
                        "data:read", "data:write", "work:read", "work:write", "files:use", "photos:use",
                        "builtin-records:read", "builtin-records:write"}),
    # FAM-01 Teen: signs in on their own with the same API scopes as a child. No approval, admin,
    # users, nodes, tokens or logs scope; what a teen may open is narrowed by family controls only.
    "teen": frozenset({"instance:read", "apps:read", "notifications:read", "alerts:read",
                       "data:read", "data:write", "work:read", "work:write", "files:use", "photos:use",
                        "builtin-records:read", "builtin-records:write"}),
}

BUNDLES = {
    "reader": ("instance:read", "nodes:read", "apps:read", "actions:read:own", "audit:read:own",
               "updates:read", "backups:read", "docs:read"),
}
BUNDLES["requester"] = BUNDLES["reader"] + (
    "actions:request:app.install", "actions:request:app.remove", "actions:withdraw:own",
)


def role_scopes(role: str) -> frozenset[str]:
    """Unknown roles get the least privilege (child), as §12.6 tells v1 clients to treat them."""
    return ROLE_SCOPES.get(role, ROLE_SCOPES["child"])


def expand(scopes: Iterable[str]) -> list[str]:
    """Expand bundle names, validate, de-duplicate (order kept)."""
    out: list[str] = []
    for s in scopes:
        for item in BUNDLES.get(s, (s,)):
            item = parse_scope(item)
            if item not in out:
                out.append(item)
    return out


def within(scope: str, granted: Iterable[str]) -> bool:
    """Whether `scope` is covered by `granted` (the creator's rights): equal, ALL, or its broad form."""
    granted = set(granted)
    return ALL in granted or scope in granted or base_of(scope) in granted


def has_any(granted: Iterable[str], required: Iterable[str]) -> bool:
    g = set(granted)
    return ALL in g or any(r in g for r in required)


def is_read_scope(scope: str) -> bool:
    return base_of(scope).endswith(":read")


def may_write_self(granted: Iterable[str]) -> bool:
    """Whether an API token holds any write power at all: `*` or a broad scope that is not a read scope.

    Narrowed grants (`actions:read:own`, `actions:request:<type>`, `actions:withdraw:own`, `events:write:own`:
    the reader and requester bundles) do not count: each opens only the route that asks for exactly it.
    """
    return any(s == ALL or (s == base_of(s) and not is_read_scope(s)) for s in granted)


# Write methods a token without a write scope may still call, each checked per call by its handler:
# - reads carried over POST: JSON-RPC on POST /mcp (the catalogue checks each tool's exact scope) and a plugin tool
#   call (a read tool needs apps:read, a mutating one the exact actions:request:plugin.invoke grant and an owner
#   approval; routers/plugin_tools.py);
# - revoking a sign-in: the handler answers 404 for every session to a token without a write scope (it has no
#   sign-in of its own) and for anyone else's session, so the status never says which ids exist.
_HANDLER_CHECKED = (("POST", re.compile(r"/mcp\Z")), ("POST", re.compile(r"/v1/plugins/[^/]+/tools/[^/]+\Z")),
                    ("DELETE", re.compile(r"/v1/auth/sessions/[^/]+\Z")))


def handler_checked_write(method: str, path: str) -> bool:
    return any(method == m and rx.match(path) for m, rx in _HANDLER_CHECKED)


def token_may_write(method: str, path: str, granted: Iterable[str], required: tuple[str, ...] | None) -> bool:
    """GHSA-m356-822w-276x: a write method called with an API token needs a write scope on the token.

    The scope table alone let a token holding only read scopes write in two ways: self-service routes (scope None,
    the handler checks the person, not the token) and write routes a read scope opens (acknowledge an alert with
    `alerts:read`, mark notifications read with `notifications:read`). Now the token must hold a write scope the
    route names (a narrowed one counts there, e.g. `actions:request:plugin.invoke`), or the route's read scope
    plus some broad write scope (may_write_self). A person's own session is not an API token and is not limited
    by this: it carries the role's scopes, which the route table already checked.
    """
    if handler_checked_write(method, path):
        return True
    granted = set(granted)
    if ALL in granted:
        return True
    if required is not None and any(r in granted and not is_read_scope(r) for r in required):
        return True
    return may_write_self(granted)


# ---- the route table ------------------------------------------------------------------------------
# (methods, path regex, scopes: any one grants). None = no scope; the handler checks who may call.
# A feature adds its routes with register_route_scope(...) in its router's register().
_ROUTES: list[tuple[frozenset[str], re.Pattern[str], tuple[str, ...] | None]] = []


def register_route_scope(methods: str, pattern: str, scopes: tuple[str, ...] | None) -> None:
    _ROUTES.append((frozenset(methods.split(",")), re.compile(pattern + r"\Z"), scopes))


_R = register_route_scope
_R("GET,HEAD", r"/v1/instance", ("instance:read",))
_R("GET,HEAD", r"/v1/me", ("instance:read",))
_R("GET,HEAD,POST,DELETE,PATCH,PUT", r"/v1/auth/.*", None)  # self-service; handlers check the person
_R("PATCH", r"/v1/me", None)  # own display name; the handler checks the caller is a person
_R("GET,HEAD", r"/v1/nodes(/.*)?", ("nodes:read",))
_R("GET,HEAD", r"/v1/apps/[^/]+/access", ("apps:read",))
_R("PUT", r"/v1/apps/[^/]+/access", ("users:admin",))
_R("GET,HEAD", r"/v1/apps(/.*)?", ("apps:read",))
_R("GET,HEAD", r"/v1/actions(/.*)?", ("actions:read",))
_R("POST", r"/v1/actions", ("actions:request",))
_R("POST", r"/v1/actions/[^/]+/(approve|deny|approve-options)", ("actions:approve",))
_R("POST", r"/v1/plans", ("actions:request",))  # a plan preview files nothing (contract §12.4)
# An app's generated login: owner only (PD-07). The handler also checks, this keeps scoped tokens out.
_R("GET,HEAD", r"/v1/apps/[^/]+/credentials", ("actions:approve",))
# The catalogue still checks the exact tool or record scope after admission.
_MCP_READ_SCOPES = tuple(scope for scope in MCP_SCOPES if ":read" in scope)
_R("POST", r"/mcp", ("actions:request", "builtin-records:read", *_MCP_READ_SCOPES))
_R("GET,DELETE", r"/mcp", ("actions:request",))
# D-028: the verification table is the owner's; changes are verification.requirement.set actions.
_R("GET,HEAD", r"/v1/verification-requirements", ("actions:approve",))
_R("GET,HEAD", r"/v1/users", ("users:read",))
_R("POST,PATCH", r"/v1/users(/.*)?", ("users:admin",))
_R("GET,HEAD", r"/v1/tokens", ("tokens:read", "tokens:self", "tokens:admin"))
_R("POST,DELETE", r"/v1/tokens(/.*)?", ("tokens:self", "tokens:admin"))


def narrowed_mcp_access(method: str, path: str, granted: Iterable[str]) -> bool:
    """POST /mcp for a token narrowed to request types (actions:request:<type>): the route asks for the broad
    scope, but /mcp rebuilds the token's tool list from exactly what it holds, so a narrowed grant may enter."""
    return method == "POST" and path == "/mcp" and any(g.startswith("actions:request:") for g in granted)


def required_scopes(method: str, path: str) -> tuple[str, ...] | None:
    """Scopes that grant this route (any one), None for self-service, (ALL,) for an unknown route."""
    for methods, rx, scopes in reversed(_ROUTES):  # later registrations override earlier ones
        if method in methods and rx.match(path):
            return scopes
    return (ALL,)
