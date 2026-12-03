# SPDX-License-Identifier: Apache-2.0
"""Lane K4: walk the box's read surface and say, per feature, works, partly or broken.

The walk goes through the same door an AI agent uses: `tools/list` for what the caller may read, then
`tools/call` for every read tool that needs no input, on the same dispatch /mcp uses (scopes, caps,
redaction and rate limits all apply). It never writes: only tools marked read-only run, and the tool that
runs this walk is skipped so it cannot call itself. A tool that needs input is `skipped`, not guessed.

  works   the tool answered with data
  partly  the box answered honestly that the feature is off, not set up or not allowed for this caller
  broken  the tool crashed, refused its own arguments, or answered with an error that is not one of those
  skipped it needs input, or the caller's read limit was reached
"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from .ledger import iso
from .mcp.tools import RpcError

SCHEMA = "onemind.selftest/v1"
SELF = "run_selftest"
# Honest "not here / not for you": the feature is off, not wired on this box, or outside this caller's grant.
PARTLY = frozenset({"unavailable", "not_found", "app_disabled", "permission_denied"})


class SelftestFeature(BaseModel):
    id: str
    feature: str
    state: Literal["works", "partly", "broken", "skipped"]
    detail: str


class SelftestSummary(BaseModel):
    works: int
    partly: int
    broken: int
    skipped: int
    total: int


class SelftestView(BaseModel):
    schema_: str = Field(alias="schema")
    at: str
    read_only: Literal[True]
    summary: SelftestSummary
    features: list[SelftestFeature]


def _one(endpoint, p, tool: dict) -> dict[str, str]:
    name = tool["name"]
    row = {"id": name, "feature": tool.get("title") or name, "state": "works", "detail": ""}
    need = (tool.get("inputSchema") or {}).get("required") or []
    if need:
        return {**row, "state": "skipped", "detail": f"needs input: {', '.join(need)}"}
    try:
        out = endpoint.dispatch(p, "tools/call", {"name": name, "arguments": {}})
    except RpcError as exc:
        return {**row, "state": "broken", "detail": f"refused its own empty call: {exc.message}"}
    except Exception as exc:  # a crash in a service is the finding, not a reason to stop the walk
        return {**row, "state": "broken", "detail": f"crashed: {type(exc).__name__}"}
    if not out.get("isError"):
        return row
    err = out.get("structuredContent") or {}
    code, message = err.get("error", "error"), err.get("message", "")
    if code == "rate_limited":
        return {**row, "state": "skipped", "detail": "read limit reached; run again in a minute"}
    return {**row, "state": "partly" if code in PARTLY else "broken", "detail": f"{code}: {message}".strip(": ")}


def walk(endpoint, p) -> dict[str, Any]:
    """The read tools `p` may call, each tried once. Read only."""
    listed = endpoint.dispatch(p, "tools/list", {})["tools"]
    reads = [t for t in listed if (t.get("annotations") or {}).get("readOnlyHint") is True and t["name"] != SELF]
    features = [_one(endpoint, p, t) for t in sorted(reads, key=lambda t: t["name"])]
    counts = {s: sum(1 for f in features if f["state"] == s) for s in ("works", "partly", "broken", "skipped")}
    return {"schema": SCHEMA, "at": iso(endpoint.catalogue.svc.clock()), "read_only": True,
            "summary": {**counts, "total": len(features)}, "features": features}
