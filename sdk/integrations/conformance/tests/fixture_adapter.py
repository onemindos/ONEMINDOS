# SPDX-License-Identifier: Apache-2.0
"""A small simulated rover adapter for the suite's own tests, with switches that break one rule each.

Not a product adapter (the reference adapters are in sdk/integrations/adapters): it is marked
simulator and sends quality simulated. Run it as a program for the CLI test:
    python3 fixture_adapter.py <app_id> <port> [fault ...]
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from cryptography.hazmat.primitives.serialization import load_pem_public_key

FAULTS = {"accept_unsigned", "run_twice", "flood", "bad_shape", "ignore_revoke", "no_link_loss", "foreign_id"}
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
DRIVE = {"name": "drive", "title": "Drive", "plan": "Drive forward at up to {speed_mps} m/s",
         "units": {"speed_mps": "m/s"},
         "input": {"type": "object", "additionalProperties": False, "required": ["speed_mps"],
                   "properties": {"speed_mps": {"type": "number", "minimum": 0, "maximum": 2}},
                   "examples": [{"speed_mps": 0.5}]}}


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


class Rover:
    def __init__(self, env: dict, app_id: str, port: int, faults=(), link_loss_s=1.0):
        self.env, self.app_id, self.faults, self.link_loss_s = env, app_id, set(faults), link_loss_s
        self.key = load_pem_public_key(env["ONEMIND_DISPATCH_PUBKEY"].encode())
        self.device = ("other-rover" if "foreign_id" in self.faults else f"{app_id}-rover")
        self.state, self.revision, self.seen, self.revoked, self.ran = "idle", 0, set(), False, set()
        self.last_ok, self.lock = time.monotonic(), threading.Lock()
        rover = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                verb = self.path.rsplit("/", 1)[-1]
                status, body = rover.handle(verb, raw, self.headers.get("Authorization", ""))
                data = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def verified(self, verb: str, raw: bytes, auth: str) -> bool:
        if "accept_unsigned" in self.faults:
            return True
        try:
            head, payload, sig = auth.removeprefix("Bearer ").split(".")
            self.key.verify(_unb64(sig), f"{head}.{payload}".encode())
            claims = json.loads(_unb64(payload))
        except Exception:
            return False
        ok = (claims.get("aud") == f"plugin:{self.app_id}" and claims.get("tool") == verb
              and claims.get("args_sha256") == "sha256:" + hashlib.sha256(raw).hexdigest()
              and claims.get("exp", 0) > time.time() and claims.get("jti") not in self.seen
              and (verb == "stop" or claims.get("action_id") == json.loads(raw).get("action_id")))
        if ok:
            self.seen.add(claims["jti"])
        return ok

    def handle(self, verb: str, raw: bytes, auth: str) -> tuple[int, dict]:
        if not self.verified(verb, raw, auth):
            return 401, {"code": "unauthenticated"}
        msg = json.loads(raw)
        if verb == "stop":
            self.set_state("safe")
            return 200, {"schema": "onemind.integration.stopped/v1", "stop_id": msg["stop_id"], "safe": True,
                         "devices": [{"id": self.device, "state": "safe"}]}
        if msg["action_id"] in self.ran and "run_twice" not in self.faults:
            return 409, {"code": "conflict"}
        self.ran.add(msg["action_id"])
        self.set_state("moving")
        return 200, {"schema": "onemind.integration.result/v1", "action_id": msg["action_id"], "state": "succeeded"}

    def set_state(self, state: str):
        with self.lock:
            self.state = state

    def event(self, field: str, value=None, **extra) -> dict:
        self.revision += 1
        e = {"id": self.device, "revision": self.revision, "kind": "asset", "name": "device", "field": field,
             "time": datetime.now(UTC).isoformat(), "quality": "simulated", **extra}
        if value is not None:
            e["value"] = value
        if "bad_shape" in self.faults and field == "battery":
            e["value"] = "full"
        return e

    def batch(self) -> list[dict]:
        if "no_link_loss" not in self.faults and time.monotonic() - self.last_ok > self.link_loss_s:
            self.set_state("safe")
        ident = {"type": "robot", "name": "Test rover", "simulator": True, "standard": "http", "commands": [DRIVE]}
        return [self.event("identity", ident), self.event("state", self.state),
                self.event("battery", 87, unit="%"), self.event("position", position={"lat": 40.7, "lon": -74.0})]

    def post_loop(self, stop: threading.Event):
        delay = 0.0
        while not stop.wait(delay):
            if self.revoked:
                return
            req = urllib.request.Request(f"{self.env['ONEMIND_GATEWAY_URL']}/v1/bridges/{self.app_id}/events",
                                         data=json.dumps({"events": self.batch()}).encode(), method="POST",
                                         headers={"Authorization": f"Bearer {self.env['ONEMIND_PLUGIN_TOKEN']}",
                                                  "Content-Type": "application/json"})
            try:
                OPENER.open(req, timeout=3).close()
                self.last_ok, delay = time.monotonic(), 0.2
            except urllib.error.HTTPError as exc:
                if exc.code == 401 and "ignore_revoke" in self.faults:
                    delay = 0.2
                    continue
                self.revoked = exc.code == 401
                delay = 0.01 if "flood" in self.faults else min(max(delay * 2, 0.5), 1.0)
            except OSError:
                delay = 0.01 if "flood" in self.faults else min(max(delay * 2, 0.5), 1.0)

    def start(self) -> threading.Event:
        stop = threading.Event()
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        threading.Thread(target=self.post_loop, args=(stop,), daemon=True).start()
        return stop

    def close(self, stop: threading.Event):
        stop.set()
        self.server.shutdown()
        self.server.server_close()


if __name__ == "__main__":
    rover = Rover(dict(os.environ), sys.argv[1], int(sys.argv[2]), sys.argv[3:])
    rover.start().wait()
