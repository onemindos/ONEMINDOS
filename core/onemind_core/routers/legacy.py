# SPDX-License-Identifier: Apache-2.0
"""Authenticated Legacy chat, conversation records and the Overview briefing."""

import asyncio
import json
from contextlib import aclosing
from datetime import datetime
from typing import Annotated, Literal, NotRequired, TypedDict
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from anyio import CancelScope
from fastapi import Depends, FastAPI, Request
from fastapi.responses import Response, StreamingResponse
from pydantic import ConfigDict, Field, StringConstraints, TypeAdapter

from ..agent_query import AgentQueries
from ..auth import Principal
from ..builtin_apps.legacy.record import CHAT_TAG
from ..builtin_apps.records import (
    CreateRecordRequest,
    RecordInput,
    RecordUpdate,
    UpdateRecordRequest,
)
from ..context import Gateway
from ..errors import ApiError, error_responses
from ..identity import ctx_of
from ..identity.scopes import register_route_scope, within
from ..jsonbody import JsonBody
from ..legacy.agenttools import SCOPE as AGENTS_SCOPE, AgentTools
from ..legacy import brief
from ..legacy.bus import LegacyBus
from ..legacy.context import Context, context_references, safe_context
from ..legacy.aikey import LegacyModel
from ..legacy.model import LegacySettings, ModelError
from ..legacy.durable import TurnJournal, turn_id
from ..legacy.runtime import LEGACY, Runtime
from .ai import effective_speech_engine
from .builtin_apps import IdempotencyKey

ORDER = 349
SUMMARY_CHARS = 700
WORDING = ("Word these brief facts for the person in at most four short sentences. Use only these facts, "
           "keep every number, and say plainly when something could not be read.")
TURNS = "/v1/legacy/turns"
TURN_BUSY = "legacy_turn_busy"
BUSY_MESSAGE = "A Legacy turn is still running for this conversation"
SPEAK = "/v1/legacy/speak"
BRIEFING = "/v1/legacy/briefing"
register_route_scope("POST", TURNS, ("builtin-records:write",))
register_route_scope("GET,HEAD", BRIEFING, ("builtin-records:read",))
register_route_scope("POST", SPEAK, ("builtin-records:read",))
MAX_TURNS = 5
SPEAK_LIMIT = 2000
SPEAK_SECONDS = 20


class Turn(JsonBody):
    model_config = ConfigDict(extra="forbid")

    prompt: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=3000)]
    conversation_id: UUID | None = None
    intent: Literal["chat", "attention", "overnight", "devices", "place"] = "chat"
    place_id: Annotated[str, Field(min_length=1, max_length=128)] | None = None
    timezone: Annotated[str, Field(min_length=1, max_length=64)] = "UTC"
    allow_action_request: bool = False
    # Carry-over: a conversation holds 5 turns. To go on, start a new one that names the full one; the box writes the
    # short summary itself (from the saved questions, no model needed) and hands it to Legacy as the new start.
    continue_from: UUID | None = None


class Speak(JsonBody):
    model_config = ConfigDict(extra="forbid")

    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=SPEAK_LIMIT)]


class BriefLine(JsonBody):
    text: str
    href: str | None = Field(default=None, description="In-app link to the record or screen the fact came from")
    as_of: datetime | None = Field(default=None, description="When the source last reported this fact")


class BriefSection(JsonBody):
    id: Literal["waiting", "overnight", "today", "day", "backups", "updates", "weather"]
    title: str
    state: Literal["ok", "attention", "empty", "unavailable", "not_set_up"]
    source: str
    lines: list[BriefLine]


class Briefing(JsonBody):
    text: str = Field(description="One line: the greeting and the counts of alerts and approvals")
    period: Literal["morning", "afternoon", "evening"]
    generated_at: datetime
    sections: list[BriefSection] = Field(description="Facts assembled by fixed rules, each with its source and link")
    legacy: Literal["ready", "not_set_up", "unavailable"] = Field(
        description="not_set_up: no model is set up (no AI key in Settings > AI and no on-box model), so the brief is the plain facts")
    worded_by: Literal["rules", "legacy"]
    summary: str | None = Field(default=None, description="Legacy's wording of the same facts (words=legacy only)")


class LegacyEvent(JsonBody):
    """One JSON object per line in the Legacy chat stream."""

    type: Literal["sources", "text", "approval", "carried", "done", "error"]
    text: str | None = None
    sources: list[str] | None = None
    references: list[dict[str, str]] | None = None
    action_id: str | None = None
    state: str | None = None
    conversation_id: str | None = None
    error: str | None = None
    message: str | None = None
    carried_from: str | None = None


class SavedTurn(TypedDict):
    key: str
    input: dict
    answer: str
    sources: list[str]
    approvals: list[dict]
    references: NotRequired[list[dict[str, str]]]


SAVED_TURNS = TypeAdapter(list[SavedTurn])


class TurnResponse(StreamingResponse):
    async def stream_response(self, send):
        try:
            await super().stream_response(send)
        finally:
            # A disconnect can interrupt send() while the turn is suspended at yield.
            with CancelScope(shield=True):
                await self.body_iterator.aclose()


def carry_summary(turns: list[SavedTurn]) -> str:
    """A plain recap of an earlier conversation: what the person asked and the start of each answer. No model needed."""
    lines = []
    for item in turns:
        asked = " ".join(item["input"]["prompt"].split())[:160]
        said = " ".join(item["answer"].split())[:160]
        lines.append(f"You asked: {asked}" + (f" | Legacy said: {said}" if said else ""))
    return "\n".join(lines)[:2400]


def user_timezone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except (ValueError, ZoneInfoNotFoundError):
        raise ApiError(422, "conflict", "Choose a valid IANA timezone") from None


def register(app: FastAPI, gw: Gateway) -> None:
    cfg = gw.settings.section(LegacySettings)
    bus = LegacyBus(gw.bus, getattr(app.state, "agent_runs", None))  # MH-13: set by routers/agents.py
    # Settings > AI (#33): the provider key when chat is on there, else the on-box model (routers/ai.py, ORDER 348).
    model = LegacyModel(cfg, getattr(app.state, "ai_settings", None))
    app.state.legacy_model = model
    runtime = Runtime(app, gw, model)
    app.state.agent_queries = AgentQueries(gw)  # MH-10: an agent's permission question becomes an Approvals card
    # MH-14: the hub prompts from its own account, so cutting agent users does not stop it; the tools read the
    # same Stop/kill switch the gateway enforces (agent_stop.held covers both) before every prompt and answer.
    agent_tools = AgentTools(gw.bus, app.state.agent_discovery, getattr(app.state, "agent_runs", None),
                             queries=app.state.agent_queries, held=lambda pid: app.state.agent_stop.held(pid))
    app.state.legacy_agent_tools = agent_tools
    gw.events.subscribe("agents.stopped", agent_tools.on_stop)  # the kill switch
    gw.events.subscribe("system.stop", agent_tools.on_stop)     # Stop (any scope); ends only the runs it covers
    gw.on_shutdown(agent_tools.aclose)
    journal = TurnJournal(gw.bus) if gw.bus.url else None  # MH-18: resumable turns in JetStream KV
    app.state.legacy = runtime
    if cfg.model:
        gw.on_startup(bus.start)
        gw.on_shutdown(bus.stop)
    records = app.state.builtin_apps.records
    active = set()

    def author(request, p):
        if p.kind != "person" or p.role == "guest":
            raise gw.actions._deny(p, "open Legacy chat")
        app.state.agent_stop.refuse_agent_request(request, LEGACY)
        return app.state.builtin_apps.entry("legacy", request, p)

    async def word(request, p, sections):
        """Legacy words the rule-made facts, or the brief stays plain. Returns (legacy state, summary)."""
        if not model.ready():
            return "not_set_up", None
        text = []
        try:
            async with asyncio.timeout(30):
                async for event in runtime.stream(request, p, [{"role": "user", "content": WORDING}],
                                                  {"brief": brief.facts(sections)}, False):
                    if event["type"] == "text":
                        text.append(event["text"])
        except (ModelError, TimeoutError):
            return "unavailable", None
        summary = "".join(text).strip()[:SUMMARY_CHARS]
        return ("ready", summary) if summary else ("unavailable", None)

    @app.get(BRIEFING, tags=["legacy"], operation_id="legacy.briefing", response_model=Briefing,
             responses=error_responses(401, 403, 404, 409, 422),
             openapi_extra={"security": [{"bearer": ["builtin-records:read"]}]})
    async def briefing(request: Request, p: Principal = Depends(gw.principal),
                       timezone: Annotated[str, Field(min_length=1, max_length=64)] = "UTC",
                       words: Literal["rules", "legacy"] = "rules"):
        """The morning or evening brief: sections made by fixed rules from views the person can open.

        It works with no model. With `words=legacy` and an on-box model, Legacy also words the same facts."""
        zone = user_timezone(timezone)
        author(request, p)
        context = Context(app, gw, request, p)
        async with context.http:
            period, attention, sections = await brief.assemble(context, zone)
        identity = ctx_of(request)
        name = identity.user.display_name if identity and identity.user else None
        greeting = f"Good {period}" + (f", {name}" if name else "")
        parts = []
        for label in ("alert", "approval"):
            rows = attention[label + "s"]
            parts.append(f"{label.capitalize()}s unavailable" if rows is None else
                         f"{len(rows)} {label}" + ("" if len(rows) == 1 else "s"))
        legacy, summary = ("ready" if model.ready() else "not_set_up"), None
        if words == "legacy":
            legacy, summary = await word(request, p, sections)
        return Briefing(text=f"{greeting}. {' · '.join(parts)}.", period=period, generated_at=gw.clock(),
                        sections=sections, legacy=legacy, worded_by="legacy" if summary else "rules", summary=summary)

    @app.post(SPEAK, tags=["legacy"], operation_id="legacy.speak", response_class=Response,
              responses={200: {"content": {"audio/wav": {"schema": {"type": "string", "format": "binary"}}}},
                         **error_responses(401, 403, 404, 422, 503)},
              openapi_extra={"security": [{"bearer": ["builtin-records:read"]}]})
    async def speak(body: Speak, request: Request, p: Principal = Depends(gw.principal)):
        """Read an answer aloud with the box's own voice (espeak-ng). The audio is made here and never stored."""
        author(request, p)
        engine = effective_speech_engine(cfg)
        if not engine:
            raise ApiError(503, "unavailable", "The box has no voice engine set up")
        try:
            proc = await asyncio.create_subprocess_exec(
                engine, "--stdout", "-s", "165", "--", body.text,
                stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
            try:
                audio, _ = await asyncio.wait_for(proc.communicate(), SPEAK_SECONDS)
            except TimeoutError:
                proc.kill()
                await proc.wait()
                raise ApiError(503, "unavailable", "The box voice took too long") from None
        except OSError:
            raise ApiError(503, "unavailable", "The box has no voice engine set up") from None
        if proc.returncode != 0 or not audio.startswith(b"RIFF"):
            raise ApiError(503, "unavailable", "The box voice could not read that")
        return Response(audio, media_type="audio/wav", headers={"Cache-Control": "no-store"})

    @app.post(TURNS, tags=["legacy"], operation_id="legacy.turn", response_class=StreamingResponse,
              responses={200: {"content": {"application/x-ndjson": {"schema": LegacyEvent.model_json_schema()}}},
                         **error_responses(401, 403, 404, 409, 422, 503)},
              openapi_extra={"security": [{"bearer": ["builtin-records:write"]}]})
    async def turn(body: Turn, key: IdempotencyKey, request: Request, p: Principal = Depends(gw.principal)):
        entry = author(request, p)
        if not model.ready():
            raise ApiError(503, "unavailable", "Legacy is not set up: add an AI key in Settings > AI, or set up an "
                           "on-box model", reason="legacy_not_set_up")
        if body.continue_from is not None and body.conversation_id is not None:
            raise ApiError(422, "conflict", "Continue from an earlier conversation or reopen one, not both")
        if body.intent == "place" and not body.place_id:
            raise ApiError(422, "conflict", "Choose a place for this summary")
        zone = user_timezone(body.timezone)
        identity = ctx_of(request)
        if identity is not None and not within("builtin-records:read", identity.scopes):
            raise gw.actions._deny(p, "use Legacy conversation records")
        allow = (body.allow_action_request and p.is_owner
                 and (identity is None or within("actions:request", identity.scopes)))
        # MH-14: agent tools need the same owner opt-in as action requests, plus the agents:prompt scope.
        agents = (agent_tools.session() if allow and (identity is None or within(AGENTS_SCOPE, identity.scopes))
                  and agent_tools.available() else None)
        create_key = f"legacy:{key}"
        record_id = body.conversation_id or records.create_id(entry, p, create_key)
        current = None
        try:
            current = await asyncio.to_thread(records.current, entry, record_id, p)
        except ApiError as error:
            if body.conversation_id is not None or error.status != 404:
                raise
        finally:
            gw.audit.append("legacy.read", p.as_dict(), None, {"source": "conversation", "record_id": str(record_id)})
        turns = []
        carried = None
        if current is not None:
            if current.author != p.id or current.place_id != body.place_id or CHAT_TAG not in current.tags:
                raise ApiError(404, "not_found", "Legacy conversation is unavailable")
            try:
                saved = json.loads(current.body)
                turns = SAVED_TURNS.validate_python(saved["turns"])
                carried = saved.get("carried")
            except (ValueError, TypeError, KeyError, AttributeError):
                raise ApiError(409, "conflict", "Conversation cannot be continued") from None
        elif body.continue_from is not None:
            try:
                earlier = await asyncio.to_thread(records.current, entry, body.continue_from, p)
            finally:
                gw.audit.append("legacy.read", p.as_dict(), None,
                                {"source": "conversation", "record_id": str(body.continue_from)})
            if earlier.author != p.id or earlier.place_id != body.place_id or CHAT_TAG not in earlier.tags:
                raise ApiError(404, "not_found", "Legacy conversation is unavailable")
            try:
                before = SAVED_TURNS.validate_python(json.loads(earlier.body)["turns"])
            except (ValueError, TypeError, KeyError):
                raise ApiError(409, "conflict", "Conversation cannot be continued") from None
            carried = {"from": str(body.continue_from), "summary": carry_summary(before)}
        intent = body.intent
        if intent == "chat":
            wording = body.prompt.casefold().strip(" ?.!'’")
            if wording in {"what needs me", "what needs my attention", "what needs attention"}:
                intent = "attention"
            elif wording in {"what happened overnight", "what happened last night"}:
                intent = "overnight"
            elif wording in {"what devices are out", "where are my devices", "where are my robots", "where are my drones"}:
                intent = "devices"
        input_ = body.model_dump(mode="json", exclude={"conversation_id"})
        replay = next((item for item in turns if item["key"] == key), None)
        if replay and replay["input"] != input_:
            raise ApiError(409, "conflict", "Idempotency-Key belongs to another Legacy turn")
        if not replay and len(turns) >= MAX_TURNS:
            raise ApiError(409, "conflict", "Start another Legacy conversation")
        if record_id in active:
            raise ApiError(409, "conflict", BUSY_MESSAGE, reason=TURN_BUSY)

        async def generate():
            if replay:
                if carried:
                    yield {"type": "carried", "carried_from": carried["from"], "text": carried["summary"]}
                yield {"type": "sources", "sources": replay["sources"],
                       **({"references": replay["references"]} if replay.get("references") else {})}
                for proposal in replay["approvals"]:
                    yield proposal
                yield {"type": "text", "text": replay["answer"]}
                yield {"type": "done", "conversation_id": str(record_id)}
                return
            if carried:
                yield {"type": "carried", "carried_from": carried["from"], "text": carried["summary"]}
            context = Context(app, gw, request, p)
            async with context.http:
                data = {}
                if intent == "attention":
                    data = await context.attention()
                elif intent == "overnight":
                    data = await context.overnight(zone)
                elif intent == "devices":
                    data = await context.devices()
                elif body.place_id:
                    data = await context.place(body.place_id)
                    if data is None:
                        raise ApiError(404, "not_found", "Place is unavailable")
            context_data = safe_context(data)
            references = context_references(context_data)
            yield {"type": "sources", "sources": context.sources, **({"references": references} if references else {})}
            messages = []
            if carried:
                messages.append({"role": "system", "content": "This continues an earlier conversation with the same person. "
                                 "Recap of it (their questions and the start of each answer):\n" + carried["summary"]})
            for item in turns:
                messages += [{"role": "user", "content": item["input"]["prompt"]},
                             {"role": "assistant", "content": item["answer"]}]
            messages.append({"role": "user", "content": body.prompt})
            chunks, approval_refs = [], []
            async with aclosing(runtime.stream(request, p, messages, context_data, allow, journal,
                                               turn_id(str(record_id), key), agents=agents)) as stream:
                async for event in stream:
                    if event["type"] == "text":
                        chunks.append(event["text"])
                    elif event["type"] == "approval":
                        approval_refs.append(event)
                    yield event
            turns.append({"key": key, "input": input_, "answer": "".join(chunks),
                          "sources": context.sources, "approvals": approval_refs, "references": references})
            record = RecordInput(kind="conversation", title=current.title if current else "Legacy conversation",
                                 body=json.dumps({"turns": turns, **({"carried": carried} if carried else {})}, ensure_ascii=False), place_id=body.place_id,
                                 tags=[CHAT_TAG])
            if current:
                change = UpdateRecordRequest(change="update", record_id=record_id,
                                             record=RecordUpdate(**record.model_dump(), version=current.version))
            else:
                change = CreateRecordRequest(change="create", record=record)
            await asyncio.to_thread(records.change, entry, p, change, create_key)
            yield {"type": "done", "conversation_id": str(record_id)}

        async def events():
            try:
                async with aclosing(generate()) as stream:
                    async for event in stream:
                        yield event
            except ApiError as exc:
                yield {"type": "error", "error": exc.error, "message": exc.message}
            except ModelError as exc:
                yield {"type": "error", "error": "legacy_unavailable",
                       "message": exc.plain or "Legacy could not finish this turn"}
            except (TimeoutError, ValueError):
                yield {"type": "error", "error": "legacy_unavailable", "message": "Legacy could not finish this turn"}

        async def response():
            if record_id in active:
                yield (json.dumps({"type": "error", "error": TURN_BUSY, "message": BUSY_MESSAGE}) + "\n").encode()
                return
            active.add(record_id)
            try:
                async with aclosing(bus.turn(events())) as stream:
                    async for event in stream:
                        yield (json.dumps(event, ensure_ascii=False) + "\n").encode()
            except ModelError:
                yield b'{"type":"error","error":"legacy_unavailable","message":"Legacy bus unavailable"}\n'
            finally:
                active.discard(record_id)

        return TurnResponse(response(), media_type="application/x-ndjson", headers={"Cache-Control": "no-store"})
