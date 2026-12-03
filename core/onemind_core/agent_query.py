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
import hashlib
import json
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
MAX_TEXT = 2000  # the owner sees the whole question; a longer one is refused, never cut

# harness -> kinds of query chunk that are only a question. Everything else is a permission question.
CLARIFICATION_KINDS: dict[str, frozenset[str]] = {
    "claude-code": frozenset({"ask_user_question", "clarification"}),
    # "cc" is the Synadia harness token an owner binds a Claude Code key to (MH-3 binding, agent_discovery).
    # MH-14 classifies by that verified binding token, so it maps to the same kinds as "claude-code".
    "cc": frozenset({"ask_user_question", "clarification"}),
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
    return value if isinstance(value, str) else ""


def _digest(chunk: dict) -> str:
    """sha256 of the whole chunk, so a card is bound to exactly what the agent sent."""
    return hashlib.sha256(json.dumps(chunk, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()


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
            note = {"agent": agent, "harness": harness, "text": _text(chunk)[:MAX_TEXT]}
            self.chat(note)
            return {"route": "chat"}
        return {"route": "approval", **await self.ask(agent, harness, chunk, timeout_s=timeout_s, sleep=sleep)}

    async def ask(self, agent: str, harness: str | None, chunk: dict, *, timeout_s: float = DEFAULT_TIMEOUT_S,
                  sleep: Callable[[float], Awaitable] = asyncio.sleep) -> dict:
        acts, clock = self.gw.actions, self.gw.clock
        who = Principal(f"agent:{agent}", "agent", "agent")
        text = _text(chunk)
        if len(text) > MAX_TEXT:  # never show the owner a cut question: the tail could be the dangerous part
            self.gw.audit.append("agent.query.refused", who.as_dict(), None,
                                 {"agent": agent[:80], "reason": "question_too_long", "characters": len(text)})
            return {"decision": "deny", "action_id": None}
        params = {"agent": agent[:80], "harness": (harness if isinstance(harness, str) else "unknown")[:40],
                  "question": text, "chunk_sha256": _digest(chunk)}
        if isinstance(chunk.get("tool"), str):
            params["tool"] = chunk["tool"][:80]
        # A fresh key per ask: an agent that repeats a question id never gets an earlier yes back.
        key = f"{TYPE}:{agent[:80]}:{uuid.uuid4().hex}"
        try:
            action, _ = await asyncio.to_thread(
                acts.request_feature, who, TYPE, params, idempotency_key=key,
                expires_at=clock() + timedelta(seconds=timeout_s), reason="agent question", pending_cap=True)
        except ApiError:
            return {"decision": "deny", "action_id": None}  # a refused request is a no
        while True:
            state = (await asyncio.to_thread(acts.get, action["id"]))["state"]  # get() expires it once due
            if state == "succeeded":
                return {"decision": "allow", "action_id": action["id"]}
            if state not in ("requested", "awaiting_approval", "accepted", "dispatched"):
                return {"decision": "deny", "action_id": action["id"]}  # denied, expired, failed
            await sleep(POLL_S)
