# SPDX-License-Identifier: Apache-2.0
"""People's phones and laptops on the mesh: the `mesh.device.add` action (NETWORKING.md §5.5, §15).

A device is a user-owned Headscale node (user `person-<id>`, never tagged), so adding one adds reach to
the box. That makes it an action, end to end through the one approval path:

1. request: an owner for any household person who may hold mesh devices (owner, adult, guest), or an
   adult for their own device only (POST /v1/mesh/devices, POST /v1/actions, `onemind mesh device add`,
   the dashboard's Network > Mesh "Add a device"). Agents, automations and policies never request it.
2. plan: what is added, for whom, and that the key is single use, 10 minutes, shown once.
3. approval: owner only, risk `sensitive`, so no standing approval ever covers it and the identity
   verification table asks for the owner's step-up like any other sensitive approval.
4. run: MeshService mints a single-use 10-minute untagged key in the person's own Headscale user
   (method auth_key: Android, laptops), or approves a pending web registration by its auth id (method
   register: iOS). Then the access policy is pushed again so the person's group reaches the hub.
5. hand-off: the key is kept only in this process's memory (KeyLocker) for the person who asked, who
   collects it once (POST /v1/mesh/devices/key). It is never in the action result, the ledger, the
   audit log or a log line; a restart forgets it, and Headscale expires it after 10 minutes anyway.
6. revoke: an unused key can be expired early (DELETE /v1/mesh/devices/key/{action_id}); a device is
   removed with DELETE /v1/mesh/devices/{id} (owner, or the device's own person). Removal only reduces
   reach, so it is audited but is not an action (§5.5).

The three write routes after filing (collect, revoke, remove) take an Idempotency-Key header like every
other write. A repeat with the same key does nothing new: a revoke or a removal answers 204 again, and a
collection answers 409 mesh_key_collected, never the key a second time (Replays keeps the outcome, never
a secret).
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .actions import FeatureAction
from .auth import Principal
from .errors import ApiError
from .executors import ExecResult
from .jsonbody import JsonBody
from .ledger import Action, utc
from .mesh import (
    AUTH_ID_RE, DEVICE_KEY_TTL, HS_ID_RE, PERSON_GROUPS, HeadscaleError, MeshNode, MeshPerson, MeshRefused,
    MeshService, MintedKey, person_user,
)

log = logging.getLogger("onemind.mesh")

ACTION = "mesh.device.add"
PERSON_PREFIX = "person-"
# Letters, digits, spaces and a little punctuation: the label is shown on approval cards and lists.
LABEL_PATTERN = r"^[\w][\w .'()-]{0,39}$"
NOT_ON = ("The mesh is not on, so no phone or laptop can join it yet. Turn it on first: "
          "onemind mesh settings --provider headscale --enable (owner only).")


class MeshDeviceAddParams(BaseModel):
    """The parameters of a mesh.device.add request (contract §12.22). Never a secret: they are audited."""

    model_config = ConfigDict(extra="forbid")
    person_id: str = Field(min_length=1, max_length=56, description="The OneMind person who will own the device")
    method: Literal["auth_key", "register"] = Field(
        default="auth_key",
        description="auth_key: the box mints a one-time key the device signs in with (Android, laptops); "
                    "register: approve the registration a device shows by its auth id (iOS)")
    auth_id: str | None = Field(default=None, min_length=8, max_length=128, pattern=AUTH_ID_RE.pattern,
                                description="The id Headscale's registration page shows on the device (register only)")
    label: str = Field(min_length=1, max_length=40, pattern=LABEL_PATTERN, description="A name for the device, e.g. Pixel")

    @model_validator(mode="after")
    def _auth_id_fits_method(self):
        if self.method == "register" and not self.auth_id:
            raise ValueError("method register needs auth_id, the id the device's registration page shows")
        if self.method == "auth_key" and self.auth_id is not None:
            raise ValueError("auth_id is only for method register")
        return self


class MeshDeviceAddBody(JsonBody):
    """POST /v1/mesh/devices. person_id defaults to the caller; an adult may only name themselves."""

    model_config = ConfigDict(extra="forbid")
    person_id: str | None = Field(default=None, min_length=1, max_length=56)
    method: Literal["auth_key", "register"] = "auth_key"
    auth_id: str | None = Field(default=None, min_length=8, max_length=128, pattern=AUTH_ID_RE.pattern)
    label: str = Field(min_length=1, max_length=40, pattern=LABEL_PATTERN)
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=200)


class MeshDevice(BaseModel):
    id: str = Field(description="Headscale's node id")
    label: str = Field(description="The name the device gave itself")
    person_id: str = Field(description="The OneMind person the device belongs to")
    online: bool
    mine: bool = Field(description="The device belongs to the caller")


class MeshPendingKey(BaseModel):
    action_id: str
    label: str
    expires_at: str


class MeshDeviceList(BaseModel):
    """GET /v1/mesh/devices: an owner sees every person's devices, anyone else only their own."""

    mesh: Literal["on", "off"]
    control: Literal["up", "down", "off"]
    devices: list[MeshDevice]
    pending_keys: list[MeshPendingKey] = Field(
        description="Approved keys waiting for the caller to collect them once")


class MeshKeyCollect(JsonBody):
    model_config = ConfigDict(extra="forbid")
    action_id: str = Field(min_length=1, max_length=64)


class MeshDeviceKey(BaseModel):
    """The one-time answer of POST /v1/mesh/devices/key. Shown once; the box keeps no copy."""

    action_id: str
    label: str
    user: str = Field(description="The Headscale user the device joins as (person-<id>)")
    control_url: str = Field(description="The server to enter in the Tailscale app (custom coordination server)")
    auth_key: str = Field(description="Single use; expires at expires_at")
    expires_at: str


@dataclass(frozen=True)
class _Held:
    requester: str
    label: str
    control_url: str
    minted: MintedKey
    expires: datetime


class KeyLocker:
    """Approved device keys waiting for their one collection. In memory only, never persisted."""

    def __init__(self, clock: Callable[[], datetime]):
        self.clock = clock
        self._held: dict[str, _Held] = {}
        self._lock = threading.Lock()

    def _sweep(self) -> None:
        now = utc(self.clock())
        for aid in [a for a, h in self._held.items() if h.expires <= now]:
            del self._held[aid]  # Headscale refuses the key past its expiration on its own

    def put(self, action_id: str, held: _Held) -> None:
        with self._lock:
            self._sweep()
            self._held[action_id] = held

    def peek(self, action_id: str) -> _Held | None:
        with self._lock:
            self._sweep()
            return self._held.get(action_id)

    def pop(self, action_id: str) -> _Held | None:
        with self._lock:
            self._sweep()
            return self._held.pop(action_id, None)

    def waiting_for(self, requester: str) -> list[tuple[str, _Held]]:
        with self._lock:
            self._sweep()
            return sorted(((a, h) for a, h in self._held.items() if h.requester == requester), key=lambda x: x[1].expires)


REPLAY_TTL = timedelta(hours=24)
REPLAY_MAX = 512


class Replays:
    """What a write with an Idempotency-Key did, so a repeat answers the same without acting again. It holds
    the route, the target and the outcome only, never a key; in memory, like the keys themselves."""

    def __init__(self, clock: Callable[[], datetime]):
        self.clock = clock
        self._seen: dict[tuple[str, str, str], tuple[str, datetime]] = {}
        self._lock = threading.Lock()

    def check(self, p: Principal, route: str, idem: str | None, target: str) -> bool:
        """True when this caller already did exactly this with this key; 409 when the key was used for
        another target. False when it is new (or there is no key)."""
        if idem is None:
            return False
        with self._lock:
            now = utc(self.clock())
            for k in [k for k, (_, at) in self._seen.items() if at + REPLAY_TTL <= now]:
                del self._seen[k]
            hit = self._seen.get((p.id, route, idem))
        if hit is None:
            return False
        if hit[0] != target:
            raise ApiError(409, "conflict", "This Idempotency-Key was already used for a different "
                           "request; send a new key.", reason="idempotency_key_reused")
        return True

    def done(self, p: Principal, route: str, idem: str | None, target: str) -> None:
        if idem is None:
            return
        with self._lock:
            if len(self._seen) >= REPLAY_MAX:  # the oldest go first; a lost entry only turns a repeat into a 404
                for k in sorted(self._seen, key=lambda k: self._seen[k][1])[: REPLAY_MAX // 4]:
                    del self._seen[k]
            self._seen[(p.id, route, idem)] = (target, utc(self.clock()))


def _iso(dt: datetime) -> str:
    return utc(dt).isoformat().replace("+00:00", "Z")


class MeshDevices:
    """Registers mesh.device.add and serves the device routes. `mesh` is read on every call: the owner
    can turn the mesh on or off at any time (routers/net.py apply())."""

    def __init__(self, gw, mesh: Callable[[], MeshService | None], control_url: Callable[[], str],
                 people: Callable[[], dict[str, str]],
                 owner_devices: Callable[[], list[MeshPerson]] | None = None):
        self.gw = gw
        self.owner_devices = owner_devices  # G10: owners whose own app devices joined via /v1/mesh/device-keys
        self.mesh = mesh
        self.control_url = control_url
        self.people = people
        self.locker = KeyLocker(gw.clock)
        self.replays = Replays(gw.clock)
        gw.actions.register_type(ACTION, FeatureAction(
            "sensitive", self._run, frozenset({"person"}), check=self._recheck, params_model=MeshDeviceAddParams,
            check_request=self.check_request, plan_for=self._plan, person_roles=frozenset({"adult"}),
        ))

    # ---- who may ask, and the plan --------------------------------------------------------------
    def _deny(self, p: Principal, what: str) -> ApiError:
        return self.gw.actions._deny(p, what)

    def _role_of(self, person_id: str) -> str | None:
        return self.people().get(person_id)

    def check_request(self, params: dict, p: Principal) -> None:
        """Raises ApiError unless `p` may ask for this device now. Runs before anything is filed."""
        if not p.is_owner:
            if p.kind != "person" or p.role != "adult" or params.get("person_id") != p.id:
                raise self._deny(p, "add a device to the mesh for someone else (an adult adds only their own)")
        try:
            person_user(str(params.get("person_id", "")))
        except MeshRefused:
            raise ApiError(422, "conflict", "person_id is not a OneMind person id", reason="bad_person") from None
        if self._role_of(params["person_id"]) not in PERSON_GROUPS:
            raise ApiError(409, "conflict", "That person has no household account that may hold mesh devices.",
                           reason="mesh_person_unknown")
        if self.mesh() is None:
            raise ApiError(409, "conflict", NOT_ON, reason="mesh_off")

    def _recheck(self, a: Action) -> str | None:
        if self.mesh() is None:
            return NOT_ON
        if self._role_of(a.params.get("person_id", "")) not in PERSON_GROUPS:
            return "The person this device is for no longer has a household account that may hold mesh devices."
        requester = str(a.requested_by.get("id", ""))
        role = self._role_of(requester)
        if role != "owner" and not (role == "adult" and requester == a.params.get("person_id")):
            return "The person who asked may no longer add this device (their household role changed)."
        return None

    def _plan(self, params: dict) -> dict:
        who = params["person_id"]
        if params.get("method") == "register":
            how = (f"Approve the registration with auth id {params['auth_id']} that the device shows, as a device "
                   f"of {who}.")
        else:
            how = (f"Mint one key for {who}: single use, valid {int(DEVICE_KEY_TTL.total_seconds() // 60)} minutes, "
                   "shown once to the person who asked and never stored by the box.")
        return {
            "summary": f"Add the device \"{params['label']}\" to the mesh for {who}.",
            "steps": [how, f"The device joins as Headscale user {person_user(who)}, untagged, and reaches only this "
                           "box's port 443 (the dashboard and apps). It can be removed at any time."],
        }

    # ---- after the owner approved --------------------------------------------------------------
    def _run(self, a: Action, finish: Callable[[ExecResult], None]) -> None:
        svc = self.mesh()
        if svc is None:
            finish(ExecResult("failed", "The mesh was turned off before the device could be added."))
            return
        # run() is handed the row as it was filed; MeshService checks the stored decision (who approved, and
        # that it is approved now), so read the action back from the ledger.
        a = self.gw.actions.repo.get(a.id) or a
        label = a.params["label"]
        try:
            if a.params.get("method") == "register":
                node = svc.register_device(a)
                steps = [{"step": "mesh.device.registered", "mesh_node_id": node.id}]
                message = f"{label} joined the mesh."
            else:
                minted = svc.mint_device_key(a)
                expires = utc(self.gw.clock()) + DEVICE_KEY_TTL
                self.locker.put(a.id, _Held(requester=str(a.requested_by.get("id")), label=label,
                                            control_url=self.control_url(), minted=minted, expires=expires))
                steps = [{"step": "mesh.key.minted", "key_id": minted.key_id, "user": minted.user,
                          "expires_at": _iso(expires)}]
                message = (f"A one-time key for {label} is ready. The person who asked collects it once in the "
                           "dashboard (Network > Mesh) or with: onemind mesh device key " + a.id)
        except (MeshRefused, HeadscaleError) as exc:
            reason = exc.message if isinstance(exc, HeadscaleError) else str(exc)
            finish(ExecResult("failed", f"The device could not be added: {reason}"[:500]))
            return
        policy = self.push_policy(svc, action_id=a.id)
        steps.append({"step": "mesh.policy", "applied": policy is not None})
        if policy is None:
            message += " The mesh access rules could not be updated, so the device may not reach the box yet."
        finish(ExecResult("succeeded", message, steps=steps))

    def mesh_people(self, svc: MeshService) -> list[MeshPerson]:
        """People with a Headscale user and a role that has a mesh group (§6.1), for the access policy."""
        users = {u.get("name") for u in svc.client.list_users()}
        out = []
        for pid, role in sorted(self.people().items()):
            if role not in PERSON_GROUPS:
                continue
            try:
                if person_user(pid) in users:
                    out.append(MeshPerson(id=pid, role=role))
            except MeshRefused:
                continue
        seen = {p.id for p in out}
        for extra in (self.owner_devices() if self.owner_devices is not None else []):
            if extra.id not in seen:  # G10: the owner's own app devices, user person-<mesh_person_id>
                out.append(extra)
                seen.add(extra.id)
        return out

    def push_policy(self, svc: MeshService, *, action_id: str | None = None) -> str | None:
        """Render the policy from the household and apply it; None when it was not applied (audited by
        MeshService when Headscale rejects it, logged otherwise)."""
        try:
            return svc.push_policy(self.mesh_people(svc), action_id=action_id)
        except Exception as exc:
            log.warning("mesh policy not applied: %s", exc.__class__.__name__ if not isinstance(exc, HeadscaleError) else exc)
            return None

    # ---- the routes ----------------------------------------------------------------------------
    def _people_by_user(self) -> dict[str, str]:
        out = {}
        for pid in self.people():
            try:
                out[person_user(pid)] = pid
            except MeshRefused:
                continue
        return out

    def _devices(self, svc: MeshService) -> list[MeshNode]:
        try:
            nodes = svc.client.list_nodes()
        except HeadscaleError:
            raise ApiError(503, "unavailable", "The mesh coordinator is not answering. Try again in a minute.",
                           reason="mesh_control_down") from None
        return [n for n in nodes if not n.tags and (n.user or "").startswith(PERSON_PREFIX)]

    def _mine(self, p: Principal, node: MeshNode) -> bool:
        if p.kind != "person":
            return False
        try:
            return node.user == person_user(p.id)
        except MeshRefused:
            return False

    def list_devices(self, p: Principal) -> dict:
        pending = [{"action_id": aid, "label": h.label, "expires_at": _iso(h.expires)}
                   for aid, h in self.locker.waiting_for(p.id)] if p.kind == "person" else []
        svc = self.mesh()
        if svc is None:
            return {"mesh": "off", "control": "off", "devices": [], "pending_keys": pending}
        by_user = self._people_by_user()
        try:
            nodes = self._devices(svc)
        except ApiError:
            return {"mesh": "on", "control": "down", "devices": [], "pending_keys": pending}
        rows = [{"id": n.id, "label": n.name, "person_id": by_user.get(n.user or "", (n.user or "")[len(PERSON_PREFIX):]),
                 "online": n.online, "mine": self._mine(p, n)}
                for n in nodes if p.is_owner or self._mine(p, n)]
        return {"mesh": "on", "control": "up", "devices": rows, "pending_keys": pending}

    def remove_device(self, p: Principal, device_id: str, idem: str | None = None) -> None:
        if p.kind != "person":  # an agent, plugin or automation never removes a person's device, whatever the mesh state
            raise self._deny(p, "remove a mesh device")
        if self.replays.check(p, "remove", idem, device_id):
            return  # this caller already removed it with this key
        svc = self.mesh()
        if svc is None:
            raise ApiError(409, "conflict", NOT_ON, reason="mesh_off")
        node = next((n for n in self._devices(svc) if n.id == device_id), None) if HS_ID_RE.match(device_id) else None
        if node is None:  # machines are removed as nodes (node.remove), never through this route
            raise ApiError(404, "not_found", "no such device on the mesh")
        if not (p.is_owner or self._mine(p, node)):
            raise self._deny(p, "remove another person's mesh device")
        who = "its owner" if self._mine(p, node) else "an owner"
        try:
            svc.remove_node(node.id, reason=f"device {node.name!r} removed by {who}", principal=p.as_dict())
        except HeadscaleError:
            raise ApiError(503, "unavailable", "The mesh coordinator is not answering. Try again in a minute.",
                           reason="mesh_control_down") from None
        self.replays.done(p, "remove", idem, device_id)

    def collect_key(self, p: Principal, action_id: str, idem: str | None = None) -> dict:
        """The key, once, to the person who asked. Nothing is written but an audit line without it."""
        if p.kind != "person":  # the key goes to the person who asked; no other kind may even probe for one
            raise self._deny(p, "collect a mesh key")
        if self.replays.check(p, "collect", idem, action_id):
            raise ApiError(409, "conflict", "You already collected this key; the box keeps no copy. If it was "
                           "lost, revoke it and ask again.", reason="mesh_key_collected")
        held = self.locker.peek(action_id)
        if held is None:
            raise ApiError(404, "not_found", "No key is waiting for this request: it was collected or revoked, it "
                           "expired, or the box restarted. Ask again.", reason="mesh_key_gone")
        if p.kind != "person" or p.id != held.requester:
            raise self._deny(p, "collect a mesh key someone else asked for")
        held = self.locker.pop(action_id)
        if held is None:  # collected concurrently
            raise ApiError(404, "not_found", "This key was already collected.", reason="mesh_key_gone")
        self.gw.audit.append("mesh.key.collected", p.as_dict(), action_id,
                             {"key_id": held.minted.key_id, "user": held.minted.user, "label": held.label})
        self.replays.done(p, "collect", idem, action_id)
        return {"action_id": action_id, "label": held.label, "user": held.minted.user, "control_url": held.control_url,
                "auth_key": held.minted.key, "expires_at": _iso(held.expires)}

    def revoke_key(self, p: Principal, action_id: str, idem: str | None = None) -> None:
        """Expire a key nobody used yet: the person who asked, or an owner."""
        if p.kind != "person":
            raise self._deny(p, "revoke a mesh key")
        if self.replays.check(p, "revoke", idem, action_id):
            return
        held = self.locker.peek(action_id)
        if held is None:
            raise ApiError(404, "not_found", "No key is waiting for this request.", reason="mesh_key_gone")
        if not (p.is_owner or (p.kind == "person" and p.id == held.requester)):
            raise self._deny(p, "revoke a mesh key someone else asked for")
        held = self.locker.pop(action_id)
        if held is None:
            raise ApiError(404, "not_found", "No key is waiting for this request.", reason="mesh_key_gone")
        self.replays.done(p, "revoke", idem, action_id)  # the key is out of the locker: done, whatever Headscale says
        svc = self.mesh()
        if svc is None:  # the key is gone from the box; Headscale expires it on its own within minutes
            self.gw.audit.append("mesh.key.dropped", p.as_dict(), action_id,
                                 {"key_id": held.minted.key_id, "reason": "revoked while the mesh is off"})
            return
        try:
            svc.expire_key(held.minted.key_id, reason="revoked before use", action_id=action_id, principal=p.as_dict())
        except (HeadscaleError, MeshRefused) as exc:
            self.gw.audit.append("mesh.key.dropped", p.as_dict(), action_id,
                                 {"key_id": held.minted.key_id, "reason": f"revoked; Headscale did not answer: "
                                  f"{exc.message if isinstance(exc, HeadscaleError) else exc}"[:300]})
