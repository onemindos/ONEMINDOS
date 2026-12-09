# SPDX-License-Identifier: Apache-2.0
"""Bounded Ollama chat adapter. OneMind supplies the only callable tools."""

import json
import re
from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx

from ..sections import config_section

MAX_TEXT = 8192
MAX_FRAME = 128 * 1024
MAX_TOOL_CALLS = 4


@config_section("legacy")
@dataclass(frozen=True)
class LegacySettings:
    model: str | None = None
    ollama_url: str = "http://127.0.0.1:11434"
    num_ctx: int = 8192             # ONEMIND_LEGACY_NUM_CTX: Ollama's own default is smaller and varies by build
    keep_alive: str = "5m"          # ONEMIND_LEGACY_KEEP_ALIVE: how long an idle model stays in RAM
    num_thread: int | None = None   # ONEMIND_LEGACY_NUM_THREAD: set to the physical cores (not hyper-threads)
    # The box's voice for read-aloud (the image sets "espeak-ng"). Unset means the box says it has no voice.
    speech_engine: str | None = None

    def validate(self) -> None:
        url = urlsplit(self.ollama_url)
        port = url.port
        if port == 0 or (url.scheme != "http" or url.hostname not in {"127.0.0.1", "::1", "ollama.app-ollama.svc.cluster.local"}
                or url.username is not None or url.path not in {"", "/"} or url.query or url.fragment):
            raise ValueError("Legacy needs a local Ollama endpoint")
        if self.speech_engine and self.speech_engine != "espeak-ng" and not self.speech_engine.startswith("/"):
            raise ValueError("Legacy speaks with espeak-ng or an absolute path to a speech engine")
        if self.model and (not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.:/-]{0,127}", self.model)
                           or "cloud" in self.model.lower()):
            raise ValueError("Legacy needs a local Ollama model tag")
        if not 512 <= self.num_ctx <= 131072:
            raise ValueError("Legacy num_ctx must be between 512 and 131072")
        if not re.fullmatch(r"-1|0|[1-9][0-9]{0,5}[smh]", self.keep_alive):
            raise ValueError("Legacy keep_alive must look like 5m, 30s, 1h, 0 or -1")
        if self.num_thread is not None and not 1 <= self.num_thread <= 256:
            raise ValueError("Legacy num_thread must be between 1 and 256")


class ModelError(Exception):
    """The model could not answer. A first argument, when given, is one plain sentence for the person."""

    @property
    def plain(self) -> str | None:
        return self.args[0] if self.args and isinstance(self.args[0], str) else None


class Ollama:
    def __init__(self, settings: LegacySettings):
        self.settings = settings

    async def stream(self, messages, tools):
        options = {"num_predict": 512, "num_ctx": self.settings.num_ctx}
        if self.settings.num_thread:
            options["num_thread"] = self.settings.num_thread
        body = {"model": self.settings.model, "messages": messages, "tools": tools,
                "stream": True, "keep_alive": self.settings.keep_alive, "options": options}
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(60, connect=3), trust_env=False) as http:
                async with http.stream("POST", self.settings.ollama_url.rstrip("/") + "/api/chat", json=body) as reply:
                    reply.raise_for_status()
                    pending = bytearray()
                    async for chunk in reply.aiter_bytes():
                        pending.extend(chunk)
                        while (offset := pending.find(b"\n")) >= 0:
                            line = bytes(pending[:offset])
                            del pending[:offset + 1]
                            if not line.strip():
                                continue
                            if len(line) > MAX_FRAME:
                                raise ModelError
                            frame = json.loads(line)
                            if not isinstance(frame, dict) or frame.get("error") or not isinstance(frame.get("message"), dict):
                                raise ModelError
                            yield frame["message"]
                            if frame.get("done") is True:
                                return
                        if len(pending) > MAX_FRAME:
                            raise ModelError
        except (httpx.HTTPError, ValueError) as error:
            raise ModelError from error
        raise ModelError
