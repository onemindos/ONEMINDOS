<!-- SPDX-License-Identifier: Apache-2.0 -->
# Device integrations: one door for hardware and vendor systems (lane J1)

**Why this exists.** A robot, drone, vehicle, sensor, camera or radio must join OneMind the same way every time,
whoever wrote the code: OneMind, the vendor or the community. Each integration has its own key and its own grants,
but all of them use **the same door and the same path**, so their devices show up on OneMap, in the Fabric, to the
CLI and later in Spaces, the command bar and Legacy without any vendor code in OneMind itself.

**Not a second plugin system.** An integration is an ordinary app with a plugin principal (`spec.plugin`,
`docs/leap/dev/PLUGIN-SDK.md`) and a bridge (`spec.extensions.bridge`, [connectors.md](connectors.md)) that emits
`{kind: asset, name: device}`. Everything a plugin already has applies unchanged: the signed bundle, the owner's
install approval with its grants, revocation, the dispatch key. This contract adds the device shapes, the actuate
command and the stop.

Files: schema `sdk/schema/onemind.integration.schema.json`; gateway `core/onemind_core/integrations.py`; routes
`GET /v1/integrations`, `GET /v1/integrations/devices` (the one device registry, below); SDK `sdk/integrations/` (lane J2).

Words used here:
- **Integration**: the app that drives one or more devices. It runs on the box (or on the device) as its own program.
- **Adapter**: the code inside the integration that speaks the device's own protocol (MAVLink, ROS 2, a vendor SDK).
- **Device**: one thing in the world. On the bus it is an asset of class `device`: `onemind.asset.device.<id>.<field>`.
- **Actuate**: anything that moves or switches something in the world: drive, fly, open, switch, arm.

## 1. Identity and join

| Step | What happens | Where it lives |
|---|---|---|
| Identity | The manifest names the integration (`metadata.id`, `name`, `license`), its backend service and its bridge. Its key is the plugin token the gateway mints at install. | app manifest, `plugins/workload.py` |
| Ask to join | Installing the app is the request: the owner reads the grants (hosts, data class, permissions, the bridge's emits) and approves once. | `app.install` action |
| Grants | The install approval is the scope: the bridge may post only its own `asset device` values; `events:write:own` is minted only for an approved bridge. | `plugins/workload.py`, `bridges.py` |
| Revoke | Removing or stopping the app revokes the token at once: posts are refused and the integration leaves `GET /v1/integrations`. | `bridges.py`, `integrations.Integrations.installed` |

The bridge must have `dataClass: public`: device values go to the shared `asset-state` bucket and OneMap, which every
adult and every agent holding `assets:read` can read. A device that reports private data stays out of this door.

## 2. Devices and telemetry

A device is registered by posting its **identity** through the bridge intake (`POST /v1/bridges/<app_id>/events`).
Every value is one intake event of kind `asset` and name `device` (`#/$defs/telemetry`):

| field | value | example |
|---|---|---|
| `identity` | `#/$defs/device`: type, name, vendor, model, standard, `simulator`, capabilities, actuate commands | `{"type": "robot", "name": "Yard rover"}` |
| `position` | `position {lat, lon, alt_m, heading_deg, accuracy_m}` (WGS-84, never exactly 0,0); `value {speed_mps}` optional | `{"lat": 52.1, "lon": 4.3, "heading_deg": 90}` |
| `state` | `idle`, `moving`, `working`, `charging`, `safe`, `fault`, `offline` | |
| `battery` | 0–100 with unit `%` | |
| `health` | `ok`, `degraded`, `fault` | |
| `video` | `{source}`: a Cameras app source id, never a URL or credential | |

- **Types**: `robot`, `drone`, `vehicle`, `sensor`, `camera`, `radio`, `gateway`. Robot, drone and vehicle move.
- **Ids** are unique on the box: prefix them with the app id (`yard-rover-1`). An id another bridge publishes is refused.
- **Simulators** set `simulator: true` in the identity and send `quality: simulated` on every value. OneMap and every
  product screen mark them; they are never shown as real data.
- **Subjects** (published by the gateway, never by the integration): `onemind.asset.device.<id>.<field>`, the
  `asset-state` KV key `device.<id>.<field>`, and the intake copy `onemind.plugin.<app_id>.in.asset.device`.

OneMap already draws any asset with a position from `GET /v1/events?types=asset.*`; no vendor code is needed.

## 3. Commands

- **Read and write** commands are the app's own manifest tools (`spec.extensions.tools`), with their declared effect.
  A tool can never have effect `actuate`.
- **Actuate** commands are declared in the device identity (`commands[]`: `name`, `title`, `plan`, a closed JSON
  Schema `input`, `units`). A person or an agent asks with `POST /v1/actions` type `integration.actuate`
  (`{app_id, device_id, command, args}`). The type is registered **physical**: the owner approves each one at that
  moment with passkey and hold, the card shows the plan sentence, the device and every argument with its unit, and it
  is never a standing approval, an automation or allowed while the motion lockout or a Stop holds it.
- After approval the gateway calls the adapter once: `POST /onemind/v1/integration/actuate` with
  `#/$defs/command` and a dispatch token (Ed25519, `aud plugin:<app_id>`, `tool actuate`, `args_sha256` of the body,
  `action_id`, 60 s, single use). The adapter answers `#/$defs/result`. No answer, a bad answer or a different
  `action_id` ends the action `outcome_unknown`: check the device before asking again.
- The adapter must refuse an actuate body without a valid token, without an `action_id`, or whose `action_id`
  differs from the token's, and must never run the same `action_id` twice.

## 4. Stop and safe state

Every integration must implement stop. A Stop of `everything` (any level) or of the `physical` category reaches every
running integration, with no approval:

1. `onemind.plugin.<app_id>.stop` carries `#/$defs/stop` on the bus (best effort);
2. `POST /onemind/v1/integration/stop` carries the same body with a dispatch token (`tool stop`);
3. the adapter puts every device in its safe state and answers `#/$defs/stopped`. The Stop target
   `{kind: integration, id: <app_id>}` is **confirmed only when `safe` is true**; anything else stays unconfirmed.

While a Stop holds, the gateway approves and sends no actuate command (the action service holds them). A device stays
in its safe state after the owner resumes, until a new approved command arrives. The conformance run (J4) proves stop.

## 5. Standards through small bridges

Most hardware joins through an existing standard, mapped once by a reference adapter (J5): MAVLink (PX4, ArduPilot
drones and rovers), ROS 2 topics, CoT for TAK, ONVIF and RTSP cameras, MQTT, Modbus. The identity's `standard` field
names it. Closed vendor SDKs never enter this repo: they run in their own adapter process, and any vendor cloud
account is optional and marked.

## 6. The SDK and the simulator (lane J2)

`sdk/integrations/python` (package `onemind_integrations`; Go and TypeScript follow) wraps this contract:

```python
from onemind_integrations import Adapter, DispatchVerifier, Door, SimulatedRover

door = Door.from_env()                       # ONEMIND_GATEWAY_URL, ONEMIND_PLUGIN_TOKEN, ONEMIND_APP_ID
rover = SimulatedRover(f"{door.app_id}-rover-1", lat, lon)
verifier = DispatchVerifier(os.environ["ONEMIND_DISPATCH_PUBKEY"].encode(), door.app_id)
Adapter(verifier, actuate=rover.actuate, stop=rover.stop).serve(8080)
door.register(rover.device)                  # identity: type robot, simulator true, command drive_to
door.post(rover.telemetry(door))             # position, state, battery, all quality simulated
```

- `Door` registers devices and posts telemetry through the bridge intake, with a strictly rising revision per field.
- `Adapter` serves `/onemind/v1/integration/actuate` and `/stop`. It checks every dispatch token (signature, audience,
  verb, body hash, expiry, single use, approved `action_id`) before a handler runs, and runs each action once.
- `SimulatedRover` (`python -m onemind_integrations.sim --lat … --lon …`) moves only on an approved `drive_to` and
  halts on stop. It is marked as a simulator everywhere and is for tests and developers without hardware.

Once registered, a device shows up as a Fabric node of kind `device` in `GET /v1/fabric` (owners and adults),
in `GET /v1/integrations/devices`, and on OneMap with the name and type from its identity.

## One device registry

Every device lives in **one registry**: one table (`integration_devices`) with one record shape
(`core/onemind_core/integration_devices/devices.py`, `DeviceRecord`). Devices reach it by two doors:

- the bridge intake above: after each accepted `asset` `device` value the gateway rebuilds that device's identity,
  state, battery and position from the bridge's latest values and writes them into its row;
- the device door `PUT /v1/integration-devices/{id}` and `POST /v1/integration-devices/{id}/telemetry` (lane J3).

Both lists read the same rows: `GET /v1/integrations/devices` (and the Fabric) shows each device with its contract
state and actuate commands; `GET /v1/integration-devices` (OneMap, the Devices panel, Legacy) and
`GET /v1/integration-devices/cot` (the TAK bridge) show each device that has a type, with its fix and trail. A device id
is unique across integrations: the intake refuses an asset id another source publishes, and the door answers 409
`device_id_taken` for an id another integration holds. A device only the bridge knows is shown while its integration
is installed and running; a device registered at the door stays until an owner removes it. At gateway start an
idempotent migration (`integration_devices/registry.py`, `reconcile`) brings rows written before the registry was
one into this shape.
