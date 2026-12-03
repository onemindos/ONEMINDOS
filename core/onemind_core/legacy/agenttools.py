# SPDX-License-Identifier: Apache-2.0
"""MH-14: Legacy's AgentTools, the model's six tools for working with other agents on the hub.

discover, prompt, wait, cancel, list and answer_agent. They are offered to the model only on a turn an
owner started with `allow_action_request` and whose session holds the scope `agents:prompt` (owner by default, never
minted for an agent token, so an agent cannot start a chain of agents).

- **Only real agents.** `discover` lists agents that joined (an owner approved their scopes) and whose
  registration answered with a verified prompt subject (MH-4, §13.10). `prompt` refuses any other name.
- **Signed and recorded.** Every prompt carries the gateway's Agent-Sender (§13.5) and writes the MH-13 ledger first.
- **Counted.** One turn may start PROMPTS_PER_TURN prompts and wait WAITS_PER_TURN times; the hub keeps at most
  OPEN_RUNS runs open and PROMPTS_PER_HOUR prompts an hour. Over a limit the tool says so; nothing is queued.
- **Loop guards.** Legacy never prompts itself; an agent is never prompted twice in one turn with the same text,
  and never while it has an open run from this hub; a reply from an agent is data and is never run as a prompt.
- **No cancel on the wire.** The Synadia protocol has no cancel, so `cancel` stops the hub listening and closes
  the run as failed (reason `cancelled`); it says plainly that the agent may still act.
- **Clarifications only.** `answer_agent` answers a question that MH-10's table (agent_query.classify) calls a
  clarification, as a reply to that very message. The table is keyed by the harness from the agent's VERIFIED
  subject binding (MH-3/MH-4), never by anything the agent writes in its frame: an agent without a verified
  binding, or a kind the table does not list, is asking a permission question. A permission question is filed as
  an Approvals card (MH-10 AgentQueries); the owner's allow or deny goes back on that message's reply subject,
  signed, and silence until the deadline is deny. AI never approves.
- **Stop wins.** While the agent kill switch, a Stop of everything or of agents, or a Stop of Legacy or of the
  target agent is held, the tools are not offered, nothing is prompted and nothing is answered; on a Stop every
  open run it covers is ended (failed, reason `stopped`) and the hub stops listening.

The agent side is assumed to reach the hub as frames on the prompt's reply inbox,
`{"type":"question","data":{"id","kind","text"}}`; a decision goes back as
`{"type":"decision","data":{"id","decision":"allow"|"deny","action_id"}}` (UNVERIFIED against a live harness).
"""

from __future__ import annotations

import asyncio
import json
import time
from collections import OrderedDict, deque
from contextlib import suppress
from collections.abc import Callable
from dataclasses import dataclass, field
from uuid import uuid4

from nats.errors import Error as NatsError

from ..agent_query import CLARIFICATION, classify

PROMPTS_PER_TURN = 2
WAITS_PER_TURN = 4
PROMPTS_PER_HOUR = 20
OPEN_RUNS = 4
MAX_PROMPT = 2000
MAX_ANSWER = 1000
MAX_REPLY = 4000      # characters of an agent's reply kept per run
MAX_WAIT_S = 30.0
LISTEN_S = 115.0      # the agent must send a frame this often, unless a person is deciding its question
KEEP_RUNS = 32
LEGACY_NAME = "legacy"
SCOPE = "agents:prompt"
NAMES = ("discover", "prompt", "wait", "cancel", "list", "answer_agent")
HARNESS_NAME = r"[a-z0-9][a-z0-9_-]{0,62}"

_STR = {"type": "string"}


def _tool(name, description, properties=None, required=()):
    return {"type": "function", "function": {"name": name, "description": description, "parameters": {
        "type": "object", "properties": properties or {}, "required": list(required), "additionalProperties": False}}}


SCHEMAS = [
    _tool("discover", "List the agents on this hub that can be prompted. Reads recent heartbeats only."),
    _tool("prompt", "Send one prompt to a joined agent. Returns a run_id; use wait for the reply.",
          {"agent": _STR, "text": {"type": "string", "maxLength": MAX_PROMPT}}, ("agent", "text")),
    _tool("wait", "Wait up to 30 seconds for an agent's run to finish or ask a question.",
          {"run_id": _STR, "seconds": {"type": "number", "minimum": 1, "maximum": MAX_WAIT_S}}, ("run_id",)),
    _tool("cancel", "Stop waiting for a run. The agent protocol has no cancel: the agent may still act.",
          {"run_id": _STR}, ("run_id",)),
    _tool("list", "List the runs this gateway process started and their state."),
    _tool("answer_agent", "Answer an agent's clarification question. Approvals are never answered here.",
          {"run_id": _STR, "text": {"type": "string", "maxLength": MAX_ANSWER}}, ("run_id", "text")),
]


@dataclass
class Run:
    run_id: str
    agent: str
    prompt_hash: int
    state: str = "running"        # running | asking | completed | failed
    reason: str = ""
    text: str = ""
    truncated: bool = False
    question: dict | None = None  # {"id", "text"} of an open clarification
    reply_to: str | None = None   # the question message's own reply subject
    refused_question: str | None = None
    harness: str | None = None    # from the agent's verified subject binding at prompt time, never from a frame
    approval: dict | None = None  # {"action_id", "decision"} of a permission question filed for a person
    ask_task: asyncio.Task | None = None
    sub: object = None
    task: asyncio.Task | None = None
    changed: asyncio.Event = field(default_factory=asyncio.Event)

    def view(self) -> dict:
        out = {"run_id": self.run_id, "agent": self.agent, "state": self.state}
        if self.reason:
            out["reason"] = self.reason
        if self.text:
            out["reply_untrusted"] = self.text
            if self.truncated:
                out["reply_truncated"] = True
        if self.question:
            out["question"] = {"text": self.question["text"]}
        if self.refused_question:
            out["needs_a_person"] = self.refused_question
        if self.approval:
            out["approval"] = dict(self.approval)
        return out


def verified_harness(observation) -> str | None:
    """The harness token the owner bound this agent's key to, only when its registration is verified."""
    binding = getattr(observation, "binding", None)
    if getattr(observation, "trust", None) != "verified" or binding is None:
        return None
    return binding.harness if isinstance(binding.harness, str) else None


class AgentTools:
    """Hub-wide state (the run table and the hourly budget); `session()` gives one turn its own counters."""

    def __init__(self, bus, discovery, runs=None, clock=time.monotonic, *, queries=None,
                 held: Callable[[str | None], bool] | None = None):
        """queries: MH-10 AgentQueries, files a permission question as an Approvals card. Without it every
        permission question is denied at once. held(principal_id | None): the agent Stop/kill switch check."""
        self.bus, self.discovery, self.runs, self.clock = bus, discovery, runs, clock
        self.queries = queries
        self._held = held or (lambda _pid: False)
        self.loop: asyncio.AbstractEventLoop | None = None
        self.table: OrderedDict[str, Run] = OrderedDict()
        self.sent: deque[float] = deque()

    # -------------------------------------------------------------- Stop
    def _is_held(self, principal_id: str | None) -> bool:
        try:
            return bool(self._held(principal_id))
        except Exception:  # a Stop that cannot be read is a Stop
            return True

    def legacy_stopped(self) -> bool:
        return self._is_held(None) or self._is_held("agent:" + LEGACY_NAME)

    def stopped(self, agent: str) -> bool:
        """True while any Stop or the kill switch covers Legacy, every agent, or this agent."""
        return self.legacy_stopped() or self._is_held("agent:" + agent)

    async def end_stopped(self) -> int:
        """End every open run a Stop now covers. Returns how many were ended."""
        ended = 0
        for run in list(self.table.values()):
            if run.state in ("running", "asking") and self.stopped(run.agent):
                if run.task is not None and run.task is not asyncio.current_task():
                    run.task.cancel()
                await self._finish(run, "failed", "stopped")
                ended += 1
        return ended

    def on_stop(self, _envelope=None) -> None:
        """Event handler (agents.stopped, system.stop). Runs in the publisher's thread: hand off to the loop."""
        loop = self.loop
        if loop is None or loop.is_closed():
            return
        loop.call_soon_threadsafe(lambda: loop.create_task(self.end_stopped(), name="legacy-agenttools-stop"))

    @staticmethod
    def clock_async() -> float:
        return asyncio.get_running_loop().time()

    def available(self) -> bool:
        """Offer the tools only when some agent could be prompted: no empty tool list for the model to guess at."""
        if self.legacy_stopped():
            return False
        return any(a.state == "joined" and a.tools_ready and a.prompt_subject and not self._is_held(a.id)
                   for a in self.discovery.view("live" if self.bus.connected else "disconnected").agents)

    def session(self) -> "AgentSession":
        return AgentSession(self)

    # -------------------------------------------------------------- shared
    def open_runs(self) -> int:
        return sum(1 for r in self.table.values() if r.state in ("running", "asking"))

    def _hour_left(self) -> int:
        now = self.clock()
        while self.sent and now - self.sent[0] > 3600:
            self.sent.popleft()
        return PROMPTS_PER_HOUR - len(self.sent)

    def _remember(self, run: Run) -> None:
        self.table[run.run_id] = run
        while len(self.table) > KEEP_RUNS:
            old = next((k for k, r in self.table.items() if r.state not in ("running", "asking")), None)
            if old is None:
                break
            del self.table[old]

    async def _finish(self, run: Run, state: str, reason: str = "") -> None:
        if run.state in ("completed", "failed"):
            return
        run.state, run.reason = state, reason
        run.changed.set()
        if run.ask_task is not None and run.ask_task is not asyncio.current_task():
            run.ask_task.cancel()  # the card stays for the owner; nothing is sent to an ended run
        if run.sub is not None:
            with suppress(Exception):
                await run.sub.unsubscribe()
        if self.runs is not None and run.run_id in self.runs.live:
            await asyncio.shield(self.runs.record(run.agent, run.run_id, "chunk", {"characters": len(run.text)}))
            await asyncio.shield(self.runs.finish(run.agent, run.run_id, state, reason))

    async def _listen(self, run: Run) -> None:
        try:
            while True:
                try:
                    msg = await run.sub.next_msg(timeout=LISTEN_S)
                except TimeoutError:
                    if run.ask_task is not None and not run.ask_task.done():
                        continue  # a person is deciding the agent's question; the agent waits for it
                    raise
                if self.stopped(run.agent):
                    return await self._finish(run, "failed", "stopped")
                if msg.headers and msg.headers.get("Nats-Service-Error-Code"):
                    return await self._finish(run, "failed", "agent_error")
                if not msg.data:
                    return await self._finish(run, "completed")
                frame = json.loads(msg.data)
                kind, data = frame["type"], frame["data"]
                if kind == "response" and isinstance(data, dict) and isinstance(data.get("text"), str):
                    room = MAX_REPLY - len(run.text)
                    run.text += data["text"][:max(room, 0)]
                    run.truncated = run.truncated or len(data["text"]) > room
                elif kind == "question" and isinstance(data, dict):
                    await self._question(run, data, msg.reply)
                run.changed.set()
        except asyncio.CancelledError:
            raise
        except (NatsError, TimeoutError, ValueError, KeyError, TypeError) as error:
            await self._finish(run, "failed", error.__class__.__name__)

    async def _question(self, run: Run, data: dict, reply: str | None) -> None:
        text = str(data.get("text", ""))[:MAX_REPLY]
        # The harness comes from the owner-approved binding (verified at prompt time), never from the frame.
        route = classify(run.harness, data)
        if route == CLARIFICATION and reply:
            run.state, run.question, run.reply_to = "asking", {"id": str(data.get("id", "")), "text": text}, reply
        else:  # a permission question (or an unknown shape): a person decides, never the model
            run.refused_question = text or "the agent asked for a decision"
            if run.ask_task is not None and not run.ask_task.done():
                run.ask_task.cancel()  # one open question per run: the newer one replaces it (and is denied if unanswered)
            run.approval = {"action_id": None, "decision": "waiting"}
            run.ask_task = asyncio.create_task(self._ask_person(run, data, reply),
                                               name="legacy-agenttools-ask-" + run.run_id[:8])
        if self.runs is not None:
            await self.runs.record(run.agent, run.run_id, "question", {
                "kind": str(data.get("kind", ""))[:40], "route": route, "answered_by_model": False,
                "characters": len(text)})

    async def _ask_person(self, run: Run, data: dict, reply: str | None) -> None:
        """File the question as an Approvals card (MH-10) and send the owner's decision back, signed."""
        if self.queries is None:
            out = {"decision": "deny", "action_id": None}  # nobody to ask is a no
        else:
            try:
                out = await self.queries.ask(run.agent, run.harness, data)
            except asyncio.CancelledError:
                raise
            except Exception:  # a card that could not be filed or read is a no
                out = {"decision": "deny", "action_id": None}
        decision = out.get("decision") if out.get("decision") in ("allow", "deny") else "deny"
        if decision == "allow" and self.stopped(run.agent):
            decision = "deny"  # a Stop that came while the owner decided wins
        run.approval = {"action_id": out.get("action_id"), "decision": decision}
        run.changed.set()
        if reply and run.state in ("running", "asking"):
            body = json.dumps({"type": "decision", "data": {"id": str(data.get("id", ""))[:200], "decision": decision,
                                                           "action_id": out.get("action_id")}}).encode()
            nc = self.bus.nc if self.bus.connected else None
            if nc is not None:
                with suppress(Exception):
                    await nc.publish(reply, body, headers=self.bus.sender_headers(reply, body))
        if self.runs is not None:
            await self.runs.record(run.agent, run.run_id, "question", {
                "decided_by": "person" if out.get("action_id") else "none", "decision": decision,
                "answered_by_model": False})

    async def aclose(self) -> None:
        for run in list(self.table.values()):
            if run.task is not None:
                run.task.cancel()
            if run.ask_task is not None:
                run.ask_task.cancel()
            if run.state in ("running", "asking"):
                await self._finish(run, "failed", "gateway_stopping")


class AgentSession:
    """One Legacy turn: the six tools, with this turn's budget."""

    def __init__(self, tools: AgentTools):
        self.t = tools
        self.prompts = self.waits = 0
        self.seen: set[tuple[str, int]] = set()

    async def call(self, name: str, args: dict) -> dict:
        if name not in NAMES or not isinstance(args, dict):
            return {"error": "unknown tool"}
        try:
            return await getattr(self, "do_" + name)(**args)
        except TypeError:
            return {"error": "bad arguments"}

    # -------------------------------------------------------------- tools
    async def do_discover(self) -> dict:
        view = self.t.discovery.view("live" if self.t.bus.connected else "disconnected")
        if self.t.legacy_stopped():
            return {"connection": view.connection, "agents": [], "stopped": True}
        agents = [{"agent": a.id.removeprefix("agent:"), "last_seen": a.last_seen.isoformat(), "trust": a.trust}
                  for a in view.agents if a.state == "joined" and a.tools_ready and a.prompt_subject
                  and not self.t._is_held(a.id)]
        return {"connection": view.connection, "agents": agents}

    def _target(self, agent: str) -> tuple[str | None, str | None, str | None]:
        """(prompt subject, verified harness, None) of a joined agent, or (None, None, why it cannot be prompted)."""
        if agent == LEGACY_NAME:
            return None, None, "Legacy does not prompt itself."
        view = self.t.discovery.view("live")
        found = next((a for a in view.agents if a.id == f"agent:{agent}"), None)
        if found is None or found.state != "joined" or not found.tools_ready or not found.prompt_subject:
            return None, None, "That agent has not joined or is not verified and recent."
        return found.prompt_subject, verified_harness(found), None

    async def do_prompt(self, agent: str, text: str) -> dict:
        if not isinstance(agent, str) or not isinstance(text, str) or not text.strip() or len(text) > MAX_PROMPT:
            return {"error": "Give an agent name and a prompt of 1 to %d characters." % MAX_PROMPT}
        if self.t.stopped(agent):  # before anything else: a Stop is never queued behind a prompt
            await self.t.end_stopped()
            return {"error": "Agents are stopped (Stop or the agent kill switch). Nothing was sent."}
        subject, harness, why = self._target(agent)
        if subject is None:
            return {"error": why}
        key = (agent, hash(text))
        if self.prompts >= PROMPTS_PER_TURN:
            return {"error": "Prompt budget for this turn is used."}
        if key in self.seen:
            return {"error": "That agent already got this prompt in this turn."}
        if any(r.agent == agent and r.state in ("running", "asking") for r in self.t.table.values()):
            return {"error": "That agent still has an open run; wait for it or cancel it first."}
        if self.t.open_runs() >= OPEN_RUNS:
            return {"error": "Too many runs are open on this hub."}
        if self.t._hour_left() <= 0:
            return {"error": "The hourly prompt budget is used."}
        nc = self.t.bus.nc if self.t.bus.connected else None
        if nc is None or self.t.bus.nkey_seed is None:
            return {"error": "The message bus is not ready to send signed prompts."}
        body = json.dumps({"prompt": text}, ensure_ascii=False).encode()
        self.t.loop = asyncio.get_running_loop()
        run = Run(uuid4().hex, agent, key[1], harness=harness)
        inbox = nc.new_inbox()
        run.sub = await nc.subscribe(inbox)
        sender = self.t.bus.sender_headers(subject, body)
        try:
            if self.t.runs is not None:  # ledger first, as for Legacy's own turn
                await self.t.runs.start(agent, run.run_id, subject=subject, payload=body, sender=sender.get("Agent-Sender"))
            await nc.publish(subject, body, reply=inbox, headers=sender)
        except Exception as error:
            await self.t._finish(run, "failed", error.__class__.__name__)
            return {"error": "The prompt could not be sent."}
        self.prompts += 1
        self.seen.add(key)
        self.t.sent.append(self.t.clock())
        run.task = asyncio.create_task(self.t._listen(run), name="legacy-agenttools-" + run.run_id[:8])
        self.t._remember(run)
        return {"run_id": run.run_id, "agent": agent, "state": "running"}

    def _run(self, run_id) -> Run | None:
        return self.t.table.get(run_id) if isinstance(run_id, str) else None

    async def do_wait(self, run_id: str, seconds: float = MAX_WAIT_S) -> dict:
        run = self._run(run_id)
        if run is None:
            return {"error": "Unknown run."}
        if self.t.stopped(run.agent):
            await self.t.end_stopped()
            return run.view()
        if self.waits >= WAITS_PER_TURN:
            return {"error": "Wait budget for this turn is used."}
        self.waits += 1
        limit = min(max(float(seconds), 1.0), MAX_WAIT_S) if isinstance(seconds, (int, float)) else MAX_WAIT_S
        deadline = self.t.clock_async() + limit
        while run.state == "running" and (left := deadline - self.t.clock_async()) > 0:
            run.changed.clear()  # woken by every frame; returns only when the run ends, asks, or time is up
            with suppress(TimeoutError):
                await asyncio.wait_for(run.changed.wait(), left)
        return run.view()

    async def do_cancel(self, run_id: str) -> dict:
        run = self._run(run_id)
        if run is None:
            return {"error": "Unknown run."}
        if run.state in ("completed", "failed"):
            return run.view()
        if run.task is not None:
            run.task.cancel()
        await self.t._finish(run, "failed", "cancelled")
        return {**run.view(), "note": "The hub stopped listening. The agent protocol has no cancel; the agent may still act."}

    async def do_list(self) -> dict:
        return {"runs": [r.view() for r in reversed(self.t.table.values())]}

    async def do_answer_agent(self, run_id: str, text: str) -> dict:
        run = self._run(run_id)
        if run is None:
            return {"error": "Unknown run."}
        if not isinstance(text, str) or not text.strip() or len(text) > MAX_ANSWER:
            return {"error": "Give an answer of 1 to %d characters." % MAX_ANSWER}
        if self.t.stopped(run.agent):
            await self.t.end_stopped()
            return {"error": "Agents are stopped (Stop or the agent kill switch). Nothing was sent."}
        if run.state != "asking" or run.question is None or not run.reply_to:
            return {"error": "This run has no open clarification. Approvals are decided by a person, not here."}
        nc = self.t.bus.nc if self.t.bus.connected else None
        if nc is None:
            return {"error": "The message bus is not ready."}
        body = json.dumps({"type": "answer", "data": {"id": run.question["id"], "text": text}}, ensure_ascii=False).encode()
        try:
            await nc.publish(run.reply_to, body, headers=self.t.bus.sender_headers(run.reply_to, body))
        except Exception:
            return {"error": "The answer could not be sent."}
        run.state, run.question, run.reply_to = "running", None, None
        if self.t.runs is not None:
            await self.t.runs.record(run.agent, run.run_id, "question", {"answered_by_model": True, "characters": len(text)})
        return {"run_id": run.run_id, "state": "running"}
