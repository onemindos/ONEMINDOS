# SPDX-License-Identifier: Apache-2.0
"""The one device registry: queries, the bridge projection and the data migration (devices.py has the shapes).

**Bridge projection.** The bridge intake keeps the latest value of every field (bridges_latest, the record of
what the integration said). After each accepted `asset` `device` value it calls `sync_bridge_device`, which
rebuilds that device's identity, state, battery and position from those latest values (the rules lane J1
read them with) and writes them into the device's registry row. Rebuilding from the latest values, not
applying one event, makes it idempotent: running it twice changes nothing.

**Data migration.** `reconcile` runs at gateway start, after the schema migration. It brings rows the J3 door
wrote before the registry was one (no `source`, approved commands under `commands`) to the one record shape,
then projects every device the bridge intake already holds, so the devices J1 read straight from
bridges_latest appear in the table. It is idempotent: a second run finds nothing to change.

**Who sees what.** A device only the bridge knows (source `bridge`) is shown while its integration is
installed and running, as J1 showed it; a device registered at the door stays until an owner removes it.
"""

from __future__ import annotations

import logging
from datetime import datetime

from sqlalchemy import select

from ..bridges import BridgeLatestRow, BridgeRepository
from ..integrations import ASSET_CLASS, STATES, is_integration, problems
from ..ledger import iso
from .devices import DeviceRecord, IntegrationDevice, IntegrationDeviceRow, record_of, to_device, to_view, with_trail

log = logging.getLogger("onemind.integration_devices")

# The fields a bridge device owns; a device only the bridge knows takes these defaults for what it never sent.
_BRIDGE_DEFAULTS = {"type": None, "simulated": False, "capabilities": [], "actuate": [], "state": None,
                    "battery": None, "fix": None, "last_seen": None}


def from_bridge(rows: list[BridgeLatestRow]) -> dict:
    """What the latest values of one device say, only the fields that fit the contract (lane J1's rules)."""
    found: dict = {}
    for row in rows:
        dp = row.datapoint
        if row.kind != "asset" or row.name != ASSET_CLASS or not isinstance(dp, dict):
            continue
        if dp.get("quality") == "simulated":
            found["simulated"] = True
        if dp.get("time"):
            found["last_seen"] = max(found.get("last_seen") or "", dp["time"])
        value = dp.get("value")
        if row.field == "identity" and not problems("device", value):
            found |= {"type": value["type"], "name": value["name"], "capabilities": list(value.get("capabilities", [])),
                      "actuate": list(value.get("commands", []))}
            if value.get("simulator"):
                found["simulated"] = True
        elif row.field == "state" and value in STATES:
            found["state"] = value
        elif row.field == "battery" and type(value) in (int, float) and 0 <= value <= 100:
            found["battery"] = value
        elif row.field == "position" and isinstance(dp.get("position"), dict):
            pos = dp["position"]
            if type(pos.get("lat")) in (int, float) and type(pos.get("lon")) in (int, float):
                found["fix"] = {"lat": pos["lat"], "lon": pos["lon"], "alt": pos.get("alt_m"),
                                "heading": pos.get("heading_deg"), "speed": None, "accuracy": pos.get("accuracy_m"),
                                "at": dp.get("time")}
    return found


def _bridge_rows(s, app_id: str | None = None, entity: str | None = None):
    q = select(BridgeLatestRow).where(BridgeLatestRow.kind == "asset", BridgeLatestRow.name == ASSET_CLASS,
                                      BridgeLatestRow.datapoint.is_not(None))
    if app_id is not None:
        q = q.where(BridgeLatestRow.app_id == app_id, BridgeLatestRow.entity == entity)
    return list(s.scalars(q))


def _merge(s, app_id: str, entity: str, rows: list[BridgeLatestRow], now: datetime) -> str:
    """Write one bridge device into its registry row: 'created', 'updated', 'same' or 'conflict'."""
    found = from_bridge(rows)
    row = s.get(IntegrationDeviceRow, entity)
    if row is None:
        record = {**DeviceRecord(name=entity, integration_id=app_id, source="bridge").model_dump(), **found}
        s.add(IntegrationDeviceRow(id=entity, record=with_trail(record, found.get("fix")), updated_at=now))
        return "created"
    current = record_of(row).model_dump()
    if current["integration_id"] != app_id:
        return "conflict"  # another integration registered this id at the door; it keeps it
    if current["source"] == "bridge":  # the bridge is the only source: its values replace, as J1 recomputed them
        record = {**current, **_BRIDGE_DEFAULTS, "name": entity, **found}
    else:  # registered at the door too: the bridge adds what it knows, never blanks a door value
        record = {**current, **found, "simulated": current["simulated"] or found.get("simulated", False)}
    record = with_trail(record, found.get("fix"))
    if record == row.record:
        return "same"
    row.record, row.updated_at = record, now
    return "updated"


def sync_bridge_device(db, app_id: str, entity: str, now: datetime) -> str:
    """Project one device from the bridge's latest values into the registry (called by the bridge intake)."""
    with db.session.begin() as s:
        rows = _bridge_rows(s, app_id, entity)
        if not rows:
            return "same"
        outcome = _merge(s, app_id, entity, rows, now)
    if outcome == "conflict":
        log.warning("bridge %s device %s: the id belongs to another integration's device; not merged", app_id, entity)
    return outcome


def normalize_door_record(record: dict, updated_at: datetime) -> dict:
    """A row the J3 door wrote before the registry was one: approved commands were under `commands`."""
    out = {k: v for k, v in record.items() if k != "commands"}
    old = record.get("commands")
    if "outbox" not in out:
        out["outbox"] = [c for c in old if isinstance(c, dict)] if isinstance(old, list) else []
    out["source"] = "door"
    out.setdefault("last_seen", (record.get("fix") or {}).get("at") or iso(updated_at))
    return DeviceRecord.model_validate(out).model_dump()


def reconcile(db, now: datetime) -> dict[str, int]:
    """The data migration (module docstring). Returns how many rows each part changed; idempotent."""
    counts = {"door_rows": 0, "created": 0, "updated": 0, "same": 0, "conflict": 0}
    with db.session.begin() as s:
        for row in s.scalars(select(IntegrationDeviceRow)):
            if "source" not in row.record:
                row.record = normalize_door_record(row.record, row.updated_at)
                counts["door_rows"] += 1
        by_device: dict[tuple[str, str], list[BridgeLatestRow]] = {}
        for r in _bridge_rows(s):
            by_device.setdefault((r.app_id, r.entity), []).append(r)
        for (app_id, entity), rows in sorted(by_device.items()):
            counts[_merge(s, app_id, entity, rows, now)] += 1
    if counts["door_rows"] or counts["created"] or counts["updated"] or counts["conflict"]:
        log.info("device registry reconciled: %s", counts)
    return counts


class Registry:
    """The one registry both doors and every reader use (app.state.device_registry)."""

    def __init__(self, gw):
        self.gw = gw
        self.bridges = BridgeRepository(gw.db)
        reconcile(gw.db, gw.clock())

    def running(self) -> dict[str, dict]:
        """Installed, running integrations by app id (a stopped or removed one is left out)."""
        out = {}
        for app_id, manifest in self.bridges.installs().items():
            state = self.gw.repo.get_app_state(app_id)
            if state is not None and state.status == "installed" and is_integration(manifest):
                out[app_id] = manifest
        return out

    def rows(self) -> list[IntegrationDeviceRow]:
        """Every device a reader may be shown, by id."""
        running = set(self.running())
        with self.gw.db.session() as s:
            rows = list(s.scalars(select(IntegrationDeviceRow).order_by(IntegrationDeviceRow.id)))
        return [r for r in rows if r.record.get("source") != "bridge" or r.record.get("integration_id") in running]

    def devices(self) -> list[IntegrationDevice]:
        """The J3 view of every shown device that has a type."""
        return [d for r in self.rows() if (d := to_device(r)) is not None]

    def views(self) -> list[dict]:
        """The J1 view of every shown device, by integration then id."""
        return sorted((to_view(r) for r in self.rows()), key=lambda d: (d["integration"], d["id"]))

    def identity(self, app_id: str, device_id: str) -> dict | None:
        """The contract identity of a device of `app_id` (type, name and its declared actuate commands)."""
        with self.gw.db.session() as s:
            row = s.get(IntegrationDeviceRow, device_id)
        if row is None:
            return None
        r = record_of(row)
        if r.integration_id != app_id or r.type is None:
            return None
        return {"type": r.type, "name": r.name, "commands": r.actuate}


def shared(app, gw) -> Registry:
    """The registry instance of this app; the first router to ask creates it (and runs the migration once)."""
    reg = getattr(app.state, "device_registry", None)
    if reg is None:
        reg = app.state.device_registry = Registry(gw)
    return reg
