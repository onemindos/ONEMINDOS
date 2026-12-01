# SPDX-License-Identifier: Apache-2.0
"""A broker agent's approved resource boundaries."""

from dataclasses import dataclass, field

from .auth import MCP_FEATURE_SCOPES, MCP_SCOPES, Principal


@dataclass(frozen=True)
class JoinedAgent(Principal):
    apps: frozenset[str] | None = field(default=None, kw_only=True)
    places: frozenset[str] | None = field(default=None, kw_only=True)
    owner_id: str | None = field(default=None, kw_only=True)

    @classmethod
    def from_grant(cls, grant, scopes=None):
        from .builtin_apps import READ_SCOPE, REQUEST_SCOPE
        from .identity.scopes import within

        allowed = frozenset(grant.scopes)
        effective = allowed if scopes is None else frozenset(scope for scope in scopes if within(scope, allowed))
        mcp = frozenset(scope for scope in (*MCP_SCOPES, *MCP_FEATURE_SCOPES, READ_SCOPE, REQUEST_SCOPE) if within(scope, effective))
        return cls(grant.principal_id, "agent", "agent", scopes=mcp,
                   apps=None if grant.apps is None else frozenset(grant.apps),
                   places=None if grant.places is None else frozenset(grant.places), owner_id=grant.owner_id)
