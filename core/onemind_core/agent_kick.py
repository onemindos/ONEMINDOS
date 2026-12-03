# SPDX-License-Identifier: Apache-2.0
"""MH-15 (D-029): Stop and revoke close agent connections through the system account.

In plain words: when the owner stops every agent, stops one agent, turns the agent kill switch on or removes an
agent's NATS key, the gateway does not wait for a NATS reload to drop the agent. It asks the server itself to
close each matching AGENTS connection: a request on `$SYS.REQ.SERVER.<server id>.KICK` with the connection id
(nats-server v2.15.3 server/events.go kickClient -> DisconnectClientByID). The agent's client then tries to sign
in again, and the auth callout asks the gateway, which refuses a stopped or removed key (agent_callout.decide
reads FabricService.broker_agents, and the lobby is closed while every agent is stopped) until the owner resumes.

Only with the auth callout on (ONEMIND_FABRIC_NATS_AUTH_CALLOUT=1): then natsconf writes the gateway's kick user
into the system account, allowed to send exactly that request and read the answer on its own inbox. Which
connections to close comes from the monitor's /connz for account AGENTS only, so a machine's leaf link or a hub
service is never kicked (the server would close any connection id it is given).
"""

from __future__ import annotations

import asyncio
import json
import re
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .bus import SeedClient
from .natsconf import KICK_INBOX, KICK_SUBJECT

_SERVER_ID = re.compile(r"^[A-Z0-9]{1,64}$")  # an nkey server id: one subject token, no wildcard


def pick(rows: Iterable[dict], keys: set[str] | None) -> list[int]:
    """The ids of the AGENTS connections to close: every one (`keys` None, every agent is stopped), or those
    signed in with one of `keys`."""
    return [r["cid"] for r in rows if isinstance(r.get("cid"), int)
            and (keys is None or r.get("authorized_user") in keys)]


def kick(url: str, seed: Path, server_id: str, cids: Iterable[int], *, timeout: float = 1.0) -> dict[int, str | None]:
    """Ask the server to close each connection. Returns connection id -> None (closed) or why not. Runs its own
    event loop in a worker thread, so it can be called from a route, a thread or a running loop alike."""
    if not _SERVER_ID.match(server_id or ""):
        raise ValueError("not a NATS server id")
    subject, cids = KICK_SUBJECT.replace("*", server_id), list(cids)

    async def run() -> dict[int, str | None]:
        nc = SeedClient()
        await nc.connect(url, nkeys_seed=str(seed), connect_timeout=timeout, allow_reconnect=False,
                         inbox_prefix=KICK_INBOX.encode(), name="onemind-kick")
        out: dict[int, str | None] = {}
        try:
            for cid in cids:
                try:
                    msg = await nc.request(subject, json.dumps({"cid": cid}).encode(), timeout=timeout)
                    error = json.loads(msg.data).get("error")
                    out[cid] = None if not error else str(error.get("description") or error)
                except Exception as exc:  # noqa: BLE001 - one failed kick must not stop the others
                    out[cid] = exc.__class__.__name__
        finally:
            await nc.close()
        return out

    with ThreadPoolExecutor(1) as pool:
        return pool.submit(asyncio.run, run()).result()
