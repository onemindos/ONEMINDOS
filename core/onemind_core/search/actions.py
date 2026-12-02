# SPDX-License-Identifier: Apache-2.0
"""Actions as search results (I8): the gateway's own tools and each record app's list and propose tools.

A hit of type `action` says what can be done, never does it. Its link is
`onemind://action/<tool>?effect=<read|write|destructive>&route=<METHOD /v1/path>`:
read   the client may call the route now (only tools that need no arguments are listed);
write / destructive   the client files a request through POST /v1/actions (or the app's own propose
          route) and an owner approves it. Nothing here calls a route or creates an action.

Who sees an action is who may call its route: the identity scopes of the session, or the scopes of the
role for a tokens-file person. POST /v1/actions is shown to an owner only, the only person who may file
there. Agents use MCP for the same tools and do not browse actions.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from urllib.parse import quote

from ..builtins import Descriptor
from ..files.access import is_person
from ..identity import scopes as sc
from ..surfaces.core import CORE_TOOLS
from .index import Item
from .service import Asker, Provider

PROVIDER_ID = "actions"
CORE_APP = "search"          # the app core tools belong to for the on/off and sharing tests
RECORDS = "/v1/builtin-apps/{}/records"
LABEL = {"read": "Action, runs now", "write": "Action, needs your approval",
         "destructive": "Action, needs your approval"}


def action_link(name: str, effect: str, route: str) -> str:
    return f"onemind://action/{name}?effect={effect}&route={quote(route, safe='')}"


class ActionsProvider(Provider):
    def __init__(self, registry):
        super().__init__(Descriptor(CORE_APP, "Search", None, {"search": {"provider": PROVIDER_ID, "types": ["action"]}}))
        self.entries = {e.id: e for e in registry.values() if e.state == "records"}

    @property
    def app_ids(self) -> set[str]:
        return {CORE_APP, *self.entries}

    def _rows(self) -> list[tuple[str, str, str, str, str, str]]:
        """(app, tool name, title, description, route, effect), in a fixed order."""
        from ..builtin_apps.records import managed_records
        rows = []
        for t in CORE_TOOLS:
            needs_args = bool(t.input.get("required"))
            if "rest" not in t.exposure or "{" in t.route or (t.effect == "read" and needs_args):
                continue
            rows.append((CORE_APP, t.name, t.title, t.description, t.route, t.effect))
        for e in sorted(self.entries.values(), key=lambda e: e.id):
            base = RECORDS.format(e.id)
            for name, verb in zip(e.mcp_tools, ("list", "get", "request")):
                if verb == "list":
                    rows.append((e.id, name, f"List {e.name} records", f"List {e.name} records", f"GET {base}", "read"))
                elif verb == "request" and not managed_records(e):
                    rows.append((e.id, name, f"Propose a change to {e.name}",
                                 f"Propose a change to {e.name}; an owner must approve it.", f"POST {base}", "write"))
        return rows

    def refresh(self, w) -> None:
        rows = self._rows()
        digest = hashlib.sha256(json.dumps(rows).encode()).hexdigest()
        if w.cursor("tools") == digest:
            return
        w.clear()
        for app, name, title, description, route, effect in rows:
            w.put(Item(id=name, type="action", app_id=app, scope=effect, key=route, title=title,
                       subtitle=LABEL[effect], body=f"{name.replace('_', ' ')} {description}",
                       link=action_link(name, effect, route)))
        w.set_cursor("tools", digest)

    def visible(self, asker: Asker) -> Callable[[Item], bool]:
        p = asker.principal
        if not is_person(p):
            return lambda item: False
        who = asker if asker.scopes is not None else Asker(p, sc.role_scopes(p.role), asker.app_visible)

        def check(item: Item) -> bool:
            if item.key == "POST /v1/actions" and not p.is_owner:
                return False
            entry = self.entries.get(item.app_id)
            if entry is not None and p.role not in entry.roles:
                return False
            return who.may_call(item.key)
        return check
