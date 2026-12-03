# SPDX-License-Identifier: Apache-2.0
"""MH-5 (D-029): the NATS auth callout for the AGENTS account, part 1: it mirrors today's static users.

In plain words: with ONEMIND_FABRIC_NATS_AUTH_CALLOUT=1 (default off) the hub NATS asks the gateway about every
AGENTS sign-in and every key it does not know: an *authorization request* (a JWT the server signs) on
`$SYS.REQ.USER.AUTH` in account AUTH. This service checks that the client signed the server's nonce with the
nkey it claims (nats-server leaves that to the callout), looks the key up among exactly the users the static
file holds now (FabricService.broker_agents), and answers with a user JWT carrying that user's permissions
(AgentUser.grants, which the static line is made from too), in AGENTS, STANDARD connections only, signed by the
callout issuer key. Anything else, or no answer at all (gateway down), is refused, as today. MH-6: an unknown
key that proved itself gets candidate rights from the lobby instead (agent_lobby.py). Formats: nats-server
v2.15.3 server/auth_callout.go, nats-io/jwt v2.8.3 (ed25519-nkey JWTs, base64url without padding). Both seeds
are made by the gateway next to accounts.conf (0600).
"""

from __future__ import annotations

import asyncio
import base64
import contextlib
import hashlib
import json
import logging
import os
import time
from collections.abc import Callable, Iterable
from pathlib import Path

from .agent_lobby import AgentLobby, Candidate
from .bus import SeedClient
from .natsconf import (ACCOUNT_PREFIX, AGENTS_ACCOUNT, CALLOUT_SUBJECT, SERVER_PREFIX, USER_PREFIX, AgentUser,
                       Callout, load_seed, new_user_key, public_nkey_bytes)

log = logging.getLogger("onemind.agent_callout")

USER_SEED, ISSUER_SEED, KICK_SEED = "callout.nk", "callout-issuer.nk", "callout-kick.nk"
REQUEST_AUDIENCE = "nats-authorization-request"  # auth_callout.go AuthRequestSubject
REFUSED = "not authorized"
RETRY_S = 5.0
_UNITS = {"s": 1, "m": 60, "h": 3600}


def _b64d(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _b64e(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


_HEADER = _b64e(b'{"typ":"JWT","alg":"ed25519-nkey"}')


def _verify(public: bytes | None, signature: bytes, data: bytes) -> bool:
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    if public is None:
        return False
    try:
        Ed25519PublicKey.from_public_bytes(public).verify(signature, data)
    except (InvalidSignature, ValueError):
        return False
    return True


def _make_seed(path: Path, prefix: int) -> None:
    """Write a new seed once, durably (temp file, fsync, rename, fsync the directory), mode 0600."""
    if path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, (new_user_key(prefix)[0] + "\n").encode())
        os.fsync(fd)
    finally:
        os.close(fd)
    os.replace(tmp, path)
    dfd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dfd)
    finally:
        os.close(dfd)


def callout_keys(directory: Path) -> Callout:
    """The callout's public keys; the seeds are made in `directory` the first time. MH-15: the third is the
    gateway's kick user in the system account (agent_kick.py)."""
    _make_seed(directory / USER_SEED, USER_PREFIX)
    _make_seed(directory / ISSUER_SEED, ACCOUNT_PREFIX)
    _make_seed(directory / KICK_SEED, USER_PREFIX)
    return Callout(load_seed(directory / ISSUER_SEED, ACCOUNT_PREFIX)[0], load_seed(directory / USER_SEED)[0],
                   kick=load_seed(directory / KICK_SEED)[0])


class Issuer:
    """Signs every answer and user JWT with the issuer account key (nats-server checks auth_callout.issuer)."""

    def __init__(self, seed: Path):
        self.public, self._sign = load_seed(seed, ACCOUNT_PREFIX)

    def encode(self, claims: dict) -> str:
        body = {**claims, "iat": int(time.time()), "iss": self.public}
        body["jti"] = base64.b32encode(hashlib.sha256(json.dumps(body, sort_keys=True).encode()).digest()).decode()
        signed = f"{_HEADER}.{_b64e(json.dumps(body).encode())}"
        return f"{signed}.{_b64e(self._sign(signed.encode()))}"


def read_request(token: str) -> dict:
    """The request's `nats` claims, if a server key signed it and it names that server; else ValueError."""
    try:
        head, body, sig = token.split(".")
        header, claims = json.loads(_b64d(head)), json.loads(_b64d(body))
        req = claims["nats"]
        ok = (header["alg"] == "ed25519-nkey" and claims["aud"] == REQUEST_AUDIENCE
              and req["type"] == "authorization_request" and req["server_id"]["id"] == claims["iss"]
              and _verify(public_nkey_bytes(claims["iss"], SERVER_PREFIX), _b64d(sig), f"{head}.{body}".encode()))
    except (ValueError, TypeError, KeyError) as exc:
        raise ValueError("not an authorization request") from exc
    if not ok:
        raise ValueError("not an authorization request")
    return req


def signed_key(req: dict) -> str | None:
    """The user nkey the client proved it holds: its signature over the server's nonce, or None."""
    opts, info = req.get("connect_opts") or {}, req.get("client_info") or {}
    key, sig, nonce = opts.get("nkey"), opts.get("sig"), info.get("nonce")
    if not (isinstance(key, str) and isinstance(sig, str) and isinstance(nonce, str) and nonce):
        return None
    for decode in (_b64d, base64.b64decode):  # nats-server takes raw URL or standard base64 (auth.go)
        with contextlib.suppress(ValueError):
            if _verify(public_nkey_bytes(key), decode(sig), nonce.encode()):
                return key
    return None


def user_claims(user: AgentUser, subject: str) -> dict:
    """The user JWT claims for one static AGENTS user: the same lists, account and connection type."""
    pub, sub, resp = user.grants()
    nats = {"pub": {"allow": pub}, "sub": {"allow": sub}, "subs": -1, "data": -1, "payload": -1,
            "allowed_connection_types": ["STANDARD"], "type": "user", "version": 2}
    if resp is not None:  # allow_responses {max, expires "10m"} -> resp {max, ttl in nanoseconds}
        nats["resp"] = {"max": resp[0], "ttl": int(resp[1][:-1]) * _UNITS[resp[1][-1]] * 10**9}
    return {"sub": subject, "aud": AGENTS_ACCOUNT, "nats": nats}


def decide(token: str, users: Iterable[AgentUser], issuer: Issuer,
           lobby: AgentLobby | None = None) -> tuple[str, AgentUser | Candidate | None]:
    """The signed answer to one request, and who it admits: a registered user, a lobby candidate (MH-6), or
    None (refused, as today)."""
    req = read_request(token)
    subject, server = req.get("user_nkey"), req["server_id"]["id"]
    key = signed_key(req) if (req.get("client_info") or {}).get("kind") == "Client" else None
    user: AgentUser | Candidate | None = next((u for u in users if u.nkey == key), None) if key else None
    if key and user is None and lobby is not None:
        user = lobby.admit(key)
    claims = (user.claims(subject) if isinstance(user, Candidate) else user_claims(user, subject)) if user else None
    answer = {"jwt": issuer.encode(claims)} if claims else {"error": REFUSED}
    return issuer.encode({"sub": subject, "aud": server,
                          "nats": {**answer, "type": "authorization_response", "version": 2}}), user


class CalloutService:
    """The gateway's callout connection (account AUTH). Started only when the flag is on."""

    def __init__(self, url: str | None, directory: Path, users: Callable[[], list[AgentUser]],
                 lobby: AgentLobby | None = None):
        self.url, self.directory, self.users, self.lobby = url, directory, users, lobby
        self.issuer: Issuer | None = None
        self._stop = asyncio.Event()
        self._task: asyncio.Task | None = None

    async def _on_msg(self, msg) -> None:
        try:
            token, user = await asyncio.to_thread(
                lambda: decide(msg.data.decode("ascii"), self.users(), self.issuer, self.lobby))
            log.info("auth callout: %s", "refused a key" if user is None else f"lobby candidate {user.pairing_code}"
                     if isinstance(user, Candidate) else f"signed in {user.principal_id}")
            await msg.respond(token.encode("ascii"))
        except Exception:  # no answer: nats-server refuses the sign-in when its auth timeout passes
            log.exception("auth callout: no answer; the sign-in is refused")

    async def start(self) -> None:
        self._stop = asyncio.Event()
        self._task = asyncio.create_task(self._run(), name="agent-callout")

    async def _run(self) -> None:
        while not self._stop.is_set():
            nc = None
            try:
                callout_keys(self.directory)
                self.issuer = Issuer(self.directory / ISSUER_SEED)
                nc = SeedClient()
                await nc.connect(self.url, nkeys_seed=str(self.directory / USER_SEED), connect_timeout=2,
                                 allow_reconnect=True, max_reconnect_attempts=-1, reconnect_time_wait=2,
                                 name="onemind-callout")
                await nc.subscribe(CALLOUT_SUBJECT, cb=self._on_msg)
                await self._stop.wait()
                return
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                log.warning("auth callout not connected (%s); retrying in %.0fs", exc.__class__.__name__, RETRY_S)
                with contextlib.suppress(asyncio.TimeoutError):
                    await asyncio.wait_for(self._stop.wait(), timeout=RETRY_S)
            finally:
                if nc is not None:
                    with contextlib.suppress(Exception):
                        await (nc.drain() if self._stop.is_set() else nc.close())

    async def stop(self) -> None:
        self._stop.set()
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self._task
