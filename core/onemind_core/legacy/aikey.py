# SPDX-License-Identifier: Apache-2.0
"""Settings > AI: the provider, the API key, the model and whether Legacy chat is on (worklist #33).

Storage: the box secret store (appsecrets/), namespace `@ai`, which no catalogue app can own (app ids are
DNS-safe). Two rows, both AES-256-GCM under the store key, so a copy of the database alone reveals nothing:

    (<provider>, "api_key")  the key itself
    ("settings", "json")     {"provider", "model", "chat_enabled", "key_last4"}: the last four characters are
                             the only part of the key anyone sees again

A change is an owner request ("ai.settings.set", risk sensitive) that waits in Approvals like a Vault change.
The browser seals a new key to the box (context `onemind/app-secrets/@ai/<provider>`); the gateway stages it
as ciphertext, and only an owner's approval (the step-up of the sensitive tier: a password and authenticator
code, or a passkey, D-034) commits it. Nothing returns the key; there is no reveal.
"""

from __future__ import annotations

import json
import re
from collections import OrderedDict
from contextlib import aclosing
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from threading import Lock

from pydantic import BaseModel, ConfigDict, Field

from ..jsonbody import JsonBody

from ..actions import FeatureAction
from ..appsecrets.api import SealedInput
from ..appsecrets.crypto import SealedInputError, sealed_context
from ..appsecrets.service import DEFAULT_TTL
from ..appsecrets.store import NewValue, StagedValue
from ..auth import Principal
from ..errors import ApiError
from ..executors import ExecResult
from ..ledger import TERMINAL, same_requester
from .model import LegacySettings, ModelError, Ollama
from .provider import DEFAULT_MODEL, MODEL_RE, PROVIDERS, client_for

NAMESPACE = "@ai"
TYPE = "ai.settings.set"
KEY = "api_key"
SETTINGS = ("settings", "json")
MAX_KEY = 512
KEY_RE = re.compile(r"^[\x21-\x7e]{16,512}$")  # printable, no spaces; real keys are long


@dataclass(frozen=True)
class AIConfig:
    provider: str | None = None
    model: str | None = None
    chat_enabled: bool = False
    key_last4: str | None = None
    version: int = 0  # the settings row's version; 0 = never saved
    key_set: bool = False
    updated_at: datetime | None = None

    @property
    def active(self) -> bool:
        return bool(self.chat_enabled and self.provider and self.model and self.key_set)


class AISettingsChange(JsonBody):
    model_config = ConfigDict(extra="forbid")
    provider: str = Field(pattern=r"^[a-z][a-z0-9-]{0,31}$", description="anthropic (more providers later)")
    model: str | None = Field(default=None, max_length=80, description="the provider's model id, e.g. claude-opus-5-5")
    chat_enabled: bool = Field(default=False, description="turn Legacy chat on with this provider")
    key: str = Field(default="keep", pattern=r"^(keep|set|clear)$", description="keep the stored key, set a new one, or clear it")
    sealed: SealedInput | None = Field(default=None, description=(
        "with key=set: {\"values\": {\"provider\": {\"api_key\": \"...\"}}} sealed to GET /v1/secrets/public-key with "
        "the context onemind/app-secrets/@ai/<provider>"))
    expected_version: int = Field(ge=0, le=2_147_483_646, strict=True,
                                  description="the version GET /v1/ai showed; 0 when nothing was saved yet")


def _aad(name: str, key: str, version: int) -> bytes:
    return "\0".join(("onemind/ai-settings/v1", name, key, str(version))).encode()


class AIKeyStore:
    def __init__(self, gw, secrets):
        self.gw, self.secrets, self.repo = gw, secrets, secrets.repo
        self.lock = Lock()

    # ---- reads -------------------------------------------------------------------------------------
    def config(self) -> AIConfig:
        rows = self.repo.current(NAMESPACE)
        row = rows.get(SETTINGS)
        if row is None:
            return AIConfig()
        try:
            data = json.loads(self.secrets.key.decrypt(row.nonce, row.ciphertext, _aad(*SETTINGS, row.version)))
        except Exception:  # an unreadable row (a store key from another box): treat as not set up
            return AIConfig(version=row.version)
        provider = data.get("provider") if data.get("provider") in PROVIDERS else None
        return AIConfig(provider=provider, model=data.get("model"), chat_enabled=bool(data.get("chat_enabled")),
                        key_last4=data.get("key_last4"), version=row.version,
                        key_set=provider is not None and (provider, KEY) in rows, updated_at=row.updated_at)

    def api_key(self, provider: str) -> str | None:
        row = self.repo.current(NAMESPACE).get((provider, KEY))
        if row is None:
            return None
        return self.secrets.key.decrypt(row.nonce, row.ciphertext, _aad(provider, KEY, row.version)).decode()

    def open_key(self, provider: str, sealed: SealedInput) -> str:
        """Open a key the browser sealed for this provider. The message never contains any part of it."""
        try:
            form = json.loads(self.secrets.key.open_sealed(sealed.model_dump(exclude_none=True),
                                                           sealed_context(f"{NAMESPACE}/{provider}")))
            value = form["values"]["provider"][KEY]
        except (SealedInputError, ValueError, KeyError, TypeError):
            raise ApiError(422, "conflict", "The sealed key could not be read on this box", reason="bad_sealed") from None
        if not isinstance(value, str) or not KEY_RE.fullmatch(value.strip()):
            raise ApiError(422, "conflict", "That does not look like an API key (16 to 512 characters, no spaces)",
                           reason="bad_key")
        return value.strip()

    # ---- the owner's request -------------------------------------------------------------------------
    def action(self) -> FeatureAction:
        return FeatureAction("sensitive", self.apply, requesters=frozenset(), check=self.check, release=self.release)

    def request(self, p: Principal, change: AISettingsChange, key: str) -> tuple[dict, bool]:
        if not p.is_owner:
            raise ApiError(403, "permission_denied", "Only an owner may change the AI settings")
        if change.provider not in PROVIDERS:
            raise ApiError(422, "conflict", f"Unknown provider {change.provider!r}; choose one of {', '.join(PROVIDERS)}")
        if change.model is not None and not MODEL_RE.fullmatch(change.model):
            raise ApiError(422, "conflict", "That is not a model id")
        now_cfg = self.config()
        value = None
        if change.key == "set":
            if change.sealed is None:
                raise ApiError(422, "conflict", "Send the new key sealed to the box", reason="bad_sealed")
            value = self.open_key(change.provider, change.sealed)
        elif change.sealed is not None:
            raise ApiError(422, "conflict", "A sealed key goes with key=set only")
        has_key = change.key == "set" or (change.key == "keep" and now_cfg.provider == change.provider and now_cfg.key_set)
        if change.chat_enabled and not (has_key and change.model):
            raise ApiError(422, "conflict", "Legacy chat needs a key and a model first", reason="not_ready")
        params = {"provider": change.provider, "model": change.model, "chat_enabled": change.chat_enabled,
                  "key": change.key, "expected_version": change.expected_version}
        if value is not None:
            params["fingerprint"] = self.secrets.key.fingerprint(NAMESPACE, change.provider, value)
            params["key_last4"] = value[-4:]
        ledger_key = "ai:" + sha256(f"{p.id}\0{key}".encode()).hexdigest()
        now = self.gw.clock()
        with self.lock:
            existing = self.gw.actions.repo.get_by_idempotency_key(ledger_key)
            if existing is None and now_cfg.version != change.expected_version:
                raise ApiError(409, "stale_precondition", "The AI settings changed; reload and try again")
            action, created = self.gw.actions.request_feature(p, TYPE, params, idempotency_key=ledger_key,
                                                              expires_at=now + DEFAULT_TTL)
            if action["type"] != TYPE or action["params"] != params or not same_requester(action["requested_by"], p):
                raise ApiError(409, "conflict", "Idempotency-Key was used for a different AI settings request")
            if value is not None and action["state"] == "awaiting_approval" and not self.repo.staged(action["id"]):
                nonce, ciphertext = self.secrets.key.encrypt(value.encode(), self._staged_aad(action["id"], change.provider))
                staged = StagedValue(change.provider, KEY, "set", ciphertext, nonce, self.secrets.key.key_id,
                                     params["fingerprint"])
                self.repo.stage(action["id"], NAMESPACE, [staged], p.id, now)
                self._discard_decided(action["id"])
            return action, created

    @staticmethod
    def _staged_aad(action_id: str, provider: str) -> bytes:
        return "\0".join(("onemind/ai-settings-staged/v1", action_id, provider)).encode()

    def _staged(self, action) -> StagedValue | None:
        rows = self.repo.staged(action.id)
        if len(rows) != 1:
            return None
        row = rows[0]
        expected = (action.params["provider"], KEY, action.params.get("fingerprint"), self.secrets.key.key_id, "set")
        if (row.name, row.key, row.fingerprint, row.key_id, row.op) != expected or not row.ciphertext:
            return None
        return row

    def check(self, action) -> str | None:
        if self.config().version != action.params["expected_version"]:
            return "The AI settings changed; reload and file a fresh request"
        if action.params["key"] == "set" and self._staged(action) is None:
            return "The staged key is unavailable; enter it again"
        return None

    def release(self, action) -> None:
        self._discard_decided(action.id)

    def _discard_decided(self, action_id: str) -> None:
        saved = self.gw.actions.repo.get(action_id)
        if saved is not None and saved.state in TERMINAL:
            self.secrets.discard(action_id)

    def apply(self, action, finish) -> None:
        with self.lock:
            params = action.params
            approved = self.gw.actions.repo.get(action.id)
            approver = approved.decided_by if approved else None
            if not approver or approver.get("kind") != "person" or approver.get("role") != "owner":
                finish(ExecResult("failed", "An owner's approval is needed"))
                return
            if problem := self.check(action):
                finish(ExecResult("failed", problem))
                return
            provider, before = params["provider"], self.config()
            rows = self.repo.current(NAMESPACE)
            writes, clears = [], []
            last4 = before.key_last4 if before.provider == provider else None
            if params["key"] == "set":
                staged = self._staged(action)
                plain = self.secrets.key.decrypt(staged.nonce, staged.ciphertext, self._staged_aad(action.id, provider))
                version = rows[(provider, KEY)].version + 1 if (provider, KEY) in rows else 1
                nonce, ct = self.secrets.key.encrypt(plain, _aad(provider, KEY, version))
                writes.append(NewValue(provider, KEY, ct, nonce, self.secrets.key.key_id, version, "owner",
                                       params["fingerprint"]))
                last4 = params["key_last4"]
            elif params["key"] == "clear":
                clears.append((provider, KEY))
                last4 = None
            if params["key"] != "set" and params["chat_enabled"] and (params["key"] == "clear" or (provider, KEY) not in rows):
                finish(ExecResult("failed", "Legacy chat needs a key"))
                return
            data = {"provider": provider, "model": params["model"], "chat_enabled": params["chat_enabled"],
                    "key_last4": last4}
            version = before.version + 1
            nonce, ct = self.secrets.key.encrypt(json.dumps(data).encode(), _aad(*SETTINGS, version))
            writes.append(NewValue(*SETTINGS, ct, nonce, self.secrets.key.key_id, version, "owner",
                                   self.secrets.key.fingerprint(NAMESPACE, "settings", json.dumps(data, sort_keys=True))))
            self.repo.commit(NAMESPACE, writes, clears, action.id, approver["id"], self.gw.clock())
            self.gw.events.publish_event("ai", "settings.changed",
                                         {"provider": provider, "model": params["model"],
                                          "chat_enabled": params["chat_enabled"], "key": params["key"]},
                                         principal=approver, action_id=action.id)
            finish(ExecResult("succeeded", "AI settings saved"))


class LegacyModel:
    """The model Legacy talks to now: the provider key when chat is on there, else the on-box Ollama model, else
    none. Read on every turn, so an approved change applies to the next question without a restart."""

    def __init__(self, cfg: LegacySettings, store: AIKeyStore | None, transport=None):
        self.cfg, self.store, self.transport = cfg, store, transport
        self.memory: OrderedDict = OrderedDict()  # provider blocks of tool-calling answers (provider.Anthropic)

    def source(self) -> str | None:
        """"provider", "on_box" or None (not set up)."""
        if self.store is not None:
            try:
                if self.store.config().active:
                    return "provider"
            except Exception:  # a broken store never takes chat down when an on-box model exists
                pass
        return "on_box" if self.cfg.model else None

    def ready(self) -> bool:
        return self.source() is not None

    def current(self):
        if self.source() == "provider":
            cfg = self.store.config()
            key = self.store.api_key(cfg.provider)
            if key:
                return client_for(cfg.provider, key, cfg.model or DEFAULT_MODEL[cfg.provider],
                                  transport=self.transport, memory=self.memory)
        if self.cfg.model:
            return Ollama(self.cfg)
        return None

    async def stream(self, messages, tools):
        model = self.current()
        if model is None:
            raise ModelError("Legacy is not set up. Add an AI key in Settings > AI.")
        async with aclosing(model.stream(messages, tools)) as stream:
            async for frame in stream:
                yield frame
