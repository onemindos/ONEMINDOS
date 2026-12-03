# SPDX-License-Identifier: Apache-2.0
"""The adapter's HTTP side: approved actuate commands and the stop arrive here from the gateway.

POST /onemind/v1/integration/actuate and /stop each carry a dispatch token: an Ed25519-signed JWT with
aud plugin:<app_id>, tool (the verb), args_sha256 of the exact body, exp 60 s and a single-use jti; an
actuate token also names the approved action_id. The adapter checks every one of these against
ONEMIND_DISPATCH_PUBKEY before it touches a device (sdk/contracts/integrations.md §3 and §4)."""

from __future__ import annotations

import base64
import hashlib
import json
import threading
import time
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import load_pem_public_key

MAX_BODY = 64 * 1024
VERBS = ("actuate", "stop")
# actuate(device_id, command, args) -> (state, detail); state is succeeded, failed or refused.
Actuate = Callable[[str, str, dict], tuple[str, str]]
# stop(level) -> {device_id: "safe" | "fault" | "offline"} for every device the adapter drives.
Stop = Callable[[str], dict[str, str]]


class Refused(Exception):
    def __init__(self, status: int, reason: str):
        super().__init__(reason)
        self.status, self.reason = status, reason


def _b64(part: str) -> bytes:
    return base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))


class DispatchVerifier:
    """Checks a gateway dispatch token; every refusal names the check that failed, never the token."""

    def __init__(self, public_key_pem: bytes, app_id: str, *, clock=time.time):
        key = load_pem_public_key(public_key_pem)
        if not isinstance(key, Ed25519PublicKey):
            raise ValueError("the dispatch key must be an Ed25519 public key")
        self.key, self.aud, self.clock = key, f"plugin:{app_id}", clock
        self._seen: dict[str, float] = {}
        self._lock = threading.Lock()

    def verify(self, authorization: str | None, verb: str, body: bytes) -> dict:
        if not authorization or not authorization.startswith("Bearer ") or authorization.count(".") != 2:
            raise Refused(401, "a dispatch token is required")
        head, payload, sig = authorization[7:].split(".")
        try:
            self.key.verify(_b64(sig), f"{head}.{payload}".encode("ascii"))
            header, claims = json.loads(_b64(head)), json.loads(_b64(payload))
        except (InvalidSignature, ValueError):
            raise Refused(401, "the dispatch token signature is not the gateway's") from None
        now = self.clock()
        if header.get("alg") != "EdDSA" or claims.get("aud") != self.aud or claims.get("tool") != verb:
            raise Refused(403, "the dispatch token is for another integration or verb")
        if claims.get("args_sha256") != "sha256:" + hashlib.sha256(body).hexdigest():
            raise Refused(403, "the dispatch token is not bound to this body")
        if not isinstance(claims.get("exp"), int) or claims["exp"] < now:
            raise Refused(401, "the dispatch token has expired")
        with self._lock:
            self._seen = {j: exp for j, exp in self._seen.items() if exp >= now}
            if claims.get("jti") in self._seen or not isinstance(claims.get("jti"), str):
                raise Refused(409, "the dispatch token was already used")
            self._seen[claims["jti"]] = claims["exp"]
        return claims


class Adapter:
    """Answers the gateway's actuate and stop calls with the integration's own handlers."""

    def __init__(self, verifier: DispatchVerifier, *, actuate: Actuate, stop: Stop):
        self.verifier, self._actuate, self._stop = verifier, actuate, stop
        self._done: set[str] = set()
        self._lock = threading.Lock()

    def handle(self, verb: str, authorization: str | None, body: bytes) -> tuple[int, dict]:
        try:
            if verb not in VERBS:
                raise Refused(404, "no such integration route")
            if len(body) > MAX_BODY:
                raise Refused(413, "the body exceeds 64 KiB")
            claims = self.verifier.verify(authorization, verb, body)
            msg = json.loads(body)
            return 200, (self._command(claims, msg) if verb == "actuate" else self._stopping(msg))
        except Refused as exc:
            return exc.status, {"error": exc.reason}
        except (ValueError, KeyError, TypeError):
            return 400, {"error": "the body does not fit the integration contract"}

    def _command(self, claims: dict, msg: dict) -> dict:
        if msg.get("schema") != "onemind.integration.command/v1" or not claims.get("action_id"):
            raise Refused(403, "an actuate command needs an approved action")
        if msg["action_id"] != claims["action_id"]:
            raise Refused(403, "the command names another action than its token")
        with self._lock:
            if msg["action_id"] in self._done:
                raise Refused(409, "this approved action already ran")
            self._done.add(msg["action_id"])
        state, detail = self._actuate(msg["device_id"], msg["command"], msg["args"])
        if state not in ("succeeded", "failed", "refused"):
            state, detail = "failed", "the adapter returned an unknown state"
        return {"schema": "onemind.integration.result/v1", "action_id": msg["action_id"], "state": state,
                **({"detail": detail[:300]} if detail else {})}

    def _stopping(self, msg: dict) -> dict:
        if msg.get("schema") != "onemind.integration.stop/v1":
            raise ValueError("not a stop")
        try:
            devices = self._stop(msg["level"])
        except Exception:  # noqa: BLE001 a stop that cannot finish is reported, never hidden
            return {"schema": "onemind.integration.stopped/v1", "stop_id": msg["stop_id"], "safe": False,
                    "detail": "the adapter could not reach its safe state"}
        rows = [{"id": k, "state": v if v in ("safe", "fault", "offline") else "fault"} for k, v in sorted(devices.items())]
        return {"schema": "onemind.integration.stopped/v1", "stop_id": msg["stop_id"],
                "safe": all(r["state"] == "safe" for r in rows), "devices": rows[:256]}

    def serve(self, port: int, host: str = "0.0.0.0") -> ThreadingHTTPServer:  # noqa: S104 the pod's own port
        adapter = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: N802
                prefix = "/onemind/v1/integration/"
                length = int(self.headers.get("Content-Length") or 0)
                if not self.path.startswith(prefix) or length > MAX_BODY:
                    status, out = 404 if length <= MAX_BODY else 413, {"error": "refused"}
                else:
                    status, out = adapter.handle(self.path[len(prefix):], self.headers.get("Authorization"),
                                                 self.rfile.read(length))
                data = json.dumps(out).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *_):
                pass

        server = ThreadingHTTPServer((host, port), Handler)
        threading.Thread(target=server.serve_forever, name="onemind-integration", daemon=True).start()
        return server
