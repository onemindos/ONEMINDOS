# SPDX-License-Identifier: Apache-2.0
"""The physical console's short-lived phone pairing display."""

from datetime import timedelta
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock

from .auth import Principal
from .errors import ApiError
from .fabric import TicketRequest

TICKET_SECONDS = 300
DISPLAY_SECONDS = 600


class PhoneDisplay:
    def __init__(self, fabric, path: Path):
        self.fabric = fabric
        self.path = path
        self.lock = Lock()
        self.owner: Principal | None = None
        self.until = None
        self.ticket_id: str | None = None
        self.hub_url: str | None = None

    def arm(self, owner: Principal) -> dict:
        with self.lock:
            self.owner = owner
            self.until = self.fabric.d.clock() + timedelta(seconds=DISPLAY_SECONDS)
            self._tick()
            return {"display_until": self.until.isoformat()}

    def tick(self) -> None:
        with self.lock:
            self._tick()

    def close(self) -> None:
        with self.lock:
            self.owner = None
            self._clear()

    def _clear(self) -> None:
        if self.ticket_id:
            self.fabric.repo.revoke_ticket(self.ticket_id, self.fabric.d.clock())
            self.ticket_id = None
        self.path.unlink(missing_ok=True)

    def _tick(self) -> None:
        now = self.fabric.d.clock()
        if self.owner is None or now >= self.until:
            self._clear()
            return
        ticket = self.fabric.repo.ticket(self.ticket_id) if self.ticket_id else None
        if (ticket and ticket["used_at"] is None and ticket["revoked_at"] is None
                and ticket["expires_at"] > now and self.path.is_file()
                and self.hub_url == self.fabric.join_addresses("phone", screen=True)[0]):
            return
        self._clear()
        ttl = min(TICKET_SECONDS, int((self.until - now).total_seconds()))
        if ttl < 60:
            return
        # The QR names this box (its LAN address and its own .local name, both in its certificate), #1719.
        reply = self.fabric.create_ticket(self.owner, TicketRequest(role="phone", expires_in_s=ttl),
                                          screen=True)
        self.ticket_id = reply["ticket_id"]
        self.hub_url = reply["hub_url"]
        if not isinstance(reply.get("qr_payload_v2"), str):
            self._clear()
            raise ApiError(503, "unavailable", "the box could not create a phone pairing QR")
        # RuntimeDirectory is private to the gateway; root's text screen reads it. No network route
        # returns the cached code and neither the QR nor the code is stored in the gateway database.
        try:
            with NamedTemporaryFile(mode="w", dir=self.path.parent, delete=False, encoding="utf-8") as temp:
                pending = Path(temp.name)
                try:
                    json.dump({"payload": reply["qr_payload_v2"], "expires_at": (now + timedelta(seconds=ttl)).timestamp()}, temp)
                    temp.flush()
                    os.replace(pending, self.path)
                finally:
                    pending.unlink(missing_ok=True)
        except OSError:
            self._clear()
            raise ApiError(503, "unavailable", "the physical display is unavailable") from None
