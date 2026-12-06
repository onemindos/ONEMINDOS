# SPDX-License-Identifier: Apache-2.0
"""Legacy's model through a provider API key (founder, 2026-12-06: "We will use an API key for the model").

The provider layer is swappable: `PROVIDERS` names each one and `client_for` builds its adapter. Every adapter
streams the same frames the on-box Ollama adapter does (model.py), so runtime.py never knows which one runs:

    {"content": "<text>"}                                               a piece of the answer
    {"content": "", "tool_calls": [{"function": {"name", "arguments"}}]}  a tool call (arguments is a dict)

Anthropic is the first provider. Raw HTTPS through httpx, as the Ollama adapter does: no new dependency, the
gateway's own egress rules (trust_env=False: no proxy from the environment), and one fixed origin.

Errors carry a plain sentence (ModelError.plain) for the person: a bad key, no credit, a busy provider, or no
internet. Nothing here logs or returns the key; the key is read from the box secret store per turn (settings.py).
"""

from __future__ import annotations

import json
import re
from collections import OrderedDict
from dataclasses import dataclass

import httpx

from .model import MAX_FRAME, ModelError

ANTHROPIC_ORIGIN = "https://api.anthropic.com"
ANTHROPIC_VERSION = "2026-10-21"
MAX_TOKENS = 8000  # thinking and the answer share it; the runtime cuts the answer at MAX_TEXT characters
MAX_ERROR_BODY = 16 * 1024
MAX_MODELS = 100
MODEL_RE = re.compile(r"^[a-z0-9][a-z0-9.:-]{0,79}$")
OFFLINE = "The box cannot reach the AI provider. Legacy's model needs the internet and a working API key."

PROVIDERS = {"anthropic": "Anthropic"}
DEFAULT_MODEL = {"anthropic": "claude-opus-5-5"}


def plain_error(status: int, kind: str, message: str) -> str:
    """One sentence for the person, from the provider's HTTP status and error type. Never echoes the reply."""
    text = message.lower()
    if status == 401 or kind == "authentication_error":
        return "The AI provider refused the key. Check the key in Settings > AI."
    if status == 402 or kind == "billing_error" or "credit balance" in text:
        return "The AI account has no credit left. Add credit with the provider, then try again."
    if status == 403 or kind == "permission_error":
        return "This key may not use that model. Pick another model in Settings > AI."
    if status == 404 or kind == "not_found_error":
        return "The provider does not offer that model. Pick another model in Settings > AI."
    if status == 429 or kind == "rate_limit_error":
        return "The AI provider is limiting requests right now. Try again in a minute."
    if status >= 500 or kind in ("overloaded_error", "api_error"):
        return "The AI provider is busy. Try again shortly."
    return "The AI provider could not take this request."


def _error_of(raw: bytes) -> tuple[str, str]:
    try:
        err = json.loads(raw).get("error") or {}
        return str(err.get("type") or ""), str(err.get("message") or "")
    except (ValueError, AttributeError):
        return "", ""


@dataclass(frozen=True)
class ModelInfo:
    id: str
    display_name: str


def _signature(calls: list[dict]) -> str:
    return json.dumps([[c["function"]["name"], c["function"]["arguments"]] for c in calls], sort_keys=True)


class Anthropic:
    """The Messages API, streamed. `memory` keeps the provider's own content blocks of an answer that called a tool
    (its thinking blocks and tool-use ids), so the next step of the same turn sends them back unchanged."""

    def __init__(self, api_key: str, model: str, *, transport: httpx.AsyncBaseTransport | None = None,
                 memory: OrderedDict | None = None):
        self._key, self.model, self.transport = api_key, model, transport
        self.memory = memory if memory is not None else OrderedDict()

    def _headers(self) -> dict:
        return {"x-api-key": self._key, "anthropic-version": ANTHROPIC_VERSION, "content-type": "application/json"}

    def _client(self, timeout: float) -> httpx.AsyncClient:
        return httpx.AsyncClient(base_url=ANTHROPIC_ORIGIN, timeout=httpx.Timeout(timeout, connect=5),
                                 trust_env=False, transport=self.transport)

    async def models(self) -> list[ModelInfo]:
        """The models this key may use (GET /v1/models). Raises ModelError with a plain sentence."""
        try:
            async with self._client(15) as http:
                reply = await http.get("/v1/models", params={"limit": MAX_MODELS}, headers=self._headers())
        except httpx.HTTPError as error:
            raise ModelError(OFFLINE) from error
        if reply.status_code != 200:
            raise ModelError(plain_error(reply.status_code, *_error_of(reply.content[:MAX_ERROR_BODY])))
        try:
            rows = reply.json()["data"]
            out = [ModelInfo(str(r["id"]), str(r.get("display_name") or r["id"])[:120]) for r in rows[:MAX_MODELS]]
        except (ValueError, KeyError, TypeError) as error:
            raise ModelError("The AI provider sent a reply the box could not read.") from error
        return [m for m in out if MODEL_RE.fullmatch(m.id)]

    def request(self, messages: list[dict], tools: list[dict]) -> dict:
        """Translate the runtime's messages (Ollama shape) into one Messages API body."""
        system, out, pending = [], [], []

        def add(role: str, blocks: list[dict]) -> None:
            if out and out[-1]["role"] == role:
                out[-1]["content"].extend(blocks)
            else:
                out.append({"role": role, "content": list(blocks)})

        for number, m in enumerate(messages):
            role, content = m.get("role"), m.get("content") or ""
            if role == "system":
                system.append(str(content))
            elif role == "user":
                if content:
                    add("user", [{"type": "text", "text": str(content)}])
            elif role == "assistant":
                calls = m.get("tool_calls") or []
                saved = self.memory.get(_signature(calls)) if calls else None
                if saved is not None:  # the provider's own blocks: thinking and tool ids unchanged
                    add("assistant", saved)
                    pending = [b["id"] for b in saved if b.get("type") == "tool_use"]
                    continue
                blocks = [{"type": "text", "text": str(content)}] if content else []
                pending = []
                for index, call in enumerate(calls):
                    tool_id = f"toolu_onemind_{number}_{index}"
                    pending.append(tool_id)
                    blocks.append({"type": "tool_use", "id": tool_id, "name": call["function"]["name"],
                                   "input": call["function"]["arguments"]})
                if blocks:
                    add("assistant", blocks)
            elif role == "tool":
                if not pending:
                    raise ModelError
                add("user", [{"type": "tool_result", "tool_use_id": pending.pop(0), "content": str(content)}])
        body = {"model": self.model, "max_tokens": MAX_TOKENS, "stream": True, "messages": out}
        if system:
            body["system"] = "\n\n".join(system)
        if tools:
            body["tools"] = [{"name": t["function"]["name"], "description": t["function"].get("description", ""),
                              "input_schema": t["function"]["parameters"]} for t in tools]
        return body

    async def stream(self, messages, tools):
        body = self.request(messages, tools)
        blocks: dict[int, dict] = {}
        try:
            async with self._client(90) as http:
                async with http.stream("POST", "/v1/messages", json=body, headers=self._headers()) as reply:
                    if reply.status_code != 200:
                        raw = bytearray()
                        async for chunk in reply.aiter_bytes():
                            raw.extend(chunk)
                            if len(raw) > MAX_ERROR_BODY:
                                break
                        raise ModelError(plain_error(reply.status_code, *_error_of(bytes(raw))))
                    pending = bytearray()
                    async for chunk in reply.aiter_bytes():
                        pending.extend(chunk)
                        while (offset := pending.find(b"\n")) >= 0:
                            line = bytes(pending[:offset]).strip()
                            del pending[:offset + 1]
                            if not line.startswith(b"data:"):
                                continue
                            if len(line) > MAX_FRAME:
                                raise ModelError
                            for frame in self._event(json.loads(line[5:]), blocks):
                                if frame is None:
                                    return
                                yield frame
                        if len(pending) > MAX_FRAME:
                            raise ModelError
        except httpx.HTTPError as error:
            raise ModelError(OFFLINE) from error
        except ValueError as error:
            raise ModelError("The AI provider sent a reply the box could not read.") from error
        raise ModelError("The AI provider stopped before the answer was finished.")

    def _event(self, event: dict, blocks: dict[int, dict]):
        """Frames for one server-sent event; a None frame means the answer is complete."""
        kind = event.get("type") if isinstance(event, dict) else None
        if kind == "error":
            err = event.get("error") or {}
            raise ModelError(plain_error(0, str(err.get("type") or ""), str(err.get("message") or "")))
        if kind == "content_block_start":
            block = dict(event["content_block"])
            if block.get("type") == "tool_use":
                block["partial"] = ""
            blocks[int(event["index"])] = block
        elif kind == "content_block_delta":
            block, delta = blocks[int(event["index"])], event["delta"]
            dtype = delta.get("type")
            if dtype == "text_delta":
                block["text"] = block.get("text", "") + delta["text"]
                yield {"content": delta["text"]}
            elif dtype == "input_json_delta":
                block["partial"] += delta.get("partial_json", "")
            elif dtype == "thinking_delta":
                block["thinking"] = block.get("thinking", "") + delta.get("thinking", "")
            elif dtype == "signature_delta":
                block["signature"] = delta.get("signature", "")
        elif kind == "content_block_stop":
            block = blocks[int(event["index"])]
            if block.get("type") == "tool_use":
                arguments = json.loads(block.pop("partial") or "{}")
                if not isinstance(arguments, dict):
                    raise ModelError
                block["input"] = arguments
                yield {"content": "", "tool_calls": [{"function": {"name": block["name"], "arguments": arguments}}]}
        elif kind == "message_delta":
            if (event.get("delta") or {}).get("stop_reason") == "refusal":
                raise ModelError("The AI provider declined to answer that.")
        elif kind == "message_stop":
            ordered = [blocks[i] for i in sorted(blocks)]
            calls = [{"function": {"name": b["name"], "arguments": b["input"]}} for b in ordered if b.get("type") == "tool_use"]
            if calls:
                self.memory[_signature(calls)] = [b for b in ordered if b.get("type") != "text" or b.get("text")]
                while len(self.memory) > 32:
                    self.memory.popitem(last=False)
            yield None


def client_for(provider: str, api_key: str, model: str, **kw) -> Anthropic:
    if provider == "anthropic":
        return Anthropic(api_key, model, **kw)
    raise ModelError("That AI provider is not supported yet.")
