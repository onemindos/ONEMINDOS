# SPDX-License-Identifier: Apache-2.0
"""OneFleet: one list of everything that joined this OneMind (founder app list, 2026-12-06).

Machines (the hub and the worker and leaf nodes that send heartbeats), virtual machines, phones and app installs,
people's devices on the mesh and the devices an integration registered each already have their own route. This
module only joins them into one view for the OneFleet app, `onemind fleet` and the `get_fleet` MCP read tool:

- health in one vocabulary (online, stale, offline, unknown), from what each source reports;
- the OS version, update state and the active staged rollout's state for every machine (rollouts.py, #1732);
- the position when the source knows one (a phone that shares it, a device's last fix);
- the actions the API already offers for that member, described so a client can file them unchanged.

Nothing here changes anything. Every action listed is filed through its own existing route: a request
(`POST /v1/actions`) waits in Approvals for an owner; a direct route (removing a device) is the same call the
device's own screen makes, with the same checks. Actions are listed for owners only; everyone else sees the list
without them, and an agent asks through request_action like everywhere else (AI never actuates without approval).
A source that is not running on this box is left out and named in `sources`, never shown as empty-and-fine.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from .auth import Principal

Health = Literal["online", "stale", "offline", "unknown"]
Kind = Literal["hub", "node", "vm", "phone", "app_device", "mesh_device", "integration_device"]


class FleetLocation(BaseModel):
    latitude: float
    longitude: float
    accuracy_m: float | None = None
    source: str = Field(description="where the position comes from: phone, device")


class FleetOS(BaseModel):
    version: str | None
    channel: str | None
    update_state: str | None
    available_version: str | None


class FleetRollout(BaseModel):
    id: str
    version: str | None
    state: str = Field(description="this member's state in the active rollout: waiting | offered | succeeded | failed")


class FleetAction(BaseModel):
    """One thing the API already offers for this member. `kind` request: POST /v1/actions with `type` and `params`
    (waits for an owner's approval). `kind` direct: call `method` `path` (with `body`). `confirm`: the field the owner
    must type (a machine's name before it is deleted)."""

    id: str
    label: str
    kind: Literal["request", "direct"]
    type: str | None = None
    params: dict[str, Any] | None = None
    method: str | None = None
    path: str | None = None
    body: dict[str, Any] | None = None
    confirm: str | None = None


class FleetMember(BaseModel):
    id: str = Field(description="kind-prefixed, unique in this list, e.g. node:abc, vm:web, phone:mdv_…")
    kind: Kind
    name: str
    role: str | None = Field(default=None, description="hub | worker | leaf for machines; the device type otherwise")
    health: Health
    last_seen: str | None = None
    detail: str | None = Field(default=None, description="board, architecture, integration or owner, as reported")
    os: FleetOS | None = None
    rollout: FleetRollout | None = None
    location: FleetLocation | None = None
    actions: list[FleetAction] = []


class FleetSource(BaseModel):
    name: str
    state: Literal["ok", "off", "unavailable", "not_allowed"]


class FleetView(BaseModel):
    """GET /v1/fleet."""

    members: list[FleetMember]
    counts: dict[str, int] = Field(description="members per kind, plus online")
    versions: list[dict[str, Any]] = Field(description="OS versions in use and how many machines run each")
    active_rollout_id: str | None
    sources: list[FleetSource]


def _text(v: object, n: int = 128) -> str | None:
    return v[:n] if isinstance(v, str) and v else None


def _health(v: object) -> Health:
    return v if v in ("online", "stale", "offline") else "unknown"  # type: ignore[return-value]


def _num(v: object) -> float | None:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


class FleetService:
    """Reads the other services on app.state per call (their routers may register after this one)."""

    def __init__(self, state: Any, gw: Any):
        self.state, self.gw = state, gw

    def _svc(self, name: str) -> Any:
        return getattr(self.state, name, None)

    # ---- machines with heartbeats ---------------------------------------------------------------
    def _machines(self, owner: bool, sources: list[dict]) -> tuple[list[dict], list[dict], str | None]:
        rollouts = self._svc("rollouts")
        fleet = rollouts.fleet() if rollouts is not None else None
        sources.append({"name": "rollouts", "state": "ok" if rollouts is not None else "unavailable"})
        by_node = {m["node_id"]: m for m in (fleet or {}).get("machines", [])}
        active_id = (fleet or {}).get("active_rollout_id")
        active = rollouts.repo.get(active_id) if rollouts is not None and active_id else None
        hub_id = self.gw.settings.node_id
        out = []
        for n in self.gw.registry.list():
            node_id = n["node_id"]
            hub = node_id == hub_id
            v = by_node.get(node_id) or {}
            os_ = FleetOS(version=v.get("version"), channel=v.get("channel"), update_state=v.get("update_state"),
                          available_version=v.get("available_version")) if v.get("updatable") else None
            rollout = None
            if active is not None:
                nodes = active.get("nodes") or []
                mine = nodes.get(node_id) if isinstance(nodes, dict) else \
                    next((x for x in nodes if isinstance(x, dict) and x.get("node_id") == node_id), None)
                if isinstance(mine, dict) and isinstance(mine.get("state"), str):
                    rollout = FleetRollout(id=active["id"], version=_text(active.get("version"), 64), state=mine["state"])
            actions: list[FleetAction] = []
            if owner and os_ and os_.available_version and os_.available_version != os_.version:
                actions.append(FleetAction(id="os.update.install", label=f"Update to {os_.available_version}",
                                           kind="request", type="os.update.install",
                                           params={"node_id": node_id, "version": os_.available_version}))
            if owner and hub:
                actions.append(FleetAction(id="system.restart", label="Restart the box", kind="direct", method="POST",
                                           path="/v1/system/actions", body={"type": "system.restart"}))
            detail = " · ".join(x for x in (_text(n.get("board"), 64), _text(n.get("arch"), 32)) if x) or None
            out.append(FleetMember(
                id=f"node:{node_id}", kind="hub" if hub else "node", name=_text(n.get("hostname")) or node_id,
                role="hub" if hub else (_text(n.get("role"), 16) or "worker"), health=_health(n.get("status")),
                last_seen=n.get("last_seen"), detail=detail, os=os_, rollout=rollout, actions=actions,
            ).model_dump(mode="json"))
        versions = (fleet or {}).get("versions", [])
        return out, versions, active_id

    # ---- virtual machines ----------------------------------------------------------------------
    def _vms(self, owner: bool, sources: list[dict]) -> list[dict]:
        svc = self._svc("machines")
        if svc is None:
            sources.append({"name": "machines", "state": "unavailable"})
            return []
        sources.append({"name": "machines", "state": "ok"})
        out = []
        for row in svc.repo.all():
            name, state = row["name"], row.get("state")
            health: Health = "online" if state == "running" else "offline" if state in ("stopped", "failed") else "unknown"
            actions: list[FleetAction] = []
            if owner:
                ref = {"name": name}
                if state == "stopped":
                    actions.append(FleetAction(id="machine.start", label="Start", kind="request", type="machine.start", params=ref))
                if state == "running":
                    actions.append(FleetAction(id="machine.restart", label="Restart", kind="request", type="machine.restart", params=ref))
                    actions.append(FleetAction(id="machine.stop", label="Stop", kind="request", type="machine.stop", params=ref))
                if state in ("running", "stopped", "failed"):
                    actions.append(FleetAction(id="machine.delete", label="Delete", kind="request", type="machine.delete",
                                               params={"name": name, "confirm": ""}, confirm="confirm"))
            size = f"{row['cpus']} CPU · {row['ram_mb']} MB" if row.get("cpus") and row.get("ram_mb") else None
            detail = " · ".join(x for x in (_text(state, 32), size, _text(row.get("node_id"), 64)) if x) or None
            out.append(FleetMember(id=f"vm:{name}", kind="vm", name=name, role="vm", health=health, detail=detail,
                                   last_seen=row.get("updated_at") if isinstance(row.get("updated_at"), str) else None,
                                   actions=actions).model_dump(mode="json"))
        return out

    # ---- phones and app installs (the caller's own) ----------------------------------------------
    def _devices(self, ctx: Any, p: Principal, sources: list[dict]) -> list[dict]:
        if p.kind != "person" or ctx is None or getattr(ctx, "session", None) is None or getattr(ctx, "user", None) is None:
            sources.append({"name": "my_devices", "state": "not_allowed"})
            return []
        mine = self._svc("my_devices")
        phones = self._svc("phone_nodes")
        listed: list[dict] = []
        if mine is not None:
            try:
                listed = mine.list(ctx, p)["devices"]
                sources.append({"name": "my_devices", "state": "ok"})
            except Exception:  # noqa: BLE001 - a source that refuses is reported, not fatal
                sources.append({"name": "my_devices", "state": "unavailable"})
        reports = {n.id: n for n in phones.list(ctx.user.id)} if phones is not None and p.is_owner else {}
        out, seen = [], set()
        for d in listed:
            phone = reports.get(d["id"])
            seen.add(d["id"])
            actions = [] if d.get("current") else [FleetAction(
                id="device.remove", label="Remove this device", kind="direct", method="DELETE",
                path=f"/v1/me/devices/{d['id']}")]
            out.append(self._phone_member(d["id"], d.get("label") or "A device", d.get("kind"), phone,
                                          d.get("last_seen_at"), actions, current=bool(d.get("current"))))
        for pid, phone in reports.items():
            if pid not in seen:
                out.append(self._phone_member(pid, phone.label, "phone", phone, phone.last_seen, []))
        return out

    @staticmethod
    def _phone_member(dev_id: str, label: str, kind: str | None, phone: Any, last_seen: str | None,
                      actions: list[FleetAction], current: bool = False) -> dict:
        location = None
        health: Health = "unknown"
        detail = "this device" if current else None
        if phone is not None:
            health = _health(phone.status)
            last_seen = phone.last_seen
            if phone.position is not None:
                location = FleetLocation(latitude=phone.position.latitude, longitude=phone.position.longitude,
                                         accuracy_m=phone.position.accuracy_m, source="phone")
            if phone.battery_pct is not None:
                detail = f"battery {phone.battery_pct} %" + (" · this device" if current else "")
        return FleetMember(id=f"phone:{dev_id}" if phone is not None or kind == "phone" else f"app:{dev_id}",
                           kind="phone" if phone is not None or kind == "phone" else "app_device", name=label,
                           role=kind or None, health=health, last_seen=last_seen, detail=detail, location=location,
                           actions=actions).model_dump(mode="json")

    # ---- people's devices on the mesh ----------------------------------------------------------
    def _mesh(self, p: Principal, sources: list[dict]) -> list[dict]:
        svc = self._svc("mesh_devices")
        if svc is None:
            sources.append({"name": "mesh", "state": "unavailable"})
            return []
        view = svc.list_devices(p)
        if view.get("mesh") == "off":
            sources.append({"name": "mesh", "state": "off"})
            return []
        sources.append({"name": "mesh", "state": "ok" if view.get("control") == "up" else "unavailable"})
        out = []
        for d in view.get("devices", []):
            actions = [FleetAction(id="mesh.remove", label="Take off the mesh", kind="direct", method="DELETE",
                                   path=f"/v1/mesh/devices/{d['id']}")] if p.kind == "person" and (p.is_owner or d.get("mine")) else []
            out.append(FleetMember(id=f"mesh:{d['id']}", kind="mesh_device", name=d.get("label") or d["id"],
                                   role="mesh", health="online" if d.get("online") else "offline",
                                   detail=f"belongs to {d['person_id']}" if d.get("person_id") else None,
                                   actions=actions).model_dump(mode="json"))
        return out

    # ---- devices integrations registered -------------------------------------------------------
    def _integration_devices(self, p: Principal, sources: list[dict]) -> list[dict]:
        svc = self._svc("integrations")
        if svc is None:
            sources.append({"name": "integration_devices", "state": "unavailable"})
            return []
        if not svc.may_read(p):
            sources.append({"name": "integration_devices", "state": "not_allowed"})
            return []
        sources.append({"name": "integration_devices", "state": "ok"})
        out = []
        for d in svc.devices():
            pos = d.get("position") or None
            lat, lon = (_num(pos.get("lat")), _num(pos.get("lon"))) if isinstance(pos, dict) else (None, None)
            location = FleetLocation(latitude=lat, longitude=lon, accuracy_m=_num(pos.get("accuracy_m")), source="device") \
                if lat is not None and lon is not None else None
            state = d.get("state")
            health: Health = "online" if state == "online" else "offline" if state == "offline" else "unknown"
            actions = [FleetAction(id="device.remove", label="Remove this device", kind="direct", method="DELETE",
                                   path=f"/v1/integration-devices/{d['id']}")] if p.is_owner else []
            detail = " · ".join(x for x in (_text(d.get("integration"), 64), "simulated" if d.get("simulated") else None) if x) or None
            out.append(FleetMember(id=f"device:{d['id']}", kind="integration_device", name=d.get("name") or d["id"],
                                   role=_text(d.get("type"), 64), health=health, last_seen=d.get("last_seen"),
                                   detail=detail, location=location, actions=actions).model_dump(mode="json"))
        return out

    # ---- the view ------------------------------------------------------------------------------
    def view(self, p: Principal, ctx: Any = None) -> dict:
        owner = p.kind == "person" and p.is_owner
        sources: list[dict] = []
        machines, versions, active = self._machines(owner, sources)
        members = machines + self._vms(owner, sources) + self._devices(ctx, p, sources) + self._mesh(p, sources) \
            + self._integration_devices(p, sources)
        counts: dict[str, int] = {}
        for m in members:
            counts[m["kind"]] = counts.get(m["kind"], 0) + 1
        counts["online"] = sum(1 for m in members if m["health"] == "online")
        counts["total"] = len(members)
        return FleetView(members=members, counts=counts, versions=versions, active_rollout_id=active,
                         sources=sources).model_dump(mode="json")
