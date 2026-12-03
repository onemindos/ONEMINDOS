# SPDX-License-Identifier: Apache-2.0
"""Generic MQTT/HTTP reference adapter (lane J5): a custom device joins with a small mapping file.

The mapping (TOML) says where the device's JSON status comes from (an MQTT topic, or an HTTP URL the
adapter polls), which keys hold its state, battery, position and health, and, for a device that can
be switched or moved, each actuate command and the message that puts it in its safe state. A device
with commands must name its stop: the mapping is refused otherwise. Commands are sent only after a
person approved them; {name} holes in a template are filled with the JSON value of that argument.

    [source]
    mqtt = "mqtt://broker-address:1883"      # or: http = "http://device-address/status.json"
    interval_s = 5                           # HTTP polling
    username_env = "MQTT_USER"               # optional; secrets come from the environment
    password_env = "MQTT_PASSWORD"

    [[device]]
    id = "pump"
    type = "sensor"
    name = "Garden pump"
    topic = "garden/pump/status"             # MQTT; with HTTP use path = "pumps.0" (optional)
    read = { state = "status", battery = "battery", lat = "gps.lat", lon = "gps.lon", health = "health" }
    states = { on = "working", off = "idle" }

    [[device.command]]
    name = "switch_off"
    title = "Switch off"
    plan = "Switch the garden pump off"
    input = { type = "object", additionalProperties = false, properties = {} }
    send = { topic = "garden/pump/set", payload = '{"on": false}' }   # HTTP: { url, method, body }

    [device.stop]
    send = { topic = "garden/pump/set", payload = '{"on": false}' }

    onemind-adapter-mapped --app-id acme-garden --mapping garden.toml
"""

from __future__ import annotations

import argparse
import json
import os
import re
import threading
import time
import tomllib
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

from . import mqtt_wire
from .runtime import Adapter

TYPES = {"robot", "drone", "vehicle", "sensor", "camera", "radio", "gateway"}
STATES = {"idle", "moving", "working", "charging", "safe", "fault", "offline"}
_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,47}\Z")
_HOLE = re.compile(r"\{([a-z][a-z0-9_]{0,39})\}")
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def dig(doc, path: str | None):
    for key in (path.split(".") if path else []):
        doc = doc[int(key)] if isinstance(doc, list) and key.isdigit() else (doc or {}).get(key)
    return doc


def fill(template: str, args: dict) -> str:
    return _HOLE.sub(lambda m: json.dumps(args[m.group(1)]) if m.group(1) in args else m.group(0), template)


def check_mapping(mapping: dict) -> None:
    src = mapping.get("source", {})
    http = str(src.get("http", "")).startswith(("http://", "https://"))
    if not (str(src.get("mqtt", "")).startswith("mqtt://") or http):
        raise ValueError("source needs mqtt = 'mqtt://host:port' or http = 'http(s)://...'")
    for d in mapping.get("device", []):
        if not _ID.fullmatch(str(d.get("id"))) or d.get("type") not in TYPES or not d.get("name"):
            raise ValueError(f"device {d.get('id')!r}: needs a lowercase id, a name and a type from {sorted(TYPES)}")
        if d.get("command") and "send" not in d.get("stop", {}):
            raise ValueError(f"device {d['id']}: a device with commands must say how it stops ([device.stop] send)")


class MappedAdapter(Adapter):
    def __init__(self, env: dict, app_id: str, port: int, mapping: dict, **kw):
        check_mapping(mapping)
        super().__init__(env, app_id, port, **kw)
        self.src, self.devices = mapping["source"], {d["id"]: d for d in mapping.get("device", [])}
        self.latest: dict[str, dict] = {}
        self.safe: set[str] = set()
        self.mqtt: mqtt_wire.Client | None = None
        self.next_poll = 0.0
        self.creds = {k: env.get(self.src.get(f"{k}_env", ""), "") for k in ("username", "password")}

    # ---- status in ------------------------------------------------------------------------------
    def mqtt_forever(self) -> None:
        url, delay = urlsplit(self.src["mqtt"]), 1.0
        while not self._stop_event.is_set():
            try:
                client_id = f"onemind-{self.app_id}"[:23]
                self.mqtt = mqtt_wire.Client(url.hostname, url.port or 1883, client_id, **self.creds)
                self.mqtt.subscribe(sorted({d["topic"] for d in self.devices.values() if d.get("topic")}))
                delay = 1.0
                self.mqtt.loop(self.on_message, self._stop_event)
            except (OSError, ConnectionError):
                self.mqtt = None
                self._stop_event.wait(delay)
                delay = min(delay * 2, 30.0)

    def on_message(self, topic: str, payload: bytes) -> None:
        try:
            doc = json.loads(payload)
        except ValueError:
            return
        for device_id, d in self.devices.items():
            if d.get("topic") == topic and isinstance(doc, dict):
                self.latest[device_id] = doc

    def poll(self) -> None:
        if "http" not in self.src or time.monotonic() < self.next_poll:
            return
        self.next_poll = time.monotonic() + float(self.src.get("interval_s", 5))
        try:
            with _OPENER.open(self.src["http"], timeout=5) as resp:
                doc = json.loads(resp.read(256 * 1024))
        except (OSError, ValueError):
            self.latest.clear()  # unreachable: devices report offline
            return
        for device_id, d in self.devices.items():
            if isinstance(found := dig(doc, d.get("path")), dict):
                self.latest[device_id] = found

    # ---- the contract side ----------------------------------------------------------------------
    def identity(self) -> dict[str, dict]:
        return {f"{self.app_id}-{i}": {
            "type": d["type"], "name": d["name"], "standard": "mqtt" if "mqtt" in self.src else "http",
            "commands": [{k: c[k] for k in ("name", "title", "plan", "input", "units") if k in c}
                         for c in d.get("command", [])]} for i, d in self.devices.items()}

    def readings(self) -> list[dict]:
        self.poll()
        events = []
        for i, d in self.devices.items():
            dev, doc, read = f"{self.app_id}-{i}", self.latest.get(i), d.get("read", {})
            if doc is None:
                events.append(self.event(dev, "state", value="offline"))
                continue
            raw = dig(doc, read.get("state"))
            state = d.get("states", {}).get(str(raw).lower(), raw)
            state = "safe" if i in self.safe else (state if state in STATES else "working")
            events.append(self.event(dev, "state", value=state))
            if isinstance(b := dig(doc, read.get("battery")), int | float) and 0 <= b <= 100:
                events.append(self.event(dev, "battery", value=b, unit="%"))
            if (h := dig(doc, read.get("health"))) in ("ok", "degraded", "fault"):
                events.append(self.event(dev, "health", value=h))
            lat, lon = dig(doc, read.get("lat")), dig(doc, read.get("lon"))
            if isinstance(lat, int | float) and isinstance(lon, int | float) and (lat, lon) != (0, 0):
                events.append(self.event(dev, "position", position={"lat": lat, "lon": lon}))
        return events

    def send(self, spec: dict, args: dict) -> bool:
        try:
            if "topic" in spec:
                if self.mqtt is None:
                    return False
                self.mqtt.publish(spec["topic"], fill(spec.get("payload", ""), args).encode())
                return True
            req = urllib.request.Request(spec["url"], method=spec.get("method", "POST"),
                                         data=fill(spec.get("body", ""), args).encode(),
                                         headers={"Content-Type": "application/json"})
            with _OPENER.open(req, timeout=5) as resp:
                return 200 <= resp.status < 300
        except (OSError, KeyError):
            return False

    def actuate(self, device_id: str, command: str, args: dict) -> tuple[str, str]:
        d = self.devices[device_id.removeprefix(f"{self.app_id}-")]
        spec = next(c["send"] for c in d.get("command", []) if c["name"] == command)
        self.safe.discard(d["id"])  # an approved command ends the stop for this device
        if self.send(spec, args):
            return "succeeded", "sent to the device"
        return "failed", "the device could not be reached"

    def stop(self) -> list[tuple[str, str]]:
        out = []
        for i, d in self.devices.items():
            ok = "send" not in d.get("stop", {}) or self.send(d["stop"]["send"], {})
            if ok:
                self.safe.add(i)
            out.append((f"{self.app_id}-{i}", "safe" if ok else "fault"))
        return out

    def start(self) -> None:
        super().start()
        if "mqtt" in self.src:
            threading.Thread(target=self.mqtt_forever, daemon=True).start()

    def close(self) -> None:
        super().close()
        if self.mqtt:
            self.mqtt.close()


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="onemind-adapter-mapped", description=__doc__.split("\n\n")[0])
    ap.add_argument("--app-id", required=True)
    ap.add_argument("--port", type=int, default=8090)
    ap.add_argument("--mapping", type=Path, required=True, help="the TOML mapping file")
    args = ap.parse_args(argv)
    adapter = MappedAdapter(dict(os.environ), args.app_id, args.port, tomllib.loads(args.mapping.read_text()))
    adapter.start()
    adapter._stop_event.wait()


if __name__ == "__main__":
    main()
