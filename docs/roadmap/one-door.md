# Lane J: one door for the world

**Direction (founder, 2026-12-02):** open one door so anyone can add hardware (robots, drones, sensors, radios), vendor systems and custom connections. Each integration has its own keys, but they all use the same door and join the Fabric natively. Their devices then show on OneMap, in Spaces, in the command bar and to Legacy like anything OneMind ships.

**Status: design and contract only. The integration contract and SDK are not built yet.** If you are a developer, read [Build an integration](build-an-integration.md) for what you can use today.

## Rules already decided

- Build the door, not the robots. Robotics work stays parked until OneMind has a robot.
- One path for every integration: the plugin system, the connector contract, the Agent SDK join flow, NATS subjects, the app registry and Approvals. No second system.
- AI never actuates without human approval. Anything that moves in the physical world is an `actuate` action a person approves at that moment. Stop reaches every integration.
- Sovereign by design: an adapter runs as a separate program with its own key and only its granted scopes. Vendor clouds are optional and marked. Closed vendor SDKs are never copied into the repo.

## Tasks

| ID | What |
|---|---|
| J1 | The contract: identity, join, devices as Fabric nodes, standard telemetry (position, state, battery, video reference, alerts), typed commands, and a mandatory Stop. Maps onto MAVLink, ROS 2, CoT, ONVIF and RTSP, MQTT and Modbus. |
| J2 | The SDK (Python first, then Go and TypeScript), a clearly marked simulator, and the `onemind integrations` CLI. |
| J3 | Native everywhere once joined: devices on OneMap, a Devices panel, command bar actions, a TAK bridge, phone and desktop. |
| J4 | A conformance suite, a Market listing under "Integrations" with a risk tier, and a template repo. |
| J5 | First reference adapters: MAVLink, ONVIF/RTSP cameras, and generic MQTT or HTTP. Vendor adapters (Unitree, DJI) when hardware exists. |
