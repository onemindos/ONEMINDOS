<!-- SPDX-License-Identifier: Apache-2.0 -->
# Reference adapters (lane J5)

Small programs that connect a family of devices to OneMind through the integration contract
(`sdk/contracts/integrations.md`). Each runs on its own (a plugin workload on the box, or on the
device) with only its plugin token; nothing moves without a person's approval, and each passes the
conformance suite (`sdk/integrations/conformance`) in its tests.

| Adapter | Devices | Command |
|---|---|---|
| `mavlink` | PX4 and ArduPilot drones, rovers and boats over MAVLink UDP | `onemind-adapter-mavlink --app-id onemind-mavlink --listen 0.0.0.0:14550` |

`runtime.py` is the shared adapter side of the contract: dispatch-token checks (box key, app,
verb, body hash, expiry, one-time jti), gentle intake retries, letting go after a 401, and the
link-loss safe state. It folds into the J2 integration SDK when that lands.

**MAVLink fixture.** `tests/fixtures/arducopter-sitl-hover.json` holds frames encoded by pymavlink
(an independent implementation) in the shapes ArduPilot SITL sends; it is marked `synthesized`.
`tests/fixtures/record_sitl.py` captures a real SITL session in the same format on a Linux build
worker; the tests replay whichever file is there. The MAVLink codec (`mavlink_wire.py`) is written
from the open spec, without pymavlink code.
