# SPDX-License-Identifier: Apache-2.0
"""Local embeddings for semantic re-rank (task I12): Ollama's POST /api/embed on a loopback endpoint.

Off unless ONEMIND_SEARCH_EMBED_MODEL names a model the box's own Ollama has (the offline model kit loads
`onemind/embed-nomic`). The endpoint check is the same as Legacy's: loopback or the in-cluster Ollama
service, plain http, no credentials, no path. Text only goes to that endpoint; nothing leaves the box.
"""

from __future__ import annotations

import json
import math
import re
from urllib.parse import urlsplit

import httpx

LOCAL_HOSTS = frozenset({"127.0.0.1", "::1", "ollama.app-ollama.svc.cluster.local"})
MODEL_RE = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.:/-]{0,127}")
MAX_REPLY = 8 * 1024 * 1024
MAX_DIMS = 4096
MAX_DOC_CHARS = 1500


class EmbedError(Exception):
    """The embedding endpoint is down, slow or answered something unusable."""


def check_embed_settings(url: str, model: str | None) -> None:
    u = urlsplit(url)
    if (u.scheme != "http" or u.hostname not in LOCAL_HOSTS or u.port == 0 or u.username is not None
            or u.path not in {"", "/"} or u.query or u.fragment):
        raise ValueError("Search embeddings need a local Ollama endpoint")
    if model and (not MODEL_RE.fullmatch(model) or "cloud" in model.lower()):
        raise ValueError("Search embeddings need a local Ollama model tag")


def normalize(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in vec))
    if norm == 0:
        raise EmbedError("the embedding model returned a zero vector")
    return [x / norm for x in vec]


def dot(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


class Embedder:
    """Turns texts into unit-length vectors, so the cosine of two texts is the dot product of their vectors."""

    def __init__(self, url: str, model: str, transport: httpx.BaseTransport | None = None):
        check_embed_settings(url, model)
        self.url = url.rstrip("/")
        self.model = model
        self.transport = transport
        # nomic-embed-text wants a task prefix on every text; other models take the text as it is.
        self.query_prefix, self.doc_prefix = ("search_query: ", "search_document: ") if "nomic" in model.lower() else ("", "")

    def query_text(self, q: str) -> str:
        return self.query_prefix + q

    def doc_text(self, title: str, subtitle: str | None, body: str) -> str:
        return self.doc_prefix + "\n".join(p for p in (title, subtitle or "", body) if p)[:MAX_DOC_CHARS]

    def embed(self, texts: list[str]) -> list[list[float]]:
        try:
            with httpx.Client(timeout=httpx.Timeout(30, connect=3), trust_env=False, transport=self.transport) as http:
                with http.stream("POST", self.url + "/api/embed",
                                 json={"model": self.model, "input": texts, "truncate": True, "keep_alive": "5m"}) as reply:
                    reply.raise_for_status()
                    data = bytearray()
                    for part in reply.iter_bytes():
                        data.extend(part)
                        if len(data) > MAX_REPLY:
                            raise EmbedError("the embedding reply is too large")
            vectors = json.loads(data)["embeddings"]
            if (not isinstance(vectors, list) or len(vectors) != len(texts)
                    or any(not isinstance(v, list) or not 0 < len(v) <= MAX_DIMS or len(v) != len(vectors[0])
                           or not all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in v) for v in vectors)):
                raise EmbedError("the embedding reply has the wrong shape")
            return [normalize([float(x) for x in v]) for v in vectors]
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
            raise EmbedError(f"embedding failed: {exc.__class__.__name__}") from None
