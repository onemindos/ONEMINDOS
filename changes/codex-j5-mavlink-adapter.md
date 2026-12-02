---
pr: pending
branch: codex/j5-mavlink-adapter
---
MAVLink reference adapter (lane J5): `onemind-adapter-mavlink` is the ground station on the box for PX4 and ArduPilot drones, rovers and boats. It turns HEARTBEAT, SYS_STATUS and GLOBAL_POSITION_INT into contract telemetry (identity, state, battery, position), sends Return home and Land only after a person approved them, and holds position on Stop, on a revoke and when it loses the box. It passes the integration conformance suite against a replayed ArduPilot SITL fixture. Adds the shared adapter runtime (dispatch-token checks, gentle retries, link-loss safe state).
