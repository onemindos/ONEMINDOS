# SPDX-License-Identifier: Apache-2.0
"""Settings > AI (worklist #33, #34): the model provider and key, Legacy chat, voice, and the built-in AI's rule.

GET  /v1/ai           owner: provider, model, whether a key is stored (its last four characters only), chat
                      and voice state, and the written rule for the built-in AI
POST /v1/ai/settings  owner: files ai.settings.set (202); the sealed key is staged until an owner approves
POST /v1/ai/test      owner: try a key (sealed, or the stored one) against the provider; keeps nothing
PUT  /v1/ai/rules     owner: turn "the AI may start apps without asking" on (step-up, a proven key) or off (L0)

The rule (#34) is the existing machinery, not a bypass: a standing approval for agent:legacy covering app.start
only, with accept_injection_risk (D-028: the owner accepts the risk per action type), plus agent:legacy's mode
moved to Auto within rules. Everything else Legacy files still waits in Approvals. Turning it off revokes the
rule and puts the mode back to Always ask.
"""

from __future__ import annotations

import shutil
from datetime import timedelta
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Header, Request, Response
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from ..apimodels import Action
from ..appsecrets.api import SealedInput
from ..auth import Principal
from ..context import Gateway
from ..errors import ApiError, error_responses
from ..identity import ctx_of
from ..identity.scopes import register_route_scope
from ..jsonbody import JsonBody
from ..ledger import utc
from ..legacy.aikey import TYPE, AIKeyStore, AISettingsChange
from ..legacy.model import LegacySettings, ModelError
from ..legacy.provider import DEFAULT_MODEL, PROVIDERS, client_for
from ..legacy.runtime import LEGACY

ORDER = 348  # before legacy (349), which reads app.state.ai_settings; after permissions (290) and automation (280)
PATH = "/v1/ai"
SCOPE = ("actions:approve",)
SECURITY = {"security": [{"bearer": list(SCOPE)}]}
register_route_scope("GET,HEAD", PATH, SCOPE)
register_route_scope("POST", PATH + "/settings", SCOPE)
register_route_scope("POST", PATH + "/test", SCOPE)
register_route_scope("PUT", PATH + "/rules", SCOPE)

LEGACY_NAME = LEGACY.id  # "agent:legacy"
RULE_NAME = "Built-in AI: start apps"
RULE_TYPE = "app.start"
RULE_DAYS = 30  # D-028's default lifetime; the owner renews it here
RULE_PER_DAY = 20
RULE_TEXT = (
    "Legacy reads status (apps, alerts, approvals, devices and places you can see) without asking.",
    "Legacy may start an app you already installed without asking.",
    "Installing, removing, updating, configuring, stopping or anything else is filed as a request you approve.",
)
SENT = ("With chat on, your question and the facts Legacy reads for it (approvals, alerts, device and place "
        "summaries) go to {provider} to be answered. Nothing else leaves the box.")


class AIProvider(BaseModel):
    id: str
    label: str
    default_model: str


class AIChat(BaseModel):
    state: Literal["ready", "off", "not_set_up", "on_box"] = Field(
        description="ready: provider key and chat on; off: set up but turned off; on_box: the on-box model answers")
    message: str


class AIVoice(BaseModel):
    available: bool
    engine: str | None = None
    message: str


class AIRule(BaseModel):
    on: bool = Field(description="the built-in AI may start installed apps without asking")
    policy_id: str | None = None
    expires_at: AwareDatetime | None = None
    state: Literal["active", "paused", "off"]
    mode: str = Field(description="agent:legacy's permission mode")
    text: list[str] = Field(description="the written rule, as the owner reads it")


class AIView(BaseModel):
    providers: list[AIProvider]
    provider: str | None
    model: str | None
    chat_enabled: bool
    key_set: bool
    key_last4: str | None = Field(description="the only part of the key shown again; the key itself never is")
    version: int = Field(description="send as expected_version with POST /v1/ai/settings")
    updated_at: AwareDatetime | None = None
    pending_action_id: str | None = Field(default=None, description="an ai.settings.set request waiting in Approvals")
    chat: AIChat
    voice: AIVoice
    rule: AIRule
    data_notice: str


class AITestRequest(JsonBody):
    model_config = ConfigDict(extra="forbid")
    provider: str = Field(pattern=r"^[a-z][a-z0-9-]{0,31}$")
    sealed: SealedInput | None = Field(default=None, description="a key to try, sealed like POST /v1/ai/settings; "
                                                                  "left out, the stored key is tried")
    model: str | None = Field(default=None, max_length=80)


class AIModelOption(BaseModel):
    id: str
    display_name: str


class AITestResult(BaseModel):
    ok: bool
    message: str = Field(description="Connected: <model>, or why not, in plain words")
    models: list[AIModelOption]


class AIRuleChange(JsonBody):
    model_config = ConfigDict(extra="forbid")
    app_start: bool = Field(description="true: the built-in AI may start installed apps without asking")


def voice_status(cfg: LegacySettings) -> AIVoice:
    """The box's read-aloud voice, as it really is: the configured engine, or why there is none and how to add it."""
    engine = effective_speech_engine(cfg)
    if engine:
        return AIVoice(available=True, engine=cfg.speech_engine, message="Legacy can read answers aloud with the box's own voice.")
    if shutil.which("espeak-ng"):
        return AIVoice(available=False, engine=None, message=(
            "espeak-ng is installed, but Legacy's voice is not turned on. The box setting "
            "ONEMIND_LEGACY_SPEECH_ENGINE=espeak-ng turns it on."))
    return AIVoice(available=False, engine=None, message=(
        "No voice engine on this box. Read-aloud uses espeak-ng (Debian package espeak-ng, in the OneMind x86 image) "
        "with the box setting ONEMIND_LEGACY_SPEECH_ENGINE=espeak-ng."))


def effective_speech_engine(cfg: LegacySettings) -> str | None:
    """The engine Legacy speaks with: the configured one, found on this box. Unset means no voice."""
    return shutil.which(cfg.speech_engine) if cfg.speech_engine else None


def register(app: FastAPI, gw: Gateway) -> None:
    cfg = gw.settings.section(LegacySettings)
    store = AIKeyStore(gw, app.state.app_secrets)
    gw.actions.register_type(TYPE, store.action())
    app.state.ai_settings = store
    app.state.ai_test_transport = None  # tests swap in an httpx.MockTransport

    def owner(request: Request, p: Principal = Depends(gw.principal)) -> Principal:
        if not p.is_owner:
            gw.audit.append("authz.denied", p.as_dict(), None, {"attempted": "open AI settings", "reason": "permission_denied"})
            raise ApiError(403, "permission_denied", "Only an owner may open the AI settings")
        return p

    def rule_view() -> AIRule:
        modes = getattr(getattr(app.state, "permissions", None), "modes", None)
        mode = modes.effective(LEGACY_NAME) if modes is not None else "ask"
        row = _rule_row()
        on = bool(row and row["state"] == "active" and mode in ("auto", "headless"))
        return AIRule(on=on, policy_id=row["id"] if row else None,
                      expires_at=row["expires_at"] if row else None,
                      state=(row["state"] if row and row["state"] in ("active", "paused") else "off"),
                      mode=mode, text=list(RULE_TEXT))

    def _rule_row() -> dict | None:
        svc = getattr(app.state, "automation", None)
        if svc is None:
            return None
        for p in svc.repo.list_policies(with_paused=True):
            if (p["allow"]["requested_by"] == [LEGACY_NAME] and p["allow"]["types"] == [RULE_TYPE]
                    and p.get("accept_injection_risk")):
                return svc.policies.to_json(p)
        return None

    def view() -> AIView:
        c = store.config()
        source = app.state.legacy_model.source() if getattr(app.state, "legacy_model", None) else None
        if c.active:
            chat = AIChat(state="ready", message=f"Legacy answers with {PROVIDERS[c.provider]} ({c.model}). "
                                                 "It needs the internet; offline it says so plainly.")
        elif source == "on_box":
            chat = AIChat(state="on_box", message="Legacy answers with the on-box model.")
        elif c.key_set:
            chat = AIChat(state="off", message="A key is stored. Turn Legacy chat on to use it.")
        else:
            chat = AIChat(state="not_set_up", message="Legacy chat is off: add an API key and pick a model.")
        pending = next((a.id for a in gw.actions.repo.list({"awaiting_approval"}) if a.type == TYPE), None)
        label = PROVIDERS.get(c.provider or "anthropic", "the provider")
        return AIView(providers=[AIProvider(id=k, label=v, default_model=DEFAULT_MODEL[k]) for k, v in PROVIDERS.items()],
                      provider=c.provider, model=c.model, chat_enabled=c.chat_enabled, key_set=c.key_set,
                      key_last4=c.key_last4, version=c.version, updated_at=utc(c.updated_at) if c.updated_at else None, pending_action_id=pending,
                      chat=chat, voice=voice_status(cfg), rule=rule_view(), data_notice=SENT.format(provider=label))

    @app.get(PATH, operation_id="ai.get", tags=["ai"], response_model=AIView, openapi_extra=SECURITY,
             responses=error_responses(401, 403))
    def get_ai(response: Response, _: Principal = Depends(owner)):
        """The AI settings. The key is never returned: only whether one is stored and its last four characters."""
        response.headers["Cache-Control"] = "no-store"
        return view()

    @app.post(PATH + "/settings", operation_id="ai.settings.request_change", tags=["ai"], status_code=202,
              response_model=Action, openapi_extra=SECURITY,
              responses={200: {"model": Action}, **error_responses(401, 403, 409, 422)})
    def request_change(body: AISettingsChange, response: Response,
                       key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=200)],
                       p: Principal = Depends(owner)):
        """File a change for an owner to approve (the sensitive tier's step-up). A new key travels sealed."""
        action, created = store.request(p, body, key)
        response.headers["Cache-Control"] = "no-store"
        response.headers["Location"] = f"/v1/actions/{action['id']}"
        if not created:
            response.status_code = 200
        return action

    @app.post(PATH + "/test", operation_id="ai.test", tags=["ai"], response_model=AITestResult, openapi_extra=SECURITY,
              responses=error_responses(401, 403, 422))
    async def test_key(body: AITestRequest, response: Response,
                       key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=200)],
                       p: Principal = Depends(owner)):
        """Ask the provider which models the key may use. Nothing is stored; the key is never echoed."""
        response.headers["Cache-Control"] = "no-store"
        if body.provider not in PROVIDERS:
            raise ApiError(422, "conflict", f"Unknown provider {body.provider!r}")
        secret = store.open_key(body.provider, body.sealed) if body.sealed else store.api_key(body.provider)
        if not secret:
            return AITestResult(ok=False, message="No key is stored for this provider yet.", models=[])
        client = client_for(body.provider, secret, body.model or DEFAULT_MODEL[body.provider],
                            transport=app.state.ai_test_transport)
        try:
            models = await client.models()
        except ModelError as error:
            gw.audit.append("ai.key.tested", p.as_dict(), None, {"provider": body.provider, "ok": False})
            return AITestResult(ok=False, message=error.plain or "The provider could not be reached.", models=[])
        gw.audit.append("ai.key.tested", p.as_dict(), None, {"provider": body.provider, "ok": True})
        options = [AIModelOption(id=m.id, display_name=m.display_name) for m in models]
        chosen = body.model or DEFAULT_MODEL[body.provider]
        if body.model and all(m.id != body.model for m in models):
            return AITestResult(ok=False, message=f"The key works, but it may not use {body.model}. Pick another model.",
                                models=options)
        shown = chosen if any(m.id == chosen for m in models) else (models[0].id if models else chosen)
        return AITestResult(ok=True, message=f"Connected: {shown}", models=options)

    @app.put(PATH + "/rules", operation_id="ai.rules.set", tags=["ai"], response_model=AIRule, openapi_extra=SECURITY,
             responses=error_responses(401, 403, 409, 422))
    def set_rules(body: AIRuleChange, request: Request, response: Response,
                  key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=200)],
                  p: Principal = Depends(owner)):
        """Turn the built-in AI's rule on (a loosening: the security-settings step-up, a proven key) or off (L0)."""
        response.headers["Cache-Control"] = "no-store"
        svc = getattr(app.state, "automation", None)
        engine = getattr(app.state, "permissions", None)
        if svc is None or engine is None or engine.modes is None:
            raise ApiError(409, "conflict", "The rules engine is not running on this box")
        modes, row = engine.modes, _rule_row()
        ctx = ctx_of(request)
        uid = ctx.user.id if ctx is not None and ctx.user is not None else None
        if not body.app_start:
            if row is not None:
                svc.policies.revoke(p, row["id"])
            if modes.check_change(p, LEGACY_NAME, "ask", uid) == "tighten":
                modes.set(p, LEGACY_NAME, "ask", "AI settings: start apps turned off", "tighten", None)
            return rule_view()
        if row is not None and row["state"] == "active" and modes.effective(LEGACY_NAME) in ("auto", "headless"):
            return rule_view()
        ident = getattr(app.state, "identity", None)
        via = "token"
        if ident is not None:
            via = ident.require_step_up(ctx, p, "let the built-in AI start apps", op="ai.rules.set",
                                        target=LEGACY_NAME, body=body.model_dump(mode="json"))
        direction = modes.check_change(p, LEGACY_NAME, "auto", uid)
        if row is None or row["state"] != "active":
            if row is not None:
                svc.policies.revoke(p, row["id"])
            from ..automation.policies import PolicyBody

            svc.policies.create(p, PolicyBody.model_validate({
                "name": RULE_NAME,
                "allow": {"types": [RULE_TYPE], "requested_by": [LEGACY_NAME], "params": {}, "open": ["app_id"]},
                "limits": {"per_day": RULE_PER_DAY},
                "expires_at": (gw.clock() + timedelta(days=RULE_DAYS)).isoformat(),
                "notify_after": "digest", "accept_injection_risk": True,
            }), approval=via)
        if direction == "loosen":
            modes.set(p, LEGACY_NAME, "auto", "AI settings: the built-in AI may start apps", "loosen", via)
        return rule_view()
