# SPDX-License-Identifier: Apache-2.0
"""Call a local Whisper worker without giving it access to a Files directory."""

from dataclasses import dataclass
from ipaddress import ip_address
from json import loads
from threading import Lock
from urllib.parse import urlsplit

import httpx

from ...errors import ApiError
from ...sections import config_section

MAX_AUDIO_BYTES = 24 * 1024 * 1024
MAX_TRANSCRIPT = 64000


@config_section("recorder")
@dataclass(frozen=True)
class RecorderSettings:
    whisper_origin: str | None = None

    def validate(self) -> None:
        if self.whisper_origin is None:
            return
        try:
            url = urlsplit(self.whisper_origin)
            if (url.scheme == "http" and ip_address(url.hostname or "").is_loopback and url.port
                    and not (url.username or url.password or url.path or url.query or url.fragment)):
                return
        except ValueError:
            pass
        raise ValueError("Recorder needs a local loopback Whisper origin")


class Transcriber:
    def __init__(self, settings: RecorderSettings, transport: httpx.BaseTransport | None = None):
        self.transport = transport
        self.origin = settings.whisper_origin
        self.slot = Lock()

    def transcript(self, name, audio, prompt=None):
        if self.origin is None:
            raise ApiError(503, "unavailable", "Local transcription is not set up", reason="engine_unavailable")
        if not self.slot.acquire(blocking=False):
            raise ApiError(429, "rate_limited", "The local transcriber is busy", retry_after_s=10)
        try:
            with httpx.Client(trust_env=False, timeout=httpx.Timeout(90, connect=3), transport=self.transport) as client:
                with client.stream("POST", self.origin + "/inference",
                                   data={"response_format": "json", "temperature": "0", "temperature_inc": "0",
                                         **({"prompt": prompt} if prompt else {})},
                                   files={"file": (name, audio, "application/octet-stream")}) as response:
                    response.raise_for_status()
                    chunks = bytearray()
                    for part in response.iter_bytes():
                        chunks.extend(part)
                        if len(chunks) > MAX_TRANSCRIPT * 4:
                            raise ValueError("transcript is too large")
            text = loads(chunks)["text"]
            if not isinstance(text, str) or len(text) > MAX_TRANSCRIPT:
                raise ValueError("invalid transcript")
            return text.strip()
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            raise ApiError(503, "unavailable", "Local transcription could not finish", reason="engine_unavailable") from None
        finally:
            self.slot.release()
