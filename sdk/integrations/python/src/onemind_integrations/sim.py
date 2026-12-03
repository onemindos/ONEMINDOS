# SPDX-License-Identifier: Apache-2.0
"""A simulated rover for tests and for developers with no hardware. It is marked as a simulator everywhere:
its identity says simulator true and every value it posts has quality simulated, so OneMap and every product
screen show it as simulated, never as real data. It moves only on an approved drive_to and halts on stop.

Run it as an integration's workload (the plugin Secret supplies the gateway address, token and dispatch key):
    python -m onemind_integrations.sim --lat <start latitude> --lon <start longitude> --port 8080"""

from __future__ import annotations

import argparse
import math
import os
import threading
import time

from .adapter import Adapter, DispatchVerifier
from .door import Command, Device, Door

EARTH_M = 6_371_000.0
MAX_SPEED_MPS = 2.0
DRIVE_TO = Command(
    name="drive_to", title="Drive to a point", plan="Drive to {lat}, {lon} at up to {speed_mps} m/s",
    units={"speed_mps": "m/s"},
    input={"type": "object", "additionalProperties": False, "required": ["lat", "lon", "speed_mps"],
           "properties": {"lat": {"type": "number", "minimum": -90, "maximum": 90},
                          "lon": {"type": "number", "minimum": -180, "maximum": 180},
                          "speed_mps": {"type": "number", "exclusiveMinimum": 0, "maximum": MAX_SPEED_MPS}}})


class SimulatedRover:
    def __init__(self, device_id: str, lat: float, lon: float, *, name: str = "Simulated rover"):
        self.device = Device(id=device_id, type="robot", name=name, standard="vendor", simulator=True,
                             capabilities=("drive",), commands=(DRIVE_TO,))
        self.lat, self.lon, self.heading = lat, lon, 0.0
        self.target: tuple[float, float] | None = None
        self.speed = 0.0
        self.battery = 100.0
        self.mode = "idle"
        self._lock = threading.Lock()

    # ---- the adapter's handlers ------------------------------------------------------------
    def actuate(self, device_id: str, command: str, args: dict) -> tuple[str, str]:
        if device_id != self.device.id or command != "drive_to":
            return "refused", "this rover has no such command"
        if not 0 < args["speed_mps"] <= MAX_SPEED_MPS:
            return "refused", "speed is outside the rover's limit"
        with self._lock:
            self.target, self.speed, self.mode = (args["lat"], args["lon"]), float(args["speed_mps"]), "moving"
        return "succeeded", "driving to the approved point"

    def stop(self, _level: str) -> dict[str, str]:
        with self._lock:
            self.target, self.speed, self.mode = None, 0.0, "safe"
        return {self.device.id: "safe"}

    # ---- the simulation ----------------------------------------------------------------------
    def step(self, dt: float) -> None:
        with self._lock:
            if self.target is None:
                return
            north = math.radians(self.target[0] - self.lat) * EARTH_M
            east = math.radians(self.target[1] - self.lon) * EARTH_M * math.cos(math.radians(self.lat))
            dist, travel = math.hypot(north, east), self.speed * dt
            self.heading = math.degrees(math.atan2(east, north)) % 360
            if dist <= travel:
                self.lat, self.lon = self.target
                self.target, self.speed, self.mode = None, 0.0, "idle"
            else:
                self.lat += math.degrees(north / dist * travel / EARTH_M)
                self.lon += math.degrees(east / dist * travel / (EARTH_M * math.cos(math.radians(self.lat))))
            self.battery = max(0.0, self.battery - 0.01 * travel)

    def telemetry(self, door: Door) -> list[dict]:
        with self._lock:
            return [door.position(self.device.id, self.lat, self.lon, heading_deg=round(self.heading, 1) % 360,
                                  speed_mps=self.speed),
                    door.state(self.device.id, self.mode), door.battery(self.device.id, self.battery)]


def main() -> None:
    ap = argparse.ArgumentParser(description="Run the simulated rover as an integration (simulated data only).")
    ap.add_argument("--lat", type=float, required=True)
    ap.add_argument("--lon", type=float, required=True)
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--every", type=float, default=2.0, help="seconds between telemetry posts")
    args = ap.parse_args()
    door = Door.from_env()
    rover = SimulatedRover(f"{door.app_id}-rover-1", args.lat, args.lon)
    verifier = DispatchVerifier(os.environ["ONEMIND_DISPATCH_PUBKEY"].encode(), door.app_id)
    Adapter(verifier, actuate=rover.actuate, stop=rover.stop).serve(args.port)
    door.register(rover.device)
    while True:
        rover.step(args.every)
        door.post(rover.telemetry(door))
        time.sleep(args.every)


if __name__ == "__main__":
    main()
