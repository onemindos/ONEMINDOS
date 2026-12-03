# SPDX-License-Identifier: Apache-2.0
"""Capture a MAVLink fixture from a running SITL (ArduPilot or PX4) in the format the tests replay.

On a Linux build worker, not the Mac:
    ./arducopter --model + --serial0 udpclient:127.0.0.1:14550 --defaults copter.parm &   # ArduPilot SITL
    python3 record_sitl.py arducopter-sitl-hover.json 10
Arm and take off from another ground station first to record a hovering vehicle.
"""

import json
import socket
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from onemind_adapters import mavlink_wire as wire  # noqa: E402


def main(out: str, seconds: float, listen: str = "127.0.0.1:14550") -> None:
    host, _, port = listen.rpartition(":")
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind((host, int(port)))
    sock.settimeout(0.5)
    frames, start, asked = [], time.monotonic(), False
    while time.monotonic() - start < seconds:
        try:
            data, peer = sock.recvfrom(4096)
        except TimeoutError:
            continue
        if not asked:
            for msgid in (1, 33):
                sock.sendto(wire.encode("COMMAND_LONG", {"param1": msgid, "param2": 1e6, "command": 511,
                                                         "target_system": 1, "target_component": 1}), peer)
            asked = True
        if any(m.name in ("HEARTBEAT", "SYS_STATUS", "GLOBAL_POSITION_INT") for m in wire.decode(data)):
            frames.append({"t": round(time.monotonic() - start, 3), "hex": data.hex()})
    doc = {"comment": "SPDX-License-Identifier: Apache-2.0. Captured from SITL with record_sitl.py.",
           "source": "recorded", "frames": frames}
    Path(out).write_text(json.dumps(doc, indent=1) + "\n")
    print(f"{len(frames)} frames written to {out}")


if __name__ == "__main__":
    main(sys.argv[1], float(sys.argv[2]), *sys.argv[3:])
