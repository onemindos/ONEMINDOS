<!-- SPDX-License-Identifier: Apache-2.0 -->
# Reference adapters (lane J5)

Small programs that connect a family of devices to OneMind through the integration contract
(`sdk/contracts/integrations.md`). Each runs on its own (a plugin workload on the box, or on the
device) with only its plugin token; nothing moves without a person's approval, and each passes the
conformance suite (`sdk/integrations/conformance`) in its tests.

| Adapter | Devices | Command |
|---|---|---|
| `mavlink` | PX4 and ArduPilot drones, rovers and boats over MAVLink UDP | `onemind-adapter-mavlink --app-id onemind-mavlink --listen 0.0.0.0:14550` |
| `camera` | ONVIF Profile S IP cameras; writes the Frigate cameras block the Cameras app runs, credentials left as Frigate environment placeholders | `onemind-adapter-camera --app-id onemind-cameras --config cameras.toml --frigate-config frigate-cameras.yml` |
| `mapped` | Any device with JSON status on MQTT or HTTP, described by a small TOML mapping (commands and their stop included) | `onemind-adapter-mapped --app-id acme-garden --mapping garden.toml` |

`runtime.py` is the shared adapter side of the contract: dispatch-token checks (box key, app,
verb, body hash, expiry, one-time jti), gentle intake retries, letting go after a 401, and the
link-loss safe state. It folds into the J2 integration SDK when that lands.

**MAVLink fixture.** `tests/fixtures/arducopter-sitl-hover.json` holds frames encoded by pymavlink
(an independent implementation) in the shapes ArduPilot SITL sends; it is marked `synthesized`.
`tests/fixtures/record_sitl.py` captures a real SITL session in the same format on a Linux build
worker; the tests replay whichever file is there. The MAVLink codec (`mavlink_wire.py`) is written
from the open spec, without pymavlink code. The MQTT client (`mqtt_wire.py`, 3.1.1, QoS 0) is
written from the OASIS spec; on the box the broker is Debian's `mosquitto` package.

**Camera and mapped tests** run against stand-ins: a camera that answers the four ONVIF calls and
checks the WS-Security digest, an MQTT broker and an HTTP device. Not yet run against real hardware.
