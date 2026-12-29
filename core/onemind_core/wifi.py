# SPDX-License-Identifier: Apache-2.0
"""Owner-approved Wi-Fi trials. Only the host service talks to NetworkManager."""

from __future__ import annotations

from datetime import datetime, timedelta
from threading import RLock, Timer
from unicodedata import category
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, ValidationError

from .actions import FeatureAction
from .auth import Principal
from .context import Gateway
from .errors import ApiError
from .executors import ExecResult
from .jsonbody import JsonBody
from .netchange import IFACE_RE, HostNetChangeClient, NetHostError

ACTION = "network.wifi.join"
TTL = timedelta(minutes=5)
PATH = "/v1/network/wifi"
Ap = Literal["open", "wpa-psk", "sae", "unsupported"]
Zone = Literal["home", "away"]


class WiFiNetwork(BaseModel):
    interface: str
    ap: str
    name: str
    strength: int
    security: Ap
    profile: str = ""
    zone: Zone | None = None
    connected: bool
    join_zones: list[Zone] = Field(default_factory=list)


class WiFiChange(BaseModel):
    action_id: str
    interface: str
    name: str
    address: str | None = None
    deadline: datetime
    zone: Zone
    can_keep: bool = False
    result: Literal["pending_confirmation", "connected", "connected_unsaved", "recovering", "rolled_back", "recovery_unverified", "connection_lost", "connection_unverified", "observing", "previous_verified"]


class WiFiView(BaseModel):
    available: bool = False
    can_join: bool = False
    recovery_pending: bool = False
    scan_fresh: bool | None = None
    message: str | None = None
    networks: list[WiFiNetwork] = Field(default_factory=list)
    change: WiFiChange | None = None


class WiFiJoin(JsonBody):
    model_config = ConfigDict(extra="forbid")
    interface: str = Field(pattern=IFACE_RE)
    ap: str = Field(pattern=r"^/org/freedesktop/NetworkManager/AccessPoint/[0-9]{1,12}$")
    name: str = Field(min_length=1, max_length=32)
    security: Literal["open", "wpa-psk", "sae"]
    profile: str = Field(default="", pattern=r"^(|/org/freedesktop/NetworkManager/Settings/[0-9]{1,12})$")
    zone: Zone
    password: SecretStr | None = Field(default=None, max_length=64)
    idempotency_key: str = Field(min_length=1, max_length=160)


class WiFiService:
    def __init__(self, gw: Gateway, host: HostNetChangeClient):
        self.gw, self.host = gw, host
        self.lock = RLock()
        self.last_rollback: str | None = None
        self.secrets: dict[str, tuple[SecretStr, Timer]] = {}
        gw.actions.register_type(ACTION, FeatureAction(
            "actuate", self.run, frozenset(), owner_passkey=True, background=True, check=self.check_approval,
            release=lambda action: self.drop_secret(action.id),
        ))

    def view(self, scan: bool = False) -> WiFiView:
        try:
            status, body = self.host._call("GET", PATH + ("?scan=true" if scan else ""), read=True)
            if status == 200:
                return WiFiView.model_validate(body)
        except (NetHostError, ValidationError):
            pass
        return WiFiView(message="Wi-Fi could not be read. Try again.")

    def drop_secret(self, action_id: str) -> SecretStr | None:
        with self.lock:
            saved = self.secrets.pop(action_id, None)
            if saved is None:
                return None
            saved[1].cancel()
            return saved[0]

    def check_target(self, interface: str, ap: str, name: str, security: str, zone: str, profile: str) -> None:
        view = self.view()
        if view.recovery_pending or (view.change is not None and view.change.result in
                                     ("pending_confirmation", "recovering", "observing", "recovery_unverified")):
            raise ApiError(409, "conflict", "The previous connection has not been verified.", reason="change_pending")
        if not view.can_join:
            raise ApiError(409, "conflict", view.message or "Wi-Fi cannot be changed here.", reason="wifi_unavailable")
        key = (interface, ap, name, security)
        found = next((n for n in view.networks if (n.interface, n.ap, n.name, n.security) == key), None)
        if found is None:
            raise ApiError(409, "conflict", "That network is out of reach or changed. Look again.", reason="network_disappeared")
        if zone not in found.join_zones:
            raise ApiError(409, "conflict", "An independent device cannot be verified on this adapter and zone.",
                           reason="reachability_unavailable")
        if profile and (profile != found.profile or zone != found.zone):
            raise ApiError(409, "conflict", "The saved connection changed. Select it again.", reason="profile_changed")

    def check_approval(self, action) -> str | None:
        try:
            self.check_target(**action.params)
        except ApiError as e:
            return e.message
        return None

    def request(self, principal: Principal, req: WiFiJoin) -> tuple[dict, bool]:
        try:
            self.check_target(req.interface, req.ap, req.name, req.security, req.zone, req.profile)
        except ApiError as e:
            self.gw.audit.append("network.wifi.join_refused", principal.as_dict(), None,
                                 {"interface": req.interface, "zone": req.zone, "reason": e.reason})
            raise
        need_password = not req.profile and req.security != "open"
        password = req.password.get_secret_value() if req.password else ""
        if need_password:
            ascii_passphrase = 8 <= len(password) <= 63 and all(" " <= c <= "~" for c in password)
            hex_key = req.security == "wpa-psk" and len(password) == 64 and all(c in "0123456789abcdefABCDEF" for c in password)
            if req.security == "sae":
                if not password or len(password.encode()) > 64 or any(category(c) == "Cc" for c in password):
                    raise ApiError(422, "conflict", "Enter a WPA3 password up to 64 bytes long without control characters.")
            elif not (ascii_passphrase or hex_key):
                raise ApiError(422, "conflict", "Enter a WPA2 password of 8 to 63 printable characters, or a 64-character hex key.")
        elif password:
            raise ApiError(422, "conflict", "This connection does not take a password.")

        params = req.model_dump(exclude={"password", "idempotency_key"})
        with self.lock:
            if need_password and len(self.secrets) >= 16:
                raise ApiError(429, "rate_limited", "There are too many pending Wi-Fi requests. Wait a few minutes.")
            action, created = self.gw.actions.request_feature(
                principal, ACTION, params, idempotency_key=req.idempotency_key,
                expires_at=self.gw.clock() + TTL, pending_cap=True,
                reason=f"Connect this box to {req.name} ({req.zone}). This may interrupt the current connection.",
            )
            if created and need_password and req.password is not None:
                timer = Timer(TTL.total_seconds(), self.drop_secret, args=(action["id"],))
                timer.daemon = True
                self.secrets[action["id"]] = (req.password, timer)
                timer.start()
        return action, created

    def run(self, action, finish) -> None:
        params = action.params
        try:
            self.check_target(**params)
        except ApiError as e:
            self.drop_secret(action.id)
            finish(ExecResult("failed", e.message, steps=[{"step": "join Wi-Fi", "result": e.reason}]))
            return
        secret = self.drop_secret(action.id)
        if not params["profile"] and params["security"] != "open" and secret is None:
            finish(ExecResult("failed", "The password expired or the gateway restarted. Request the join again and re-enter the password."))
            return
        body = {**params, "action_id": action.id}
        if secret is not None:
            body["password"] = secret.get_secret_value()
        try:
            change = WiFiChange.model_validate(self.host._ok(*self.host._call("POST", PATH + "/join", body)))
        except NetHostError as e:
            messages = {
                "wrong_secret": "The network did not accept the password.",
                "network_disappeared": "The network disappeared. Look again.",
                "no_address": "The network did not give this box an address.",
            }
            finish(ExecResult("failed", messages.get(e.reason, e.message) + " See Connections for recovery.",
                              steps=[{"step": "join Wi-Fi", "result": e.reason}]))
            return
        except ValidationError:
            finish(ExecResult("failed", "Wi-Fi status could not be verified. Check Connections for recovery."))
            return
        message = ("Wi-Fi is active and ready to confirm in Connections." if change.can_keep else
                   "Wi-Fi is active for this trial. NetworkManager is scheduled to roll the trial back unless the new path can be verified.")
        finish(ExecResult("succeeded", message, steps=[{"step": "join Wi-Fi", "result": change.result}]))

    def keep(self, principal: Principal, action_id: str) -> WiFiChange:
        action = self.gw.actions.get(action_id)
        if action.get("type") != ACTION or action["requested_by"]["id"] != principal.id:
            self.gw.audit.append("authz.denied", principal.as_dict(), action_id, {"attempted": "keep Wi-Fi trial", "reason": "permission_denied"})
            raise ApiError(403, "permission_denied", "Only the owner who requested this Wi-Fi trial can keep it.")
        trial = self.view().change
        if trial is None or trial.action_id != action_id or trial.result != "pending_confirmation" or not trial.can_keep:
            self.gw.audit.append("network.wifi.keep_refused", principal.as_dict(), action_id,
                                 {"owner_attested": True, "reason": "reachability_unverified"})
            raise ApiError(409, "conflict", "Reachability from a separate device on the new Wi-Fi path has not been verified.",
                           reason="reachability_unverified")
        try:
            change = WiFiChange.model_validate(self.host._ok(*self.host._call("POST", PATH + "/keep", {"action_id": action_id})))
        except NetHostError as e:
            raise ApiError(409, "conflict", e.message, reason=e.reason) from None
        except ValidationError:
            raise ApiError(503, "unavailable", "The host could not report the result. Refresh Connections.") from None
        self.gw.audit.append("network.wifi.confirmed", principal.as_dict(), action_id,
                             {"interface": change.interface, "result": change.result, "owner_attested": True, "path_verified_by_host": True})
        return change
