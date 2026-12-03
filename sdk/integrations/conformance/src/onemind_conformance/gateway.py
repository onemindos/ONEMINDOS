# SPDX-License-Identifier: Apache-2.0
"""A stand-in box for one adapter under test: the bridge intake on loopback and signed dispatch.

It mirrors the real gateway's side of the integration contract (sdk/contracts/integrations.md):

- POST /v1/bridges/<app_id>/events with `Authorization: Bearer <plugin token>`, the way the
  adapter posts telemetry (core/onemind_core/bridges.py). The suite can switch it to `offline`
  (503, the box is unreachable) or `revoked` (401, the owner revoked the integration).
- Gateway-to-adapter calls POST <adapter>/onemind/v1/integration/<verb> with a dispatch token
  built exactly like core/onemind_core/plugins/dispatch.py: an EdDSA JWT with aud plugin:<app_id>,
  tool <verb>, args_sha256 of the canonical body, a 60 second lifetime and a one-time jti.

The adapter receives the same three variables a real workload gets from its plugin Secret:
ONEMIND_GATEWAY_URL, ONEMIND_PLUGIN_TOKEN and ONEMIND_DISPATCH_PUBKEY (PEM).
"""

from __future__ import annotations

import base64
import hashlib
import json
import secrets
import threading
import time
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

MAX_BODY = 1024 * 1024
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # loopback: never a proxy


def canonical(value) -> bytes:
    """The gateway's canonical JSON (plugins/dispatch.canonical): the bytes args_sha256 covers."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode()


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


@dataclass
class Post:
    """One intake request the adapter made."""
    at: float
    app_id: str
    authorized: bool
    status: int
    events: list = field(default_factory=list)


class Gateway:
    def __init__(self, app_id: str):
        self.app_id = app_id
        self.token = "om_plg_" + secrets.token_urlsafe(24)
        self.key = Ed25519PrivateKey.generate()
        self.mode = "online"  # online | offline | revoked
        self.posts: list[Post] = []
        self._lock = threading.Lock()
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), self._handler())
        self._server.daemon_threads = True
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    # ---- lifecycle ------------------------------------------------------------------------------
    def __enter__(self):
        self._thread.start()
        return self

    def __exit__(self, *exc):
        self._server.shutdown()
        self._server.server_close()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self._server.server_address[1]}"

    def public_pem(self) -> str:
        return self.key.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()

    def env(self) -> dict[str, str]:
        return {"ONEMIND_GATEWAY_URL": self.url, "ONEMIND_PLUGIN_TOKEN": self.token,
                "ONEMIND_DISPATCH_PUBKEY": self.public_pem()}

    def snapshot(self) -> list[Post]:
        with self._lock:
            return list(self.posts)

    # ---- intake ---------------------------------------------------------------------------------
    def _handler(self):
        gw = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                parts = self.path.split("/")
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(min(length, MAX_BODY))
                if len(parts) != 5 or parts[:3] != ["", "v1", "bridges"] or parts[4] != "events":
                    return self._send(404, {"code": "not_found"})
                authorized = self.headers.get("Authorization") == f"Bearer {gw.token}"
                try:
                    events = json.loads(raw).get("events")
                except (ValueError, AttributeError):
                    events = None
                if gw.mode == "offline":
                    status, body = 503, {"code": "unavailable"}
                elif gw.mode == "revoked" or not authorized:
                    status, body = 401, {"code": "unauthenticated"}
                elif parts[3] != gw.app_id:
                    status, body = 403, {"code": "permission_denied"}
                elif not isinstance(events, list) or not 1 <= len(events) <= 100:
                    status, body = 422, {"code": "validation_failed"}
                else:
                    status, body = 200, {"accepted": len(events), "duplicates": 0, "rejected": [], "paused": False}
                with gw._lock:
                    gw.posts.append(Post(time.monotonic(), parts[3], authorized, status,
                                         events if isinstance(events, list) else []))
                self._send(status, body)

            def _send(self, status, body):
                data = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        return Handler

    # ---- dispatch -------------------------------------------------------------------------------
    def token_for(self, verb: str, body: dict, action_id: str | None = None, *, key=None, aud: str | None = None,
                  tool: str | None = None, signed_body: dict | None = None, lifetime: int = 60) -> str:
        """A dispatch token; the keyword arguments forge one part of it for the refusal checks."""
        now, covered = int(time.time()), body if signed_body is None else signed_body
        claims = {"aud": aud or f"plugin:{self.app_id}", "tool": tool or verb,
                  "args_sha256": "sha256:" + hashlib.sha256(canonical(covered)).hexdigest(),
                  "iat": now - (0 if lifetime > 0 else 120), "exp": now + lifetime, "jti": uuid.uuid4().hex}
        if action_id is not None:
            claims["action_id"] = action_id
        signing_input = f"{_b64(canonical({'alg': 'EdDSA', 'typ': 'JWT'}))}.{_b64(canonical(claims))}"
        return signing_input + "." + _b64((key or self.key).sign(signing_input.encode("ascii")))

    def call(self, adapter_url: str, verb: str, body: dict, token: str | None) -> tuple[int, object]:
        """POST one gateway-to-adapter message; (status, parsed JSON or None). Status 0: no answer."""
        headers = {"Content-Type": "application/json"}
        if token is not None:
            headers["Authorization"] = "Bearer " + token
        req = urllib.request.Request(f"{adapter_url.rstrip('/')}/onemind/v1/integration/{verb}",
                                     data=canonical(body), headers=headers, method="POST")
        try:
            with _OPENER.open(req, timeout=5) as resp:
                status, raw = resp.status, resp.read(64 * 1024 + 1)
        except urllib.error.HTTPError as exc:
            status, raw = exc.code, exc.read(64 * 1024 + 1)
        except OSError:
            return 0, None
        try:
            return status, json.loads(raw) if len(raw) <= 64 * 1024 else None
        except ValueError:
            return status, None
