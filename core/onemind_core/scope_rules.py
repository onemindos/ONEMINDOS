# SPDX-License-Identifier: Apache-2.0
"""The scope grammar and the per-kind limits (contract §12.6), with no gateway imports.

identity/scopes.py re-exports every name here and stays the place routes and roles are defined. These rules live
outside the identity package because importing anything under onemind_core.identity runs its __init__, which loads
the SQL models, the identity service and the whole gateway stack. The app catalogue's manifest check
(catalog.py, spec.agent.scopes, MH-12) needs only parse_scope and allowed_for_kind, and it also runs in
sdk/tools/validate-apps and the app gate, where the gateway's dependencies are not installed (ci-apps).
"""

from __future__ import annotations

import re

ALL = "*"  # the owner role: every scope, including those of routes added later

BASE_SCOPES = frozenset({
    "instance:read", "nodes:read", "apps:read", "nodes:report", "docs:read",
    "actions:read", "actions:request", "actions:approve", "actions:withdraw",
    "fabric:read", "fabric:request", "fabric:admin",
    "backups:read", "backups:request", "backups:admin",
    "updates:read", "updates:request", "updates:admin",
    "notifications:read", "notifications:write", "notifications:send",
    "alerts:read", "monitoring:read", "logs:read",
    "automation:read", "automation:request", "automation:write",
    "audit:read", "audit:admin", "users:read", "users:admin",
    "tokens:self", "tokens:read", "tokens:admin", "events:read", "deploy:write",
    # #1232: a person uses Files and Photos for their own data. The scope opens the route only; the handlers
    # decide per role and per root (files/access.py, photos/service.py), so it never reaches another person's data.
    "files:use", "photos:use",
    "files:share",  # FILES-02 (#237): publish household files through an expiring share link
    "events:write",  # only as events:write:own, minted for an approved bridge block (#610)
    "assets:read",  # #606: asset values on GET /v1/events (owner and adult by default)
    # #615 data commons: a token's ceiling on its data grants. Neither opens any data by itself (an owner
    # approves each grant); a token without them reads `public` only and never writes (datagrants/).
    "data:read", "data:write",
    "work:read", "work:write", "builtin-records:read", "builtin-records:write", "weather:read",
    "agents:prompt",  # MH-14: Legacy's AgentTools; owner only, never minted for an agent
})

# Narrowing suffixes the contract names; anything else after a base scope is refused.
_SUFFIX = {
    "actions:request": re.compile(r"[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+"),
    "logs:read": re.compile(r"[a-z0-9][a-z0-9-]{0,62}"),
    "actions:read": re.compile(r"own|all"),
    "audit:read": re.compile(r"own|all"),
    "actions:withdraw": re.compile(r"own"),
    "events:read": re.compile(r"[a-z0-9_.*]{1,100}"),
    "events:write": re.compile(r"own"),
}

# Never minted for agent, plugin, automation or node (§12.6).
_PERSON_ONLY = {"actions:approve", "agents:prompt", "tokens:admin", "tokens:self", "tokens:read", "notifications:read", "files:share",
                "files:use", "photos:use",
                "notifications:write", "work:write", "builtin-records:write"}
_KIND_ONLY = {"nodes:report": {"node"}, "notifications:send": {"plugin", "agent", "automation"},
              "events:write": {"plugin"},
              "automation:request": {"agent", "plugin", "person"}, "work:read": {"person", "agent"}}


def base_of(scope: str) -> str:
    parts = scope.split(":")
    return ":".join(parts[:2])


def parse_scope(scope: str) -> str:
    """Validate one scope string; returns it or raises ValueError."""
    if scope == ALL:
        return scope
    base = base_of(scope)
    if base not in BASE_SCOPES:
        raise ValueError(f"unknown scope {scope!r}")
    if scope != base:
        rx = _SUFFIX.get(base)
        if rx is None or not rx.fullmatch(scope[len(base) + 1:]):
            raise ValueError(f"scope {scope!r} has a suffix the contract does not define")
    return scope


def allowed_for_kind(scope: str, kind: str) -> bool:
    base = base_of(scope)
    if kind == "person":
        only = _KIND_ONLY.get(base)
        return only is None or "person" in only
    if scope == ALL or base in _PERSON_ONLY or base.endswith(":admin") or base.startswith("users:"):
        return False
    if base == "automation:write":
        return False
    only = _KIND_ONLY.get(base)
    return only is None or kind in only
