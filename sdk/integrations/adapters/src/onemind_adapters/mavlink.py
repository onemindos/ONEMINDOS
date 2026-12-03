# SPDX-License-Identifier: Apache-2.0
"""MAVLink reference adapter (lane J5): PX4 and ArduPilot drones, rovers and boats.

The adapter is the vehicle's ground station on the box. It listens for MAVLink on UDP (PX4 SITL
sends to port 14550; ArduPilot with `--serial0 udpclient:<box>:14550` or MAVProxy `--out`), learns
the autopilot's address from its first packet and turns HEARTBEAT, SYS_STATUS and
GLOBAL_POSITION_INT into contract telemetry. Commands:

- return_home and land are actuate commands: they reach the vehicle only after a person approved
  them on the Approvals screen, as COMMAND_LONG MAV_CMD_NAV_RETURN_TO_LAUNCH or MAV_CMD_NAV_LAND.
- stop, a revoke and losing the box (10 s) send MAV_CMD_DO_PAUSE_CONTINUE (hold position); a
  vehicle is safe when it acknowledges that or is disarmed. It stays safe until the next approved
  command. The autopilot's own failsafes (geofence, battery, its GCS-loss action) stay in charge.

    onemind-adapter-mavlink --app-id onemind-mavlink --port 8090 --listen 0.0.0.0:14550
"""

from __future__ import annotations

import argparse
import os
import socket
import threading
import time

from . import mavlink_wire as wire
from .runtime import Adapter

CMD = {"return_home": 20, "land": 21}   # MAV_CMD_NAV_RETURN_TO_LAUNCH, MAV_CMD_NAV_LAND
PAUSE = 193                            # MAV_CMD_DO_PAUSE_CONTINUE, param1 0 = hold
INTERVAL = 511                         # MAV_CMD_SET_MESSAGE_INTERVAL: param1 message id, param2 microseconds
STREAMS = (1, 33)                      # SYS_STATUS, GLOBAL_POSITION_INT at 1 Hz (ArduPilot sends none unasked)
ARMED = 128                            # MAV_MODE_FLAG_SAFETY_ARMED
GCS = 6                                # MAV_TYPE_GCS: a ground station's heartbeat, never a vehicle
ROVER_TYPES = {10, 11, 12}             # ground rover, surface boat, submarine
AUTOPILOT = {3: "ArduPilot", 12: "PX4"}
HEARTBEAT_LOST_S = 3.0
ACK_S = 3.0
NO_ARGS = {"type": "object", "additionalProperties": False, "properties": {}}
COMMANDS = [
    {"name": "return_home", "title": "Return home", "plan": "Fly or drive back to the home point and land there",
     "input": NO_ARGS},
    {"name": "land", "title": "Land", "plan": "Land now at the current position", "input": NO_ARGS},
]


class Vehicle:
    def __init__(self, sysid: int):
        self.sysid, self.heartbeat, self.seen = sysid, {}, 0.0
        self.status, self.position, self.safe = {}, None, False


class MavlinkAdapter(Adapter):
    def __init__(self, env: dict, app_id: str, port: int, listen: tuple[str, int], **kw):
        super().__init__(env, app_id, port, **kw)
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(listen)
        self.sock.settimeout(0.2)
        self.peer: tuple[str, int] | None = None
        self.vehicles: dict[int, Vehicle] = {}
        self.acks: dict[tuple[int, int], int] = {}
        self.cv, self.seq = threading.Condition(), 0

    def device(self, sysid: int) -> str:
        return f"{self.app_id}-sys{sysid}"

    # ---- the MAVLink side ---------------------------------------------------------------------
    def receive_forever(self) -> None:
        while not self._stop_event.is_set():
            try:
                data, addr = self.sock.recvfrom(4096)
            except (TimeoutError, OSError):
                continue
            for msg in wire.decode(data):
                if msg.name == "HEARTBEAT" and msg.fields["type"] == GCS:
                    continue
                with self.cv:
                    self.peer = addr
                    v = self.vehicles.setdefault(msg.sysid, Vehicle(msg.sysid))
                    if msg.name == "HEARTBEAT":
                        if not v.heartbeat:
                            self.request_streams(msg.sysid)
                        v.heartbeat, v.seen = msg.fields, time.monotonic()
                    elif msg.name == "SYS_STATUS":
                        v.status = msg.fields
                    elif msg.name == "GLOBAL_POSITION_INT":
                        v.position = msg.fields
                    elif msg.name == "COMMAND_ACK":
                        self.acks[(msg.sysid, msg.fields["command"])] = msg.fields["result"]
                        self.cv.notify_all()

    def request_streams(self, sysid: int) -> None:
        for msgid in STREAMS:  # fire and forget: the autopilot may already stream them
            self.seq += 1
            self.sock.sendto(wire.encode("COMMAND_LONG", {"param1": msgid, "param2": 1e6, "command": INTERVAL,
                                                          "target_system": sysid, "target_component": 1},
                                         seq=self.seq), self.peer)

    def command(self, sysid: int, command: int, param1: float = 0.0) -> bool:
        """COMMAND_LONG to one vehicle; True when it answers MAV_RESULT_ACCEPTED within ACK_S."""
        with self.cv:
            if self.peer is None:
                return False
            self.acks.pop((sysid, command), None)
            self.seq += 1
            frame = wire.encode("COMMAND_LONG", {"param1": param1, "command": command, "target_system": sysid,
                                                 "target_component": 1}, seq=self.seq)
            self.sock.sendto(frame, self.peer)
            self.cv.wait_for(lambda: (sysid, command) in self.acks, ACK_S)
            return self.acks.get((sysid, command)) == 0

    def gcs_heartbeat_forever(self) -> None:
        while not self._stop_event.wait(1.0):
            with self.cv:
                if self.peer is not None:
                    self.sock.sendto(wire.encode("HEARTBEAT", {"type": GCS, "mavlink_version": 3}), self.peer)

    # ---- the contract side --------------------------------------------------------------------
    def identity(self) -> dict[str, dict]:
        out = {}
        with self.cv:
            for sysid, v in self.vehicles.items():
                if v.heartbeat:
                    hb = v.heartbeat
                    out[self.device(sysid)] = {
                        "type": "vehicle" if hb["type"] in ROVER_TYPES else "drone",
                        "name": f"{AUTOPILOT.get(hb['autopilot'], 'MAVLink')} vehicle {sysid}",
                        "vendor": AUTOPILOT.get(hb["autopilot"], "MAVLink"), "standard": "mavlink",
                        "capabilities": ["position", "battery"], "commands": COMMANDS}
        return out

    def state_of(self, v: Vehicle) -> str:
        if time.monotonic() - v.seen > HEARTBEAT_LOST_S:
            return "offline"
        if v.heartbeat.get("system_status") in (5, 6):   # MAV_STATE_CRITICAL, MAV_STATE_EMERGENCY
            return "fault"
        if v.safe or not v.heartbeat.get("base_mode", 0) & ARMED:
            return "safe" if v.safe else "idle"
        p = v.position or {}
        return "moving" if (p.get("vx", 0) ** 2 + p.get("vy", 0) ** 2) ** 0.5 > 50 else "working"

    def readings(self) -> list[dict]:
        events = []
        with self.cv:
            vehicles = [v for v in self.vehicles.values() if v.heartbeat]
        for v in vehicles:
            d = self.device(v.sysid)
            events.append(self.event(d, "state", value=self.state_of(v)))
            if 0 <= v.status.get("battery_remaining", -1) <= 100:
                events.append(self.event(d, "battery", value=v.status["battery_remaining"], unit="%"))
            p = v.position
            if p and (p["lat"], p["lon"]) != (0, 0):
                pos = {"lat": p["lat"] / 1e7, "lon": p["lon"] / 1e7, "alt_m": p["alt"] / 1000}
                if p["hdg"] != 65535:
                    pos["heading_deg"] = (p["hdg"] / 100) % 360
                events.append(self.event(d, "position", position=pos,
                                         value={"speed_mps": round((p["vx"] ** 2 + p["vy"] ** 2) ** 0.5 / 100, 2)}))
        return events

    def actuate(self, device_id: str, command: str, args: dict) -> tuple[str, str]:
        sysid = next((s for s in self.vehicles if self.device(s) == device_id), None)
        if sysid is None or self.state_of(self.vehicles[sysid]) == "offline":
            return "refused", "the vehicle is not reachable"
        self.vehicles[sysid].safe = False   # an approved command ends the stop
        if self.command(sysid, CMD[command]):
            return "succeeded", "the autopilot accepted the command"
        return "failed", "the autopilot did not accept the command"

    def stop(self) -> list[tuple[str, str]]:
        out = []
        for sysid, v in list(self.vehicles.items()):
            if not v.heartbeat:
                continue
            disarmed = not v.heartbeat.get("base_mode", 0) & ARMED
            v.safe = disarmed or self.command(sysid, PAUSE, 0.0)
            out.append((self.device(sysid), "safe" if v.safe else ("offline" if self.state_of(v) == "offline"
                                                                     else "fault")))
        return out

    def start(self) -> None:
        super().start()
        threading.Thread(target=self.receive_forever, daemon=True).start()
        threading.Thread(target=self.gcs_heartbeat_forever, daemon=True).start()

    def close(self) -> None:
        super().close()
        self.sock.close()


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="onemind-adapter-mavlink", description=__doc__.split("\n\n")[0])
    ap.add_argument("--app-id", required=True)
    ap.add_argument("--port", type=int, default=8090, help="where the box calls /onemind/v1/integration/*")
    ap.add_argument("--listen", default="0.0.0.0:14550", help="UDP host:port the autopilot sends MAVLink to")
    args = ap.parse_args(argv)
    host, _, port = args.listen.rpartition(":")
    adapter = MavlinkAdapter(dict(os.environ), args.app_id, args.port, (host, int(port)))
    adapter.start()
    adapter._stop_event.wait()


if __name__ == "__main__":
    main()
