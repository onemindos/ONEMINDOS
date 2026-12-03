# SPDX-License-Identifier: Apache-2.0
"""The opted-in Collabora origin and its WOPI launch discovery."""

from __future__ import annotations

import re
import ssl
from dataclasses import dataclass
from ipaddress import IPv6Address
from pathlib import Path, PurePosixPath
from urllib.parse import urlencode, urlsplit
from xml.etree import ElementTree

import httpx

from ..sections import config_section
from .errors import FilesError

DISCOVERY_PATH = "/hosting/discovery"
MAX_DISCOVERY = 512 * 1024
EDITOR_PATH = re.compile(r"/browser/[A-Za-z0-9_-]+/cool\.html")
HOST = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?")
EXTENSION = re.compile(r"[a-z0-9]{1,16}")


def https_origin(url: str) -> str:
    parsed = urlsplit(url)
    hostname = parsed.hostname or ""
    if (parsed.scheme != "https" or parsed.username is not None or parsed.path not in {"", "/"}
            or parsed.query or parsed.fragment):
        raise ValueError("Office origins must be HTTPS origins without credentials, paths or parameters")
    if ":" in hostname and "%" not in hostname:
        hostname = f"[{IPv6Address(hostname).compressed}]"
    elif not HOST.fullmatch(hostname):
        raise ValueError("Invalid office origin hostname")
    port = parsed.port
    if port == 0:
        raise ValueError("Invalid office origin port")
    return f"https://{hostname}" + (f":{port}" if port not in (None, 443) else "")


@config_section("office")
@dataclass(frozen=True)
class OfficeSettings:
    # Both origins must be intentionally configured. A separate private CA may be supplied for discovery.
    engine_url: str | None = None
    wopi_base_url: str | None = None
    ca_file: Path | None = None

    def validate(self) -> None:
        if self.engine_url is None and self.wopi_base_url is None and self.ca_file is None:
            return
        if not self.engine_url or not self.wopi_base_url:
            raise ValueError("Set both ONEMIND_OFFICE_ENGINE_URL and ONEMIND_OFFICE_WOPI_BASE_URL to enable Documents")
        if https_origin(self.engine_url) == https_origin(self.wopi_base_url):
            raise ValueError("The office engine and WOPI host need separate origins")

    @property
    def origin(self) -> str | None:
        return https_origin(self.engine_url) if self.engine_url else None


def read_discovery(origin: str, ca_file: Path | None) -> str:
    verify = ssl.create_default_context(cafile=str(ca_file)) if ca_file else True
    with httpx.Client(follow_redirects=False, trust_env=False, timeout=4, verify=verify) as client:
        with client.stream("GET", origin + DISCOVERY_PATH) as response:
            response.raise_for_status()
            data = bytearray()
            for part in response.iter_bytes(chunk_size=8192):
                if len(data) + len(part) > MAX_DISCOVERY:
                    raise ValueError("Office discovery is too large")
                data.extend(part)
    return data.decode("utf-8")


class OfficeEditor:
    def __init__(self, settings: OfficeSettings):
        settings.validate()
        self.origin = settings.origin
        self.wopi_base = https_origin(settings.wopi_base_url) if settings.wopi_base_url else None
        self.ca_file = settings.ca_file

    def actions(self) -> dict[tuple[str, str], str]:
        if self.origin is None:
            return {}
        try:
            xml = read_discovery(self.origin, self.ca_file)
            if "<!DOCTYPE" in xml.upper():
                raise ValueError("Office discovery must not contain a DTD")
            document = ElementTree.fromstring(xml)
            actions = {}
            for item in document.findall("net-zone/app/action"):
                extension = item.get("ext", "").lower()
                mode = item.get("name")
                if not EXTENSION.fullmatch(extension) or mode not in {"edit", "view"}:
                    continue
                src = urlsplit(item.get("urlsrc", ""))
                if not src.netloc or not EDITOR_PATH.fullmatch(src.path):
                    continue
                if https_origin(f"{src.scheme}://{src.netloc}") == self.origin:
                    actions[(extension, mode)] = src.path
            if not actions:
                raise ValueError("Office discovery did not return a verified Collabora action")
            return actions
        except (ElementTree.ParseError, OSError, ValueError, httpx.HTTPError):
            raise FilesError(503, "unavailable", "The configured office engine is unavailable",
                             reason="office_engine_unavailable") from None

    def launch(self, path: str, can_write: bool, wopi_src: str) -> tuple[str, bool]:
        if self.origin is None or self.wopi_base is None:
            raise FilesError(503, "unavailable", "The office engine is disabled", reason="office_engine_disabled")
        extension = PurePosixPath(path).suffix.lstrip(".").lower()
        actions = self.actions()
        edit = actions.get((extension, "edit"))
        view = actions.get((extension, "view"))
        target = (edit or view) if can_write else (view or edit)
        if target is None:
            raise FilesError(422, "conflict", "The office engine cannot open this file type", reason="office_format")
        query = urlencode({"WOPISrc": self.wopi_base + wopi_src})
        return f"{self.origin}{target}?{query}", can_write and edit is not None
