# SPDX-License-Identifier: Apache-2.0
"""What every reference adapter shares: the integration contract's adapter side (lane J5).

An adapter is a separate program on the box (a plugin workload) or on the device. It gets
ONEMIND_GATEWAY_URL, ONEMIND_PLUGIN_TOKEN and ONEMIND_DISPATCH_PUBKEY from its plugin Secret and:

- posts telemetry to POST /v1/bridges/<app_id>/events with its own token, retrying gently while
  the box is unreachable and letting go for good after a 401 (the owner revoked it);
- serves POST /onemind/v1/integration/{actuate,stop} and acts only on a dispatch token the box
  signed for this app, this verb and exactly this body, unexpired and never seen before; an actuate
  token must name the body's action id, and an action id never runs twice (409);
- calls `link_lost` when it has not reached the box for LINK_LOSS_S, so moving devices go safe.

When the J2 integration SDK lands this folds into it; the wire behaviour is what
sdk/integrations/conformance checks.
"""

from __future__ import annotations

import base64
import hashlib
import json
import threading
import time
import urllib.error
import urllib.request
from collections import OrderedDict
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from cryptography.hazmat.primitives.serialization import load_pem_public_key
from jsonschema import Draft202012Validator

LINK_LOSS_S = 10.0
BACKOFF_S = (0.5, 1.0, 2.0, 4.0)
MAX_BODY = 64 * 1024
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


class Adapter:
    """Subclasses fill `identity()`, `readings()`, `actuate()` and `stop()`; this class does the wire."""

    def __init__(self, env: dict, app_id: str, port: int, *, link_loss_s: float = LINK_LOSS_S):
        self.app_id, self.link_loss_s = app_id, link_loss_s
        self.gateway, self.token = env["ONEMIND_GATEWAY_URL"].rstrip("/"), env["ONEMIND_PLUGIN_TOKEN"]
        self.key = load_pem_public_key(env["ONEMIND_DISPATCH_PUBKEY"].encode())
        self.revoked, self.lost = False, False
        self.last_ok = time.monotonic()
        self._seen: OrderedDict[str, float] = OrderedDict()
        self._ran: OrderedDict[str, None] = OrderedDict()  # action ids already run (the newest 4096)
        self._revision, self._lock = 0, threading.Lock()
        self._stop_event = threading.Event()
        self.server = ThreadingHTTPServer(("0.0.0.0" if port else "127.0.0.1", port), self._handler())
        self.server.daemon_threads = True

    # ---- what a subclass provides ---------------------------------------------------------------
    def identity(self) -> dict[str, dict]:
        """Device id -> #/$defs/device value."""
        raise NotImplementedError

    def readings(self) -> list[dict]:
        """Current telemetry events without id bookkeeping: use `event()`."""
        raise NotImplementedError

    def actuate(self, device_id: str, command: str, args: dict) -> tuple[str, str]:
        """Do one approved command: (succeeded|failed|refused, detail)."""
        raise NotImplementedError

    def stop(self) -> list[tuple[str, str]]:
        """Put every device in its safe state now: [(device id, safe|fault|offline)]."""
        raise NotImplementedError

    def link_lost(self) -> None:
        """The box has been unreachable for link_loss_s: put moving devices in their safe state."""
        self.stop()

    # ---- telemetry ------------------------------------------------------------------------------
    def event(self, device_id: str, field: str, *, quality: str = "live", **extra) -> dict:
        with self._lock:  # strictly rising across restarts too: wall-clock milliseconds, never repeated
            self._revision = max(self._revision + 1, time.time_ns() // 1_000_000)
            revision = self._revision
        return {"id": device_id, "revision": revision, "kind": "asset", "name": "device", "field": field,
                "time": datetime.now(UTC).isoformat(), "quality": quality, **extra}

    def batch(self) -> list[dict]:
        readings = self.readings()  # first: a reading can teach the adapter more about a device
        events = [self.event(d, "identity", value=v, quality="simulated" if v.get("simulator") else "live")
                  for d, v in self.identity().items()]
        return (events + readings)[:100]

    def post_once(self) -> int:
        """One intake call; the HTTP status, or 0 when the box did not answer."""
        req = urllib.request.Request(f"{self.gateway}/v1/bridges/{self.app_id}/events", method="POST",
                                     data=json.dumps({"events": self.batch()}).encode(),
                                     headers={"Authorization": f"Bearer {self.token}",
                                              "Content-Type": "application/json"})
        try:
            with _OPENER.open(req, timeout=5) as resp:
                return resp.status
        except urllib.error.HTTPError as exc:
            return exc.code
        except OSError:
            return 0

    def run_telemetry(self, interval: float = 1.0) -> None:
        failures = 0
        while not self._stop_event.is_set():
            status = self.post_once()
            if status == 401:
                self.revoked = True  # the owner revoked this integration: never call the box again
                self.link_lost()
                return
            if status == 200:
                failures, self.last_ok, self.lost = 0, time.monotonic(), False
            else:
                failures += 1
                if not self.lost and time.monotonic() - self.last_ok >= self.link_loss_s:
                    self.lost = True
                    self.link_lost()
            wait = interval if status == 200 else BACKOFF_S[min(failures, len(BACKOFF_S)) - 1]
            if not self.lost:  # wake in time for the link-loss deadline, whatever the backoff
                wait = min(wait, max(0.05, self.last_ok + self.link_loss_s - time.monotonic()))
            self._stop_event.wait(wait)

    # ---- gateway to adapter ---------------------------------------------------------------------
    def verified(self, verb: str, raw: bytes, auth: str) -> dict | None:
        """The token's claims when it is valid for this verb and body, else None."""
        try:
            head, payload, sig = auth.removeprefix("Bearer ").split(".")
            self.key.verify(_unb64(sig), f"{head}.{payload}".encode("ascii"))
            claims = json.loads(_unb64(payload))
            header = json.loads(_unb64(head))
        except Exception:
            return None
        now = time.time()
        ok = (header.get("alg") == "EdDSA" and claims.get("aud") == f"plugin:{self.app_id}"
              and claims.get("tool") == verb and isinstance(claims.get("jti"), str)
              and claims.get("args_sha256") == "sha256:" + hashlib.sha256(raw).hexdigest()
              and isinstance(claims.get("exp"), int) and claims["exp"] > now)
        with self._lock:
            for jti, exp in list(self._seen.items()):
                if exp <= now:
                    del self._seen[jti]
            if not ok or claims["jti"] in self._seen:
                return None
            self._seen[claims["jti"]] = claims["exp"]
        return claims

    def handle(self, verb: str, raw: bytes, auth: str) -> tuple[int, dict]:
        claims = self.verified(verb, raw, auth) if verb in ("actuate", "stop") else None
        try:
            msg = json.loads(raw) if claims else None
        except ValueError:
            msg = None
        if not isinstance(msg, dict) or (verb == "actuate" and (not msg.get("action_id")
                                                                 or claims.get("action_id") != msg["action_id"])):
            return 401, {"code": "unauthenticated"}
        if verb == "stop":
            devices = self.stop()
            return 200, {"schema": "onemind.integration.stopped/v1", "stop_id": str(msg.get("stop_id"))[:40],
                         "safe": bool(devices) and all(s == "safe" for _, s in devices),
                         "devices": [{"id": d, "state": s} for d, s in devices][:256]}
        action_id = str(msg["action_id"])[:64]
        with self._lock:
            if action_id in self._ran:
                return 409, {"code": "conflict"}
            self._ran[action_id] = None
            while len(self._ran) > 4096:
                self._ran.popitem(last=False)
        decl = next((c for c in self.identity().get(msg.get("device_id"), {}).get("commands", [])
                     if c["name"] == msg.get("command")), None)
        if decl is None or not isinstance(msg.get("args"), dict):
            state, detail = "refused", "the device declares no such command"
        elif errors := [e.message for e in Draft202012Validator(decl["input"]).iter_errors(msg["args"])][:1]:
            state, detail = "refused", f"arguments do not fit the command: {errors[0]}"[:300]
        else:
            state, detail = self.actuate(msg["device_id"], msg["command"], msg["args"])
        return 200, {"schema": "onemind.integration.result/v1", "action_id": action_id, "state": state,
                     "detail": detail[:300]}

    def _handler(self):
        adapter = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                if not self.path.startswith("/onemind/v1/integration/") or length > MAX_BODY:
                    status, body = 404, {"code": "not_found"}
                else:
                    status, body = adapter.handle(self.path.rsplit("/", 1)[-1], self.rfile.read(length),
                                                  self.headers.get("Authorization", ""))
                data = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        return Handler

    # ---- lifecycle ------------------------------------------------------------------------------
    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server.server_address[1]}"

    def start(self) -> None:
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        threading.Thread(target=self.run_telemetry, daemon=True).start()

    def close(self) -> None:
        self._stop_event.set()
        self.server.shutdown()
        self.server.server_close()
