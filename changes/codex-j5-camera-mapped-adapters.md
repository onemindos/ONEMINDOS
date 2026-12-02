---
pr: pending
branch: codex/j5-camera-mapped-adapters
---
Camera and mapped-device reference adapters (lane J5). `onemind-adapter-camera` asks ONVIF IP cameras for their maker, model and RTSP stream (WS-Security digest), reports them as camera devices with a video reference, and writes the Frigate cameras block the Cameras app runs, with credentials left as Frigate environment placeholders. `onemind-adapter-mapped` joins any device with JSON status on MQTT or HTTP through a small TOML mapping file, including its actuate commands (sent only after approval) and the stop that puts it in its safe state. Both pass the integration conformance suite.
