# SPDX-License-Identifier: Apache-2.0
"""MH-10: an agent's question is either a permission request (an Approvals card) or a clarification (Legacy chat).

In plain words: while an agent works for the hub, its reply stream can carry a "query" chunk: the harness
behind the agent (Claude Code, Codex, ...) stops and asks something. A permission question ("may I run
this?") must never be answered by software, so it is filed as an "agent.query" action: an approval card
the owner decides. A clarification ("which file did you mean?") has no power, so it goes to the Legacy
chat. The safe default is the strict one: a harness or a kind this table does not know is a permission
question, and silence is no: no decision before the deadline denies.

The kind names below are the ones each harness is expected to send; they are UNVERIFIED against the live
harnesses and only ever lower a question to a clarification when listed. Add a line when one is proven.
"""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Awaitable, Callable
from datetime import timedelta

from .actions import FeatureAction
from .auth import Principal
from .errors import ApiError
from .executors import ExecResult

TYPE = "agent.query"
PERMISSION, CLARIFICATION = "permission", "clarification"
DEFAULT_TIMEOUT_S = 300  # no answer in five minutes is no
POLL_S = 1.0
MAX_TEXT = 500

# harness -> kinds of query chunk that are only a question. Everything else is a permission question.
CLARIFICATION_KINDS: dict[str, frozenset[str]] = {
    "claude-code": frozenset({"ask_user_question", "clarification"}),
    "codex": frozenset({"question", "clarification"}),
    "opencode": frozenset({"question", "clarification"}),
}


def classify(harness: object, chunk: object) -> str:
    """PERMISSION or CLARIFICATION. Unknown harness, missing or odd kind: PERMISSION (fail closed)."""
    if not isinstance(harness, str) or not isinstance(chunk, dict):
        return PERMISSION
    kind = chunk.get("kind")
    if isinstance(kind, str) and kind in CLARIFICATION_KINDS.get(harness, frozenset()):
        return CLARIFICATION
    return PERMISSION


def _text(chunk: dict) -> str:
    value = chunk.get("text") or chunk.get("question") or chunk.get("prompt") or ""
    return value[:MAX_TEXT] if isinstance(value, str) else ""


class AgentQueries:
    """Routes query chunks. `chat` receives clarifications (the Legacy chat); permissions become cards."""

    def __init__(self, gw, chat: Callable[[dict], None] | None = None):
        self.gw = gw
        self.chat = chat or self._audit_chat
        gw.actions.register_type(TYPE, FeatureAction(
            risk="sensitive", requesters=frozenset({"agent"}),
            run=lambda a, finish: finish(ExecResult("succeeded", "Approved: the agent may continue"))))

    def _audit_chat(self, note: dict) -> None:
        self.gw.audit.append("agent.clarification", None, None, note)

    async def handle(self, agent: str, harness: str | None, chunk: dict, *,
                     timeout_s: float = DEFAULT_TIMEOUT_S, sleep: Callable[[float], Awaitable] = asyncio.sleep) -> dict:
        """Returns {"route": "approval", "decision": "allow"|"deny", "action_id"} or {"route": "chat"}."""
        if classify(harness, chunk) == CLARIFICATION:
            note = {"agent": agent, "harness": harness, "text": _text(chunk)}
            self.chat(note)
            return {"route": "chat"}
        return {"route": "approval", **await self.ask(agent, harness, chunk, timeout_s=timeout_s, sleep=sleep)}

    async def ask(self, agent: str, harness: str | None, chunk: dict, *, timeout_s: float = DEFAULT_TIMEOUT_S,
                  sleep: Callable[[float], Awaitable] = asyncio.sleep) -> dict:
        acts, clock = self.gw.actions, self.gw.clock
        who = Principal(f"agent:{agent}", "agent", "agent")
        params = {"agent": agent[:80], "harness": (harness if isinstance(harness, str) else "unknown")[:40],
                  "question": _text(chunk)}
        if isinstance(chunk.get("tool"), str):
            params["tool"] = chunk["tool"][:80]
        qid = chunk.get("id") if isinstance(chunk.get("id"), str) else uuid.uuid4().hex
        try:
            action, _ = await asyncio.to_thread(
                acts.request_feature, who, TYPE, params, idempotency_key=f"{TYPE}:{agent}:{qid}"[:200],
                expires_at=clock() + timedelta(seconds=timeout_s), reason="agent question")
        except ApiError:
            return {"decision": "deny", "action_id": None}  # a refused request is a no
        while True:
            state = (await asyncio.to_thread(acts.get, action["id"]))["state"]  # get() expires it once due
            if state == "succeeded":
                return {"decision": "allow", "action_id": action["id"]}
            if state not in ("requested", "awaiting_approval", "accepted", "dispatched"):
                return {"decision": "deny", "action_id": action["id"]}  # denied, expired, failed
            await sleep(POLL_S)
