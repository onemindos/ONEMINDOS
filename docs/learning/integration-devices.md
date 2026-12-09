<!-- SPDX-License-Identifier: Apache-2.0 -->
# Integration devices: how a joined device shows up everywhere (J3)

Build step: Lane J3 (`TASKS-J.md`), one door for hardware. An integration is a separate program (a drone adapter, a rover
bridge). It registers each device it brings and then publishes where the device is. Everything native then reads one list.

- **Register and report** (owner, or a token with `integrations:write`): `PUT /v1/integration-devices/{id}` and
  `POST /v1/integration-devices/{id}/telemetry` (lat, lon, alt, heading, speed, battery, health). The gateway keeps the last
  fix and the last 50 positions as the trail. A message with only a latitude is ignored: a position needs both.
- **OneMap:** a device with a fix is drawn with an icon for its type, an arrow turned to its heading and a dashed trail. A
  device with no fix waits on the "Not on the plan yet" shelf. A simulator carries a "simulated" mark everywhere.
- **Devices panel:** the `devices` screen lists them with age. Every screen can be a Spaces panel, so it is one too.
- **Command bar:** `send stop to Yard rover` files a `device.command`. It is a physical action: it waits in Approvals and
  a person approves it with a passkey and a hold, every time. Only people may file it, never an AI or Legacy.
- **Legacy:** asking "where are my drones" reads the list (read only). Legacy cannot file a device command because feature
  actions are deliberately never an agent's; it points to the Devices panel.
- **TAK:** `GET /v1/integration-devices/cot` returns one CoT event per device with a fix (a drone is an air track, a robot a
  ground track; a simulator's callsign ends in "(SIM)"). The TAK bridge (#1260) forwards that to ATAK and iTAK.

Approving a command only queues it, so its status says exactly how far it got:
- **queued:** it waits in the device's outbox (`GET /v1/integration-devices/{id}/commands` shows it). The action stays
  "dispatched", never "succeeded".
- **delivered:** the adapter collected it with `POST /v1/integration-devices/{id}/commands/claim`. Each command is handed out
  exactly once, and never while a Stop holds.
- **acknowledged:** the adapter answers `POST .../commands/{action_id}/ack` with `done` (the action succeeds) or `failed`.
- **expired:** after 5 minutes, a command nobody collected ends "failed" (nothing was sent); one collected but never
  confirmed ends "outcome unknown", so a person checks the device instead of trusting a guess.

Why two command paths: `integration.actuate` pushes the command to an installed integration's own backend at approval and
gets its answer in the same call. `device.command` is for a device registered at this door, whose adapter cannot be called
from the box, so the adapter pulls its commands and acknowledges them.
