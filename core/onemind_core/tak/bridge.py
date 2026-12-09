# SPDX-License-Identifier: Apache-2.0
"""The TAK Server link (D-032, docs/architecture/TAK-NATIVE-COT-BRIDGE.md §5 and phases P1-P3 for a server link).

One TLS connection from this box to a TAK Server's streaming port (8089 by default), with a client certificate
(enroll.py). While it is on:

- OUT: every `interval_s` seconds the positions the owner picked are sent as CoT: the box itself (from its GNSS
  receiver, gps.py) and assets by `<asset_class>.<asset_id>` from the map's asset feed (gw.assets, the asset-state
  bucket that /v1/events serves). Only things go out. Classes that stand for people (person, phone, family ...) and
  anything that came from TAK are refused when the owner asks and again at every send. A value older than its two
  minutes of validity is not sent.
- IN: CoT from the TAK Server is decoded with the hostile-input rules of cot.py. Atoms and map points become `tak`
  assets on the OneMind map (`onemind.asset.tak.<id>.position`, the class the phone's TAK layer already draws) and
  are listed at GET /v1/tak/markers until they go stale. Tasking (t-*), chat (b-t-f) and control messages are
  counted and dropped: nothing from TAK makes OneMind act (D-027); turning tasking into approval cards is phase P5.

Every outbound connection waits for the owner: turning the link on (`tak.bridge.connect`, risk actuate, owners
only, never an agent, never a standing approval) and asking a TAK Server to sign a certificate (`tak.cert.enroll`).
Switching the link off is immediate, because it only takes sharing away. An approved link comes back on by itself
after a gateway restart, like SSH, until the owner switches it off.

Why the gateway and not onemindd: a server link is one outbound TCP connection, so the host-network reason for
putting LAN multicast in onemindd (§4) does not apply, and everything the link needs (the asset feed, the box CA,
the approval queue, the audit log, the only publisher of asset subjects under D-029) is already here. LAN multicast
stays with internal/cot in onemindd (P1, not built yet).
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import re
import secrets
import socket
import threading
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from .. import gps
from ..actions import FeatureAction
from ..errors import ApiError
from ..executors import ExecResult
from ..ledger import Base, iso, utc
from ..store import FeatureSchema, SqlRepository
from . import cot, enroll

log = logging.getLogger("onemind.tak")
SCHEMA = FeatureSchema("tak")  # version 1 = the shape below

CONNECT, ENROLL = "tak.bridge.connect", "tak.cert.enroll"
ASSET_CLASS = "tak"                 # inbound markers: the class the phone's TAK layer draws (mobile/src/lib/mapLayers.ts)
ASSET_KV_BUCKET = "asset-state"
DEFAULT_PORT, ENROLL_PORT = 8089, 8446
MAX_SHARE = 200
MAX_MARKERS = 5000
CONNECT_TIMEOUT_S = 10.0
BACKOFF_MAX_S = 60.0
# Asset classes that stand for a person or a person's own device: never sent, whatever the owner lists.
PEOPLE_CLASSES = frozenset({"person", "people", "family", "member", "user", "phone", "find", "contact", "child", "teen"})
KIND_FOR_CLASS = {"camera": "camera", "sensor": "sensor"}
HOST_RE = re.compile(r"^(?=.{1,253}$)[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?(\.[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*$")
IPV6_RE = re.compile(r"^[0-9A-Fa-f:.]{2,45}$")
SHARE_RE = re.compile(r"^([a-z0-9][a-z0-9_-]{0,63})\.([A-Za-z0-9][A-Za-z0-9_-]{0,127})$")
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$")
CALLSIGN_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _.-]{0,39}$")


class TakBridgeRow(Base):
    """One row, id "box": the link the owner approved, and whether it is on."""

    __tablename__ = "tak_bridge"
    id: Mapped[str] = mapped_column(String(8), primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean)
    config: Mapped[dict] = mapped_column(JSON)
    updated_by: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class TakBridgeRepository(SqlRepository):
    def get(self) -> dict | None:
        with self.db.session() as s:
            r = s.get(TakBridgeRow, "box")
            if r is None:
                return None
            return {"enabled": r.enabled, "config": dict(r.config or {}), "updated_by": r.updated_by,
                    "updated_at": utc(r.updated_at)}

    def put(self, enabled: bool, config: dict, *, by: dict | None, now: datetime) -> None:
        row = {"enabled": enabled, "config": config, "updated_by": by, "updated_at": now}
        with self.db.session.begin() as s:
            s.execute(self.db.insert()(TakBridgeRow).values(id="box", **row)
                      .on_conflict_do_update(index_elements=[TakBridgeRow.id], set_=row))


def asset_id(uid: str) -> str:
    """A TAK uid as an asset id: as it is when it fits the subject token rules, else a stable hash."""
    return uid if ID_RE.fullmatch(uid) else "u" + hashlib.sha256(uid.encode()).hexdigest()[:40]


def check_host(host: str) -> str:
    host = host.strip()
    if HOST_RE.fullmatch(host) or (":" in host and IPV6_RE.fullmatch(host)):
        return host
    raise ApiError(422, "conflict", "host must be a host name or an IP address", reason="bad_host")


def check_share(refs: list[str]) -> list[str]:
    """`<asset_class>.<asset_id>` refs the owner picked; people and TAK's own markers are refused."""
    if len(refs) > MAX_SHARE:
        raise ApiError(422, "conflict", f"share at most {MAX_SHARE} assets", reason="too_many")
    out = []
    for ref in refs:
        m = SHARE_RE.fullmatch(ref)
        if m is None:
            raise ApiError(422, "conflict", f"{ref[:80]!r} is not <asset_class>.<asset_id>", reason="bad_share")
        cls = m.group(1)
        if cls in PEOPLE_CLASSES:
            raise ApiError(422, "policy_refused", f"{ref}: a person's location is not sent to TAK in this version",
                           reason="person_not_shareable")
        if re.match(r"^tak([._-]|$)", cls):
            raise ApiError(422, "policy_refused", f"{ref}: markers that came from TAK are never sent back",
                           reason="echo_not_shareable")
        if ref not in out:
            out.append(ref)
    return out


@dataclass
class Status:
    state: str = "off"            # off | connecting | connected | retrying
    connected_since: datetime | None = None
    last_error: str | None = None
    last_sent_at: datetime | None = None
    last_received_at: datetime | None = None
    sent: int = 0
    received: int = 0
    refused: int = 0
    tasking_ignored: int = 0
    other_ignored: int = 0

    def to_json(self, oversize: int) -> dict:
        return {"state": self.state, "connected_since": iso(self.connected_since) if self.connected_since else None,
                "last_error": self.last_error,
                "last_sent_at": iso(self.last_sent_at) if self.last_sent_at else None,
                "last_received_at": iso(self.last_received_at) if self.last_received_at else None,
                "counters": {"sent": self.sent, "received": self.received, "refused": self.refused,
                             "tasking_ignored": self.tasking_ignored, "other_ignored": self.other_ignored,
                             "oversize": oversize}}


class Link(threading.Thread):
    """The connection loop: connect, send on the interval, read and hand on what arrives; retry with backoff."""

    def __init__(self, bridge: TakBridge, config: dict, ctx):
        super().__init__(name="tak-link", daemon=True)
        self.bridge, self.config, self.ctx = bridge, config, ctx
        self.stopping = threading.Event()
        self.framer = cot.Framer()
        self._sock: socket.socket | None = None

    def stop(self) -> None:
        self.stopping.set()
        sock = self._sock
        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def run(self) -> None:
        backoff = 2.0
        while not self.stopping.is_set():
            try:
                self._session()
                backoff = 2.0
            except Exception as e:  # noqa: BLE001 - the loop keeps trying until the owner switches it off
                if self.stopping.is_set():
                    break
                self.bridge._set_for(self, state="retrying", connected_since=None, last_error=_short(e))
                log.info("TAK link: %s; retrying in %.0f s", _short(e), backoff)
            if self.stopping.wait(backoff):
                break
            backoff = min(backoff * 2, BACKOFF_MAX_S)
        self.bridge._set_for(self, state="off", connected_since=None)

    def _session(self) -> None:
        host, port = self.config["host"], int(self.config["port"])
        self.bridge._set_for(self, state="connecting")
        self.framer.buf = b""  # nothing half-read from an earlier connection
        raw = socket.create_connection((host, port), timeout=CONNECT_TIMEOUT_S)
        try:
            sock = self.ctx.wrap_socket(raw, server_hostname=host)
        except BaseException:
            raw.close()
            raise
        self._sock = sock
        try:
            sock.settimeout(1.0)
            self.bridge._set_for(self, state="connected", connected_since=self.bridge.clock(), last_error=None)
            next_send = 0.0
            while not self.stopping.is_set():
                if time.monotonic() >= next_send:
                    for data in self.bridge.outbound(self.config):
                        sock.sendall(data)
                        self.bridge._count_sent()
                    next_send = time.monotonic() + int(self.config["interval_s"])
                try:
                    chunk = sock.recv(65536)
                except TimeoutError:
                    continue
                if not chunk:
                    raise ConnectionError("the TAK Server closed the connection")
                for msg in self.framer.feed(chunk):
                    self.bridge.inbound(msg)
        finally:
            self._sock = None
            try:
                sock.close()
            except OSError:
                pass


def _short(e: BaseException) -> str:
    text = str(e) or type(e).__name__
    return f"{type(e).__name__}: {text}"[:200]


class TakBridge:
    def __init__(self, gw, store: enroll.CertStore, box: str, box_ca, *, gpsd_addr: str = "127.0.0.1:2947"):
        self.gw = gw
        self.store = store
        self.box = box
        self.box_ca = box_ca
        self.gpsd_addr = gpsd_addr
        self.repo = TakBridgeRepository(gw.db)
        self.clock = gw.clock
        self.status = Status()
        self._lock = threading.Lock()
        self._link: Link | None = None
        self._markers: dict[str, cot.Marker] = {}
        self._held: dict[str, str] = {}   # enrollment passwords by hold ref, in memory only, until the action ends
        self._box_fix: tuple[float, dict | None] = (0.0, None)

    # ---- state -----------------------------------------------------------------------------------------------------
    def _set(self, **changes: Any) -> None:
        with self._lock:
            for k, v in changes.items():
                setattr(self.status, k, v)

    def _set_for(self, link: Link, **changes: Any) -> None:
        """A link's own state change, dropped once a newer link replaced it (a slow old loop never overwrites it)."""
        with self._lock:
            if self._link is not link:
                return
            for k, v in changes.items():
                setattr(self.status, k, v)

    def _count_sent(self) -> None:
        with self._lock:
            self.status.sent += 1
            self.status.last_sent_at = self.clock()

    def view(self) -> dict:
        saved = self.repo.get()
        cfg = (saved or {}).get("config") or {}
        cert = self.store.load()
        with self._lock:
            status = self.status.to_json(self._link.framer.oversize if self._link else 0)
            markers = sum(1 for m in self._markers.values() if not m.stale <= self.clock())
        server = None
        if cfg.get("host"):
            server = {"host": cfg["host"], "port": cfg["port"], "verify_hostname": cfg.get("verify_hostname", True),
                      "ca": cfg.get("server_ca", [])}
        return {"enabled": bool(saved and saved["enabled"]), **status, "markers": markers, "server": server,
                "share": cfg.get("share", []), "share_box": bool(cfg.get("share_box")), "callsign": cfg.get("callsign"),
                "interval_s": cfg.get("interval_s"), "client_cert": cert.to_json() if cert else None,
                "updated_by": (saved or {}).get("updated_by"),
                "updated_at": iso(saved["updated_at"]) if saved and saved.get("updated_at") else None}

    def markers(self) -> list[dict]:
        now = self.clock()
        with self._lock:
            for uid in [u for u, m in self._markers.items() if m.stale <= now]:
                del self._markers[uid]
            rows = sorted(self._markers.values(), key=lambda m: m.time, reverse=True)
        return [{**m.to_json(), "asset": f"{ASSET_CLASS}.{asset_id(m.uid)}"} for m in rows]

    # ---- OUT -------------------------------------------------------------------------------------------------------
    def _box_position(self) -> dict | None:
        at, fix = self._box_fix
        if time.monotonic() - at < 5 and fix is not None:
            return fix
        try:
            fix = gps.summarise(asyncio.run(gps.read(self.gpsd_addr)))
        except Exception:  # noqa: BLE001 - no receiver is a normal answer
            fix = None
        self._box_fix = (time.monotonic(), fix)
        return fix

    def positions(self, config: dict) -> list[cot.Position]:
        """What goes out now: the owner's picks that have a current position. Checked again at every send."""
        now = self.clock()
        out: list[cot.Position] = []
        if config.get("share_box"):
            fix = self._box_position()
            if fix and fix.get("fix") in ("2d", "3d") and fix.get("latitude") is not None:
                out.append(cot.Position("hub", self.box, config.get("callsign") or self.box, fix["latitude"],
                                        fix["longitude"], now, hae=fix.get("altitude_m"), accuracy=fix.get("accuracy_m"),
                                        course=fix.get("track_deg"), speed=fix.get("speed_mps")))
        wanted = {}
        for ref in config.get("share", []):
            m = SHARE_RE.fullmatch(ref)
            if m and m.group(1) not in PEOPLE_CLASSES and not re.match(r"^tak([._-]|$)", m.group(1)):
                wanted[(m.group(1), m.group(2))] = ref
        assets = getattr(self.gw, "assets", None)
        if not wanted or assets is None:
            return out
        newest: dict[tuple[str, str], Any] = {}
        for v in assets.snapshot():
            k = (v.asset_class, v.asset_id)
            if k in wanted and "position" in v.datapoint and (k not in newest or v.revision > newest[k].revision):
                newest[k] = v
        for (cls, aid), v in newest.items():
            dp, pos = v.datapoint, v.datapoint["position"]
            try:
                t = datetime.fromisoformat(dp["time"]).astimezone(UTC)
            except (KeyError, TypeError, ValueError):
                continue
            if now - t >= cot.DEFAULT_STALE:
                continue  # an old value would show a thing where it no longer is
            out.append(cot.Position(KIND_FOR_CLASS.get(cls, "machine"), f"{cls}-{aid}", f"{cls} {aid}"[:40],
                                    float(pos["lat"]), float(pos["lon"]), t, hae=pos.get("alt_m"),
                                    accuracy=pos.get("accuracy_m"), course=pos.get("heading_deg")))
        return out

    def outbound(self, config: dict) -> list[bytes]:
        out = []
        for p in self.positions(config):
            try:
                out.append(cot.encode(cot.to_event(p, box=self.box)))
            except cot.CotError as e:
                log.debug("TAK link: %s not sent: %s", p.id, e)
        return out

    # ---- IN --------------------------------------------------------------------------------------------------------
    def inbound(self, msg: bytes) -> None:
        now = self.clock()
        with self._lock:
            self.status.received += 1
            self.status.last_received_at = now
        try:
            ev = cot.decode(msg, now)
            kind = cot.kind_of(ev)
            if kind == "tasking":
                with self._lock:
                    self.status.tasking_ignored += 1
                return
            if kind != "marker":
                with self._lock:
                    self.status.other_ignored += 1
                return
            marker = cot.from_event(ev, now)
        except cot.CotError:
            with self._lock:
                self.status.refused += 1
            return
        with self._lock:
            if marker.uid not in self._markers and len(self._markers) >= MAX_MARKERS:
                self.status.refused += 1
                return
            self._markers[marker.uid] = marker
        self._publish(marker)

    def _publish(self, m: cot.Marker) -> None:
        aid = asset_id(m.uid)
        subject = f"onemind.asset.{ASSET_CLASS}.{aid}.position"
        dp = marker_datapoint(m, subject)
        data = json.dumps(dp, separators=(",", ":")).encode()
        for target in (subject, f"$KV.{ASSET_KV_BUCKET}.{ASSET_CLASS}.{aid}.position"):
            try:  # best effort: GET /v1/tak/markers is the record; NATS down never stops the link
                self.gw.bus.publish_threadsafe(target, data)
            except Exception:  # noqa: BLE001
                pass

    # ---- link control ----------------------------------------------------------------------------------------------
    def _start(self, config: dict) -> None:
        ca = self.store.staged_ca(config.get("server_ca_id", ""))
        if ca is None:
            raise enroll.CertError("bad_ca", "the approved TAK Server CA is missing on this box; switch the link on again")
        ctx = enroll.tls_context(self.store, ca, bool(config.get("verify_hostname", True)))
        self._stop_link()
        link = Link(self, config, ctx)
        with self._lock:
            self._link = link
        link.start()

    def _stop_link(self) -> None:
        with self._lock:
            link, self._link = self._link, None
        if link is not None:
            link.stop()
            link.join(timeout=5)
        self._set(state="off", connected_since=None)

    def start_saved(self) -> None:
        saved = self.repo.get()
        if not saved or not saved["enabled"]:
            return
        try:
            self._start(saved["config"])
        except (enroll.CertError, OSError, ValueError) as e:
            self._set(state="off", last_error=_short(e))
            log.warning("TAK link not started: %s", e)

    def shutdown(self) -> None:
        self._stop_link()

    def switch_off(self, principal: dict) -> dict:
        saved = self.repo.get()
        if saved is not None:
            self.repo.put(False, saved["config"], by=principal, now=self.clock())
        self._stop_link()
        with self._lock:
            self._markers.clear()  # what TAK reported is not shown once the link is off
        self.gw.audit.append("tak.bridge.stopped", principal, None,
                             {"host": (saved or {}).get("config", {}).get("host")})
        return self.view()

    # ---- certificates ----------------------------------------------------------------------------------------------
    def save_cert(self, source: str, key, cert, chain, principal: dict | None, action_id: str | None = None) -> dict:
        c = self.store.save(key, cert, chain, source)
        self.gw.audit.append("tak.cert.saved", principal, action_id,
                             {"source": source, "subject": c.subject, "sha256": c.sha256})
        return c.to_json()

    def cert_from_box_ca(self, principal: dict) -> dict:
        key, cert, chain = enroll.from_box_ca(self.box_ca, self.box)
        return self.save_cert("box_ca", key, cert, chain, principal)

    def cert_from_p12(self, data: bytes, password: str | None, principal: dict) -> dict:
        key, cert, chain = enroll.from_p12(data, password)
        return self.save_cert("p12", key, cert, chain, principal)

    def hold_password(self, password: str) -> str:
        ref = "hold_" + secrets.token_hex(12)
        with self._lock:
            self._held[ref] = password
        return ref

    # ---- requests (the approval queue) -----------------------------------------------------------------------------
    def connect_params(self, body: dict) -> dict:
        cert = self.store.load()
        if cert is None:
            raise ApiError(409, "conflict", "Give the TAK link a client certificate first "
                           "(onemind tak bridge cert --box-ca, a .p12, or onemind tak bridge enroll).", reason="no_client_cert")
        try:
            ca = enroll.parse_ca_pem(body["server_ca_pem"])
        except enroll.CertError as e:
            raise ApiError(422, "conflict", str(e), reason=e.reason) from None
        share = check_share(body.get("share") or [])
        callsign = body.get("callsign") or self.box
        if not CALLSIGN_RE.fullmatch(callsign):
            raise ApiError(422, "conflict", "callsign: 1 to 40 letters, digits, spaces, _ . -", reason="bad_callsign")
        params = {"host": check_host(body["host"]), "port": int(body.get("port") or DEFAULT_PORT),
                  "verify_hostname": bool(body.get("verify_hostname", True)), "server_ca_id": self.store.stage_ca(ca),
                  "server_ca": enroll.describe(ca), "share": share, "share_box": bool(body.get("share_box")),
                  "callsign": callsign, "interval_s": int(body.get("interval_s") or 10), "client_cert": cert.sha256}
        what = (["this box"] if params["share_box"] else []) + share
        params["summary"] = (f"Connect to the TAK Server {params['host']}:{params['port']} over TLS. "
                             + (f"Everyone on that server sees the positions of: {', '.join(what)}." if what
                                else "No position is sent; TAK markers are shown on the OneMind map.")
                             + " Nothing from TAK can make this box act.")
        return params

    def enroll_params(self, body: dict, password: str) -> dict:
        try:
            ca = enroll.parse_ca_pem(body["server_ca_pem"])
        except enroll.CertError as e:
            raise ApiError(422, "conflict", str(e), reason=e.reason) from None
        host, port = check_host(body["host"]), int(body.get("port") or ENROLL_PORT)
        return {"host": host, "port": port, "username": body["username"],
                "verify_hostname": bool(body.get("verify_hostname", True)), "server_ca_id": self.store.stage_ca(ca),
                "server_ca": enroll.describe(ca), "hold": self.hold_password(password),
                "summary": (f"Ask the TAK Server {host}:{port} to sign a certificate for this box as "
                            f"{body['username']}. Your TAK password is sent to that server once, and is not kept. "
                            "No position is sent.")}

    def _check_connect(self, a) -> str | None:
        cert = self.store.load()
        if cert is None or cert.sha256 != a.params.get("client_cert"):
            return "The TAK link's client certificate changed since this was asked; ask again."
        if self.store.staged_ca(a.params.get("server_ca_id", "")) is None:
            return "The TAK Server CA of this request is missing on the box; ask again."
        return None

    def _check_enroll(self, a) -> str | None:
        with self._lock:
            held = a.params.get("hold") in self._held
        if not held:
            return "The TAK password is no longer held (the gateway restarted or the request ended); ask again."
        return None

    def drop_hold(self, ref: str) -> None:
        with self._lock:
            self._held.pop(ref, None)

    def _release_enroll(self, a) -> None:
        self.drop_hold(a.params.get("hold", ""))

    def _run_connect(self, a, finish) -> None:
        p = dict(a.params)
        try:
            self.repo.put(True, p, by=a.requested_by, now=self.clock())
            self._start(p)
        except (enroll.CertError, OSError, ValueError) as e:
            self.repo.put(False, p, by=a.requested_by, now=self.clock())
            finish(ExecResult("failed", f"The TAK link could not start: {e}",
                              steps=[{"step": "start tak link", "result": getattr(e, "reason", "error")}]))
            return
        self.gw.audit.append("tak.bridge.started", a.requested_by, a.id,
                             {"host": p["host"], "port": p["port"], "share": p["share"], "share_box": p["share_box"]})
        finish(ExecResult("succeeded", f"The TAK link to {p['host']}:{p['port']} is on. Switch it off any time.",
                          steps=[{"step": "start tak link", "host": p["host"], "result": "started"}]))

    def _run_enroll(self, a, finish) -> None:
        p = a.params
        with self._lock:
            password = self._held.pop(p.get("hold", ""), None)
        ca = self.store.staged_ca(p.get("server_ca_id", ""))
        if password is None or ca is None:
            finish(ExecResult("failed", "The TAK password or CA is no longer on the box; ask again.",
                              steps=[{"step": "enroll", "result": "expired"}]))
            return
        try:
            key, cert, chain = enroll.enroll(p["host"], p["port"], p["username"], password, ca, p["verify_hostname"],
                                             f"onemind-{self.box}", "OneMind OS")
        except enroll.CertError as e:
            finish(ExecResult("failed", str(e), steps=[{"step": "enroll", "host": p["host"], "result": e.reason}]))
            return
        finally:
            password = None  # noqa: F841 - drop the last reference
        c = self.save_cert("enroll", key, cert, chain, a.requested_by, a.id)
        finish(ExecResult("succeeded", f"The TAK Server signed a certificate for this box ({c['subject']}).",
                          steps=[{"step": "enroll", "host": p["host"], "result": "signed", "sha256": c["sha256"]}]))

    def register(self) -> None:
        # Owners only (an empty requesters set): an agent can never open a link that sends positions off the box.
        self.gw.actions.register_type(CONNECT, FeatureAction("actuate", self._run_connect, frozenset(),
                                                             check=self._check_connect))
        self.gw.actions.register_type(ENROLL, FeatureAction("sensitive", self._run_enroll, frozenset(),
                                                            check=self._check_enroll, release=self._release_enroll,
                                                            background=True))


def marker_datapoint(m: cot.Marker, subject: str) -> dict:
    """An inbound TAK marker as an onemind.datapoint/v1 position (sdk/schema/onemind.datapoint.schema.json)."""
    pos: dict[str, float] = {"lat": m.lat, "lon": m.lon}
    if m.hae is not None:
        pos["alt_m"] = m.hae
    if m.accuracy is not None:
        pos["accuracy_m"] = m.accuracy
    if m.course is not None:
        pos["heading_deg"] = m.course % 360
    value = {"uid": m.uid, "callsign": m.callsign, "cot_type": m.type, "how": m.how,
             "stale": m.to_json()["stale"], "via": "tak-server"}
    if m.group:
        value["group"] = m.group[:60]
    if m.remarks:
        value["remarks"] = m.remarks[:200]
    return {"schema": "onemind.datapoint/v1", "nats_subject": subject, "time": m.to_json()["time"],
            "seq": int(m.time.timestamp() * 1000), "value": value, "quality": "live",
            "source": {"kind": "gateway", "id": "tak"}, "position": pos}


def state_dir(settings) -> os.PathLike:
    return settings.audit_path.parent / "tak"

