# SPDX-License-Identifier: Apache-2.0
"""The local messages transport. MeshCore's separately approved routes stay separate."""

from datetime import timedelta
from hashlib import sha256
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import Depends, FastAPI, Header, Query, Request, Response
from pydantic import ConfigDict, Field, StringConstraints, TypeAdapter

from ..actions import FeatureAction
from ..auth import Principal
from ..builtin_apps.messages.matrix import Chat, Matrix, MessagesSettings
from ..builtin_apps.records import atomic_write
from ..context import Gateway
from ..errors import ApiError, error_responses
from ..executors import ExecResult
from ..identity import ctx_of
from ..identity.scopes import register_route_scope
from ..jsonbody import JsonBody

ORDER = 137
CHAT_PATH = "/v1/messages/chat"
PROPOSAL = CHAT_PATH + "/requests/{action_id}"
ACTION = "messages.chat_submit"
RoomID = Annotated[str, StringConstraints(pattern=r"^![A-Za-z0-9_-]+(:[A-Za-z0-9.:-]+)?$", max_length=255)]
ChatAddress = Annotated[str, StringConstraints(pattern=r"^@om_[a-f0-9]{64}:[A-Za-z0-9.:-]+$", max_length=255)]
IdempotencyKey = Annotated[UUID, Header(alias="Idempotency-Key")]
READ = "builtin-records:read"
WRITE = "builtin-records:write"

register_route_scope("GET,HEAD", CHAT_PATH, (READ,))
register_route_scope("POST", CHAT_PATH, (WRITE,))
register_route_scope("GET,HEAD", CHAT_PATH + r"/requests/[^/]+", ("actions:approve",))


class ChatBody(JsonBody):
    model_config = ConfigDict(extra="forbid")


class ActivateChat(ChatBody):
    action: Literal["activate"]


class CreateChatRoom(ChatBody):
    action: Literal["create"]
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    invite: list[ChatAddress] = Field(min_length=1, max_length=25)


class JoinChatRoom(ChatBody):
    action: Literal["join"]
    room_id: RoomID


class SendChatMessage(ChatBody):
    action: Literal["send"]
    room_id: RoomID
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]


ChatCommand = Annotated[ActivateChat | CreateChatRoom | JoinChatRoom | SendChatMessage, Field(discriminator="action")]


COMMAND = TypeAdapter(ChatCommand)


class ChatReceipt(JsonBody):
    action_id: str | None = None
    room_id: str | None = None
    event_id: str | None = None


def register(app: FastAPI, gw: Gateway) -> None:
    matrix = Matrix(gw.settings.section(MessagesSettings))
    app.state.messages_matrix = matrix
    principal = Depends(gw.principal)
    errors = error_responses(401, 403, 404, 409, 422, 429, 503)

    def authorize(request, response, p):
        registry = request.app.state.builtin_apps
        entry = registry.registry.get("messages")
        if p.kind != "person" or entry is None or not registry.allows(entry, request, p):
            raise app.state.identity.deny(p, "use Messages", reason="app_access", tell=True)
        response.headers["Cache-Control"] = "no-store"
        return entry

    def send_command(account_id, body, key):
        address = matrix.address(account_id)
        if body.action == "activate":
            matrix.activate(address)
            return ChatReceipt()
        if not matrix.registered(address):
            raise ApiError(409, "stale_precondition", "Activate Messages before joining a conversation")
        if body.action == "create":
            receipt = ChatReceipt(room_id=matrix.create(address, body.name, body.invite, key))
        elif body.action == "join":
            receipt = ChatReceipt(room_id=matrix.join(account_id, address, body.room_id))
        else:
            receipt = ChatReceipt(room_id=body.room_id, event_id=matrix.send(address, body.room_id, body.text, key))
        gw.events.publish_event("messages", "changed", {})
        return receipt

    records = app.state.builtin_apps.records
    pending = gw.settings.audit_path.parent / "messages-requests"

    def draft(params):
        try:
            data = (pending / params["draft"]).read_text(encoding="utf-8")
        except FileNotFoundError:
            raise ApiError(409, "stale_precondition", "The Messages proposal is unavailable") from None
        if sha256(data.encode()).hexdigest() != params["digest"]:
            raise ApiError(409, "stale_precondition", "The Messages proposal has changed")
        return COMMAND.validate_json(data.split("\n", maxsplit=1)[1])

    def apply(action, finish):
        requester = action.requested_by["id"]
        approver = gw.actions.repo.get(action.id).decided_by
        if not approver or approver["id"] != requester or "messages" in gw.disabled_apps():
            finish(ExecResult("failed", "Messages requires approval from the person who requested it"))
            return
        try:
            send_command(requester, draft(action.params), action.params["draft"])
        except ApiError as exc:
            finish(ExecResult("failed", exc.message))
            return
        finish(ExecResult("succeeded", "Messages request applied"))

    def release(action):
        (pending / action.params["draft"]).unlink(missing_ok=True)

    gw.actions.register_type(ACTION, FeatureAction("write", apply, release=release))

    def request_command(p, entry, body, key):
        if not p.is_owner:
            raise ApiError(403, "permission_denied", "The owner must request and approve CLI Messages changes")
        with records.locked(entry):
            ledger_key = f"messages:{sha256(p.id.encode()).hexdigest()}:{key}"
            if existing := gw.actions.repo.get_by_idempotency_key(ledger_key):
                if existing.state == "awaiting_approval" and draft(existing.params) != body:
                    raise ApiError(409, "conflict", "This key was used for a different Messages request")
                params = existing.params
            else:
                data = f"{uuid4()}\n{body.model_dump_json()}"
                params = {"draft": str(uuid4()), "digest": sha256(data.encode()).hexdigest()}
                atomic_write(pending / params["draft"], data)
            try:
                action, _ = gw.actions.request_feature(p, ACTION, params, idempotency_key=ledger_key,
                                                      expires_at=gw.clock() + timedelta(hours=1), pending_cap=True)
            finally:
                if existing is None and gw.actions.repo.get_by_idempotency_key(ledger_key) is None:
                    (pending / params["draft"]).unlink(missing_ok=True)
        return ChatReceipt(action_id=action["id"])

    @app.get(PROPOSAL, operation_id="messages.chat.proposal", tags=["messages"],
             openapi_extra={"security": [{"bearer": ["actions:approve"]}]}, response_model=ChatCommand, responses=errors)
    def preview(action_id: str, request: Request, response: Response, p: Principal = principal):
        authorize(request, response, p)
        if not p.is_owner:
            raise app.state.identity.deny(p, "review a Messages proposal", reason="owner_required", tell=True)
        action = gw.actions.get(action_id)
        if action["type"] != ACTION or action["requested_by"]["id"] != p.id:
            raise ApiError(404, "not_found", "There is no Messages proposal for this account")
        return draft(action["params"])

    @app.get(CHAT_PATH, operation_id="messages.chat.get", tags=["messages"],
             openapi_extra={"security": [{"bearer": [READ]}]}, response_model=Chat, responses=errors)
    def chat(request: Request, response: Response, p: Principal = principal,
             room: RoomID | None = None, before: str | None = Query(None, max_length=300)):
        authorize(request, response, p)
        return matrix.read(p.id, room, before)

    @app.post(CHAT_PATH, operation_id="messages.chat.submit", tags=["messages"],
              openapi_extra={"security": [{"bearer": [WRITE]}]}, response_model=ChatReceipt, responses=errors)
    def chat_submit(request: Request, response: Response, body: ChatCommand, idempotency_key: IdempotencyKey,
                    p: Principal = principal, approval: bool = False):
        entry = authorize(request, response, p)
        if approval:
            return request_command(p, entry, body, idempotency_key)
        ctx = ctx_of(request)
        if not (ctx and ctx.session and ctx.user and (ctx.session.transport == "cookie" or ctx.session.install_id)):
            raise app.state.identity.deny(p, "send directly from Messages", reason="session_required", tell=True)
        return send_command(p.id, body, idempotency_key)
