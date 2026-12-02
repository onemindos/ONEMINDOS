# SPDX-License-Identifier: Apache-2.0
"""ONVIF/RTSP camera reference adapter (lane J5): most IP cameras, feeding the Cameras app.

For each camera in a small TOML file it asks the camera's ONVIF device service (SOAP over HTTP,
WS-Security UsernameToken digest) for its maker and model (GetDeviceInformation), its media service
(GetCapabilities), its first profile (GetProfiles) and that profile's RTSP address (GetStreamUri).
It reports identity, health, state and a video reference `{"source": <camera id>}`, never a URL or
a password. With --frigate-config it writes the Frigate camera block the Cameras app runs, with the
credentials left as {FRIGATE_<ID>_USER} and {FRIGATE_<ID>_PASSWORD}, which Frigate fills from its
own environment. Fixed cameras do not move: there are no actuate commands, and Stop is always safe.

    [[camera]]
    id = "front-door"
    name = "Front door"
    onvif = "http://camera-address"
    username = "viewer"
    password_env = "FRONT_DOOR_PASSWORD"   # the password itself never sits in the file
    lat = 40.7128                           # optional fixed position for OneMap
    lon = -74.0060

    onemind-adapter-camera --app-id onemind-cameras --config cameras.toml --frigate-config frigate-cameras.yml
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import secrets
import time
import tomllib
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit
from xml.sax.saxutils import escape

from .runtime import Adapter

_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,47}\Z")
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
REFRESH_S = 30.0
NS = {"tds": "http://www.onvif.org/ver10/device/wsdl", "trt": "http://www.onvif.org/ver10/media/wsdl"}


def _text(xml: str, tag: str) -> str | None:
    m = re.search(rf"<(?:\w+:)?{tag}\b[^>]*>([^<]*)</(?:\w+:)?{tag}>", xml)
    return m.group(1).strip() if m else None


class Camera:
    def __init__(self, entry: dict, env: dict):
        self.id, self.name = entry["id"], entry.get("name", entry["id"])
        if not _ID.fullmatch(self.id) or not str(entry.get("onvif", "")).startswith(("http://", "https://")):
            raise ValueError(f"camera {self.id!r}: give a lowercase id and an http(s) ONVIF address")
        self.onvif, self.username = entry["onvif"].rstrip("/"), entry.get("username", "")
        self.password = env.get(entry.get("password_env", ""), "")
        self.position = ({"lat": float(entry["lat"]), "lon": float(entry["lon"])} if "lat" in entry else None)
        self.info: dict = {}
        self.stream: str | None = None
        self.health, self.next_refresh = "fault", 0.0

    def soap(self, url: str, ns: str, body: str) -> str:
        nonce, created = secrets.token_bytes(16), datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        digest = base64.b64encode(hashlib.sha1(nonce + created.encode() + self.password.encode()).digest()).decode()
        security = (
            '<wsse:Security xmlns:wsse="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-secext-1.0.xsd"'
            ' xmlns:wsu="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-utility-1.0.xsd">'
            f"<wsse:UsernameToken><wsse:Username>{escape(self.username)}</wsse:Username>"
            '<wsse:Password Type="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-username-token-profile-1.0'
            f'#PasswordDigest">{digest}</wsse:Password><wsse:Nonce>{base64.b64encode(nonce).decode()}</wsse:Nonce>'
            f"<wsu:Created>{created}</wsu:Created></wsse:UsernameToken></wsse:Security>") if self.username else ""
        envelope = ('<?xml version="1.0" encoding="UTF-8"?><s:Envelope xmlns:s="http://www.w3.org/2003/05/soap-envelope"'
                    f' xmlns:x="{ns}"><s:Header>{security}</s:Header><s:Body>{body}</s:Body></s:Envelope>')
        req = urllib.request.Request(url, data=envelope.encode(), method="POST",
                                     headers={"Content-Type": "application/soap+xml; charset=utf-8"})
        with _OPENER.open(req, timeout=5) as resp:
            return resp.read(256 * 1024).decode("utf-8", "replace")

    def refresh(self) -> None:
        """One ONVIF round every REFRESH_S; health ok only when every call answered."""
        if time.monotonic() < self.next_refresh:
            return
        self.next_refresh = time.monotonic() + REFRESH_S
        try:
            device = f"{self.onvif}/onvif/device_service"
            info = self.soap(device, NS["tds"], "<x:GetDeviceInformation/>")
            self.info = {k: _text(info, k) for k in ("Manufacturer", "Model")}
            caps = self.soap(device, NS["tds"],
                             "<x:GetCapabilities><x:Category>Media</x:Category></x:GetCapabilities>")
            media = _text(caps.split("Media", 1)[-1], "XAddr") or f"{self.onvif}/onvif/media_service"
            profile = re.search(r'Profiles[^>]*token="([^"]+)"', self.soap(media, NS["trt"], "<x:GetProfiles/>"))
            uri = self.soap(media, NS["trt"], (
                '<x:GetStreamUri><x:StreamSetup><Stream xmlns="http://www.onvif.org/ver10/schema">RTP-Unicast</Stream>'
                '<Transport xmlns="http://www.onvif.org/ver10/schema"><Protocol>RTSP</Protocol></Transport>'
                "</x:StreamSetup><x:ProfileToken>" + (profile.group(1) if profile else "")
                + "</x:ProfileToken></x:GetStreamUri>"))
            self.stream = _text(uri, "Uri")
            self.health = "ok" if self.stream and self.stream.startswith("rtsp://") else "degraded"
        except (OSError, ValueError):
            self.health = "fault"

    def frigate_input(self) -> str | None:
        """The RTSP address with credentials as Frigate environment placeholders, never the secret."""
        if not self.stream:
            return None
        parts = urlsplit(self.stream)
        key = self.id.upper().replace("-", "_")
        netloc = f"{{FRIGATE_{key}_USER}}:{{FRIGATE_{key}_PASSWORD}}@{parts.hostname}" + (
            f":{parts.port}" if parts.port else "")
        return urlunsplit((parts.scheme, netloc, parts.path, parts.query, ""))


class CameraAdapter(Adapter):
    def __init__(self, env: dict, app_id: str, port: int, cameras: list[dict], frigate_config: Path | None = None,
                 **kw):
        super().__init__(env, app_id, port, **kw)
        self.cameras = [Camera(c, env) for c in cameras]
        self.frigate_config, self.stopped = frigate_config, False

    def identity(self) -> dict[str, dict]:
        return {f"{self.app_id}-{c.id}": {
            "type": "camera", "name": c.name, "standard": "onvif", "capabilities": ["video"], "commands": [],
            **{k: v for k, v in (("vendor", c.info.get("Manufacturer")), ("model", c.info.get("Model"))) if v}}
            for c in self.cameras}

    def readings(self) -> list[dict]:
        events = []
        for c in self.cameras:
            c.refresh()
            d = f"{self.app_id}-{c.id}"
            state = "safe" if self.stopped else ("working" if c.health == "ok" else "offline")
            events += [self.event(d, "health", value=c.health), self.event(d, "state", value=state)]
            if c.stream:
                events.append(self.event(d, "video", value={"source": c.id}))
            if c.position:
                events.append(self.event(d, "position", position=c.position))
        self.write_frigate()
        return events

    def write_frigate(self) -> None:
        if self.frigate_config is None:
            return
        cams = {c.id: {"ffmpeg": {"inputs": [{"path": c.frigate_input(), "roles": ["detect", "record"]}]}}
                for c in self.cameras if c.frigate_input()}
        tmp = self.frigate_config.with_suffix(".tmp")
        tmp.write_text(json.dumps({"cameras": cams}, indent=2) + "\n")  # JSON is valid YAML for Frigate
        tmp.replace(self.frigate_config)

    def actuate(self, device_id: str, command: str, args: dict) -> tuple[str, str]:
        return "refused", "fixed cameras take no actuate commands"

    def stop(self) -> list[tuple[str, str]]:
        self.stopped = True  # nothing moves; reported safe from now on
        return [(f"{self.app_id}-{c.id}", "safe") for c in self.cameras]


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="onemind-adapter-camera", description=__doc__.split("\n\n")[0])
    ap.add_argument("--app-id", required=True)
    ap.add_argument("--port", type=int, default=8090)
    ap.add_argument("--config", type=Path, required=True, help="TOML file with [[camera]] entries")
    ap.add_argument("--frigate-config", type=Path, help="write the Frigate cameras block here")
    args = ap.parse_args(argv)
    cameras = tomllib.loads(args.config.read_text()).get("camera", [])
    adapter = CameraAdapter(dict(os.environ), args.app_id, args.port, cameras, args.frigate_config)
    adapter.start()
    adapter._stop_event.wait()


if __name__ == "__main__":
    main()
