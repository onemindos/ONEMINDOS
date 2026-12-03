# SPDX-License-Identifier: Apache-2.0
"""The gateway front door to the private CalDAV/CardDAV service."""

from __future__ import annotations

import asyncio
import re
import stat
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

import httpx
from starlette.requests import ClientDisconnect, Request
from starlette.responses import RedirectResponse, Response, StreamingResponse

from ..guard import SECURITY_HEADERS
from ..netpath import SCOPE_PATH_KEY
from ..sections import config_section
from .webdav import CSP, WebDav, text

PREFIX = "/pim-dav"
DISCOVERY = frozenset({"/.well-known/caldav", "/.well-known/carddav"})
METHODS = ("OPTIONS", "GET", "HEAD", "PROPFIND", "PROPPATCH", "REPORT", "MKCOL", "MKCALENDAR", "PUT", "MOVE", "DELETE")
REQUEST_HEADERS = ("accept", "content-type", "depth", "if-match", "if-none-match", "if-modified-since",
                   "if-unmodified-since", "overwrite")
RESPONSE_HEADERS = ("allow", "content-type", "content-length", "content-encoding", "dav", "etag", "last-modified")
REALM = 'Basic realm="OneMind Calendar and Contacts", charset="UTF-8"'
MAX_BODY = 8 * 1024 * 1024
SECURE_DAV_HEADERS = {k.decode(): v.decode() for k, v in SECURITY_HEADERS} | {
    "content-security-policy": CSP, "cache-control": "no-store",
}


@config_section("pim_dav")
@dataclass(frozen=True)
class PimDavSettings:
    socket: Path = Path("/run/onemind-dav/radicale.sock")

    def available(self) -> bool:
        try:
            return stat.S_ISSOCK(self.socket.stat().st_mode)
        except OSError:
            return False


def _path_in_service(path: str) -> bool:
    return (path.startswith(PREFIX + "/") and "\\" not in path
            and all(part not in {".", "..", ".web"} for part in path.split("/")))


def _destination(value: str, host: str) -> str | None:
    try:
        dest = urlsplit(value)
        if ((dest.scheme, dest.netloc.lower()) not in {("", ""), ("https", host.lower())}
                or dest.query or dest.fragment):
            return None
        path = unquote(dest.path)
        if not _path_in_service(path):
            return None
        return "https://radicale:443" + quote(path, safe="/")
    except ValueError:
        return None


class PimDavMiddleware:
    def __init__(self, app, dav: WebDav, settings: PimDavSettings):
        self.app = app
        self.dav = dav
        self.settings = settings
        self.body_slots = asyncio.Semaphore(4)

    async def __call__(self, scope, receive, send):
        path = scope.get("path", "")
        if scope["type"] != "http" or not (path in DISCOVERY or path == PREFIX or path.startswith(PREFIX + "/")):
            await self.app(scope, receive, send)
            return
        response = await self.handle(Request(scope, receive))
        response.headers.update(SECURE_DAV_HEADERS)
        await response(scope, receive, send)

    async def handle(self, request: Request) -> Response:
        scope, headers = request.scope, request.headers
        if (scope["scheme"] != "https" or scope.get(SCOPE_PATH_KEY) == "tor"
                or not self.dav.reaches(scope, headers) or not self.settings.available()):
            return text(404, "Not Found")
        if request.method not in METHODS:
            return text(405, "Method Not Allowed", {"Allow": ", ".join(METHODS)})
        path = scope["path"]
        if path in DISCOVERY or path == PREFIX:
            return RedirectResponse(PREFIX + "/", status_code=301)
        if not _path_in_service(path):
            return text(404, "Not Found")

        source = (scope.get("client") or ("unknown",))[0]
        if (wait := self.dav.failures.blocked_for(source)) > 0:
            return text(429, "Too many wrong passwords from this address.", {"Retry-After": str(int(wait) + 1)})
        who = self.dav.authenticate(headers, source, pim=True, realm=REALM)
        if isinstance(who, Response):
            return who
        person, password = who
        # This value becomes a WSGI header and a single DAV principal directory name.
        if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,199}", person.id):
            return text(403, "This account name cannot be used for DAV")
        if (wait := self.dav.buckets.take(password.id)) > 0:
            return text(429, "Too many requests.", {"Retry-After": str(int(wait) + 1)})

        # Forward protocol headers only. Never forward browser sessions, Basic credentials or a
        # client-supplied identity, script name, host or connection header.
        upstream = {name: headers[name] for name in REQUEST_HEADERS if name in headers}
        upstream.update({"x-remote-user": person.id, "x-script-name": PREFIX, "x-forwarded-host": "radicale",
                         "x-forwarded-port": "443", "x-forwarded-proto": "https", "accept-encoding": "identity"})
        if request.method == "MOVE":
            dest = _destination(headers.get("destination", ""), headers.get("host", ""))
            if dest is None:
                return text(400, "Destination must be within this calendar and contacts service")
            upstream["destination"] = dest

        try:
            async with self.body_slots:
                body = bytearray()
                async with asyncio.timeout(30):
                    async for chunk in request.stream():
                        if len(body) + len(chunk) > MAX_BODY:
                            return text(413, "DAV request is too large")
                        body.extend(chunk)
                return await self.proxy(request.method, path, upstream, bytes(body))
        except ClientDisconnect:
            return text(400, "Incomplete request")
        except TimeoutError:
            return text(408, "Request body timed out")

    async def proxy(self, method: str, path: str, headers: dict[str, str], body: bytes) -> Response:
        client = httpx.AsyncClient(transport=httpx.AsyncHTTPTransport(uds=str(self.settings.socket)),
                                   timeout=30, trust_env=False)
        try:
            request = client.build_request(method, "http://radicale" + quote(path, safe="/"),
                                           headers=headers, content=body)
            upstream = await client.send(request, stream=True)
        except httpx.HTTPError:
            await client.aclose()
            return text(503, "Calendar and contacts sync is unavailable")
        except asyncio.CancelledError:
            await client.aclose()
            raise
        response_headers = {name: upstream.headers[name] for name in RESPONSE_HEADERS if name in upstream.headers}
        if (location := upstream.headers.get("location")) and _path_in_service(location):
            response_headers["location"] = location

        async def stream():
            try:
                async for chunk in upstream.aiter_raw():
                    yield chunk
            finally:
                await client.aclose()

        return StreamingResponse(stream(), status_code=upstream.status_code, headers=response_headers)
