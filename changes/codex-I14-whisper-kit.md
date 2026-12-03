---
pr: pending
branch: codex/I14-whisper-kit
---
Turns the Recorder's Whisper worker into one appliance kit: whisper.cpp v1.9.6 pinned by digest in os/versions.lock.yaml with the base.en (commands), small-q5_1 (Recorder default) and large-v3-turbo-q5_0 (option) models plus the Silero VAD file, all pinned by size and sha256. The Compose worker has no route out, mounts the models read-only, checks the chosen model and VAD hash at every start and refuses to run on a mismatch; a first-boot check transcribes a fixture WAV through the gateway's own Recorder client.
