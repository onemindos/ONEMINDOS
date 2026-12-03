# SPDX-License-Identifier: Apache-2.0
"""Market 3.0 task 12: the fabric mirror, a JetStream KV bucket `apps` (MARKET-3.md §5.3).

One key per installed app (its id), the latest value only: `{app, node, state, version, update_available,
risk, revision, drift, updated_at}`. The gateway is the only writer, after each change and again after
every NATS reconnect, so a machine that rejoins reads current state from the bucket. Phones, the desktop
app and other machines read it; nothing on the bus approves or changes anything (D-029): the bucket is a
copy of the database and the pods, never an input to them. File storage, sized inside the core share of
the JetStream cap (jetstream.APPS_BUCKET_BYTES).

`state` is `running` (every pod ready), `starting` (pods exist, not all ready), `needs_attention` (the
reconciler found drift) or `unknown` (nothing observed yet, for example no Kubernetes API).
`backup_last` is not mirrored yet: reading it needs a restic listing, which this loop must not run.
"""

from __future__ import annotations

import asyncio
import json
import logging

from ..context import Gateway
from .desired import DesiredStates

log = logging.getLogger("onemind.appstore.mirror")

BUCKET = "apps"
RETRY_S = 5.0


class AppMirror:
    def __init__(self, gw: Gateway, desired: DesiredStates):
        self.gw, self.desired = gw, desired
        self.state, self.reason = "pending", "waiting for NATS and the apps bucket"
        self._written: dict[str, str] = {}

    def records(self) -> dict[str, dict]:
        """The value of every app with a desired row that is still installed, from the database and the
        reconciler's last look. Pure reads."""
        installed = {i for i, st in self.gw.repo.list_app_states().items() if st.status == "installed"}
        out = {}
        for app_id, d in self.desired.repo.list_desired().items():
            if app_id not in installed:
                continue
            f = self.desired.finding(app_id)
            entry = self.gw.catalog.get(app_id)
            latest = (entry.manifest.get("metadata") or {}).get("version") if entry is not None else None
            if f is None:
                state = "unknown"
            elif f["drift"]:
                state = "needs_attention"
            else:
                state = "running" if f["observed"]["ready"] else "starting"
            nodes = (f or {}).get("observed", {}).get("nodes") or []
            out[app_id] = {
                "app": app_id, "node": d.target_node or (nodes[0] if len(nodes) == 1 else None), "state": state,
                "version": d.version, "update_available": bool(latest is not None and d.version is not None
                                                               and str(latest) != d.version),
                "risk": d.risk, "revision": d.revision, "drift": [x["kind"] for x in (f or {}).get("drift", [])],
                "updated_at": d.updated_at.isoformat(),
            }
        return out

    async def sync(self, nc, *, full: bool = False) -> None:
        """Write what changed since the last pass (everything when `full`) and delete what is gone."""
        kv = await nc.jetstream().key_value(BUCKET)
        if full:
            self._written.clear()
        recs = await asyncio.to_thread(self.records)
        for app_id, rec in recs.items():
            text = json.dumps(rec, sort_keys=True, separators=(",", ":"))
            if self._written.get(app_id) != text:
                await kv.put(app_id, text.encode())
                self._written[app_id] = text
        keys = set(self._written) | (await self._keys(kv) if full else set())
        for app_id in keys - set(recs):
            await kv.delete(app_id)
            self._written.pop(app_id, None)

    @staticmethod
    async def _keys(kv) -> set[str]:
        from nats.js.errors import NoKeysError

        try:
            return set(await kv.keys())
        except NoKeysError:
            return set()

    async def read(self, nc) -> list[dict]:
        """What a reader (phone, desktop, another machine) sees: every value in the bucket."""
        kv = await nc.jetstream().key_value(BUCKET)
        out = []
        for key in sorted(await self._keys(kv)):
            entry = await kv.get(key)
            if entry.value:
                out.append(json.loads(entry.value))
        return out

    async def run(self, bus, bucket_ready, interval_s: float = RETRY_S) -> None:
        """Keep the bucket current while NATS is up; a new connection or a reconnect writes everything."""
        seen = None
        while True:
            nc = bus.nc if bus.connected else None
            if nc is not None and bucket_ready():
                key = (id(nc), (getattr(nc, "stats", None) or {}).get("reconnects", 0))
                try:
                    await self.sync(nc, full=key != seen)
                    seen, self.state, self.reason = key, "ready", ""
                except Exception as exc:  # NATS answered but refused, or the link dropped: retry
                    seen, self.state, self.reason = None, "error", f"{exc.__class__.__name__}: {exc}"[:300]
                    log.warning("apps bucket not synced (%s); retrying", self.reason)
            elif self.state == "ready":
                self.state, self.reason = "pending", "waiting for NATS and the apps bucket"
            await asyncio.sleep(interval_s)
