# SPDX-License-Identifier: Apache-2.0
"""MH-11: agent programs found on a machine (heartbeat `agents_found`) and the owner-approved Connect action.

`onemindd` on each machine looks for agent programs (claude, codex, hermes ...) that are installed but not
yet on the bus, and reports their names in its heartbeat (internal/detect/agents_probe.go). The report is
only what a LAN publisher sent, so it is cut down to the known names and two known `via` values here.

`agent.connect` is the owner's "Connect" button. Nothing is set up by AI: it is an approval card
(security setting, passkey, like `agent.join`). The hub cannot run commands on a machine, so approving it
records the decision and answers with the exact steps for that machine (`onemind agent join`, MH-7, which
makes the key and the NATS context for the stock Synadia plugin). The agent then appears in the lobby
(MH-6) and still needs the `agent.join` approval for scopes.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from pydantic import ConfigDict, Field

from .actions import FeatureAction
from .errors import ApiError
from .apimodels import HARNESSES, VIA, Harness
from .executors import ExecResult
from .jsonbody import JsonBody

if TYPE_CHECKING:
    from .nodes import NodeRegistry

CONNECT_ACTION = "agent.connect"
MAX_FOUND = len(HARNESSES)


def clean_found(raw: object) -> list[dict[str, str]]:
    """The valid, de-duplicated entries of a heartbeat's agents_found, in the probe's order; junk is dropped."""
    if not isinstance(raw, list):
        return []
    seen: dict[str, str] = {}
    for item in raw[:MAX_FOUND * 4]:
        if isinstance(item, dict) and item.get("harness") in HARNESSES and item.get("via") in VIA:
            seen.setdefault(item["harness"], item["via"])
    return [{"harness": h, "via": seen[h]} for h in HARNESSES if h in seen]


class AgentConnectParams(JsonBody):
    model_config = ConfigDict(extra="forbid")
    node_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$", description="the machine the program was found on")
    harness: Harness


def _problem(nodes: NodeRegistry, params: dict[str, Any]) -> str | None:
    node = nodes.get(params["node_id"])
    if node is None:
        return "This machine is not known to the hub."
    if node.get("presence") != "online":
        return "This machine is offline. Connect it when it reports again."
    if not any(f["harness"] == params["harness"] for f in clean_found(node.get("agents_found"))):
        return f"{params['harness']} is no longer reported on this machine."
    return None


def steps_for(harness: str) -> str:
    return (f"Approved. On that machine run: onemind agent join --name {harness}. It makes the key and the NATS "
            "context for the stock plugin and prints the pairing code; type it under Agents to let it in.")


def connect_action(nodes: NodeRegistry, audit) -> FeatureAction:
    def request(params: dict, _principal) -> None:
        if message := _problem(nodes, params):
            raise ApiError(409, "conflict", message, reason="agent_connect_unavailable")

    def run(action, finish) -> None:
        params = action.params
        audit.append("agent.connect_approved", action.requested_by, action.id,
                     {"node_id": params["node_id"], "harness": params["harness"]})
        finish(ExecResult("succeeded", steps_for(params["harness"])))

    return FeatureAction("sensitive", run, frozenset(), check=lambda action: _problem(nodes, action.params),
                         params_model=AgentConnectParams, check_request=request, owner_passkey=True)
