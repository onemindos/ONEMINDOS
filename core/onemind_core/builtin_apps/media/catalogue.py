# SPDX-License-Identifier: Apache-2.0
"""Bounded read-only adapters to installed Media, News and Library Market apps."""

from dataclasses import dataclass
from html.parser import HTMLParser
import json
from pathlib import Path
from typing import Literal
from xml.etree import ElementTree

import httpx
from pydantic import BaseModel, Field

from ...proxy import KubectlServiceResolver
from ...sections import config_section

CatalogKind = Literal["media", "news", "library"]
ENGINES = {"media": "jellyfin", "news": "freshrss", "library": "calibre-web"}
LIMIT = 24
MAX_BYTES = 512 * 1024


@config_section("native_library")
@dataclass(frozen=True)
class LibrarySettings:
    jellyfin_credential_file: Path | None = None
    freshrss_credential_file: Path | None = None
    calibre_web_credential_file: Path | None = None


class CatalogueEntry(BaseModel):
    id: str
    title: str
    detail: str | None = None


class CatalogueView(BaseModel):
    engine: str
    state: Literal["blocked", "not_installed", "not_set_up", "unavailable", "ready"]
    items: list[CatalogueEntry] = Field(default_factory=list)


def _text(raw, cap=250):
    return raw.strip()[:cap] if isinstance(raw, str) else None


class _Plain(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def _summary(raw):
    parser = _Plain()
    if isinstance(raw, str):
        parser.feed(raw[:8000])
        return " ".join(" ".join(parser.parts).split())[:500]
    return None


def _media(raw):
    for item in json.loads(raw)["Items"][:LIMIT]:
        id, title = _text(item.get("Id")), _text(item.get("Name"))
        if id and title:
            yield CatalogueEntry(id=id, title=title, detail=_text(item.get("Type")))


def _news(raw):
    for item in json.loads(raw)["items"][:LIMIT]:
        id, title = _text(item.get("id")), _text(item.get("title"))
        if id and title:
            yield CatalogueEntry(id=id, title=title, detail=_summary((item.get("summary") or {}).get("content")))


def _books(raw):
    if b"<!DOCTYPE" in raw.upper():
        raise ValueError("OPDS may not declare a document type")
    ns = {"atom": "http://www.w3.org/2005/Atom"}
    feed = ElementTree.fromstring(raw)
    for item in feed.findall("atom:entry", ns)[:LIMIT]:
        id, title = _text(item.findtext("atom:id", namespaces=ns)), _text(item.findtext("atom:title", namespaces=ns))
        if id and title:
            yield CatalogueEntry(id=id, title=title, detail=_text(item.findtext("atom:author/atom:name", namespaces=ns)))


DATABASES = {
    "media": ("/Items", {"Recursive": "true", "Limit": LIMIT, "IncludeItemTypes": "Movie,Series,MusicAlbum,Audio",
                         "SortBy": "DateCreated", "SortOrder": "Descending"}, _media),
    "news": ("/api/greader.php/reader/api/0/stream/contents/reading-list", {"n": LIMIT, "output": "json"}, _news),
    "library": ("/opds/new", {}, _books),
}


class Catalogue:
    def __init__(self, gw, transport=None, resolve=None):
        self.gw = gw
        self.settings = gw.settings.section(LibrarySettings)
        self.transport = transport
        self.resolve = resolve or KubectlServiceResolver(gw.settings.kubectl)

    def status(self, kind):
        engine = ENGINES[kind]
        slot = self.gw.catalog.get(engine)
        if not slot or engine in self.gw.disabled_apps():
            return CatalogueView(engine=engine, state="not_installed")
        if slot.manifest.get("metadata", {}).get("tier") == "blocked":
            return CatalogueView(engine=engine, state="blocked")
        state = self.gw.repo.get_app_state(engine)
        if not state or state.status != "installed":
            return CatalogueView(engine=engine, state="not_installed")
        path = getattr(self.settings, engine.replace("-", "_") + "_credential_file")
        if not path:
            return CatalogueView(engine=engine, state="not_set_up")
        return CatalogueView(engine=engine, state="ready")

    def read(self, kind):
        result = self.status(kind)
        if result.state != "ready":
            return result
        engine = result.engine
        slot = self.gw.catalog.get(engine)
        port = (slot.manifest.get("spec") or {}).get("web", {}).get("port")
        file = getattr(self.settings, engine.replace("-", "_") + "_credential_file")
        route, params, parse = DATABASES[kind]
        try:
            if not isinstance(port, int) or not (host := self.resolve(f"app-{engine}", port)):
                return CatalogueView(engine=engine, state="unavailable")
            with file.open(encoding="utf-8") as secret:
                raw_credential = secret.read(513)
                credential = raw_credential.strip()
            if len(raw_credential) > 512 or not credential or not credential.isascii() or any(ord(c) < 32 for c in credential):
                return CatalogueView(engine=engine, state="not_set_up")
            headers, auth = {}, None
            if kind == "media":
                headers["X-Emby-Token"] = credential
            elif kind == "news":
                headers["Authorization"] = "GoogleLogin auth=" + credential
            else:
                user, sep, password = credential.partition(":")
                if not sep or not user or not password:
                    return CatalogueView(engine=engine, state="not_set_up")
                auth = httpx.BasicAuth(user, password)
            with httpx.Client(transport=self.transport, timeout=3.0, trust_env=False, follow_redirects=False, auth=auth) as client:
                url = httpx.URL(scheme="http", host=host, port=port, path=route)
                with client.stream("GET", url, params=params, headers=headers) as response:
                    if response.status_code in (401, 403):
                        return CatalogueView(engine=engine, state="not_set_up")
                    response.raise_for_status()
                    body = bytearray()
                    for chunk in response.iter_bytes(chunk_size=8192):
                        body.extend(chunk)
                        if len(body) > MAX_BYTES:
                            raise ValueError("catalogue response too large")
                items = list(parse(bytes(body)))
        except FileNotFoundError:
            return CatalogueView(engine=engine, state="not_set_up")
        except (OSError, httpx.HTTPError, ValueError, ElementTree.ParseError, KeyError, TypeError, AttributeError):
            return CatalogueView(engine=engine, state="unavailable")
        return CatalogueView(engine=engine, state="ready", items=items)
