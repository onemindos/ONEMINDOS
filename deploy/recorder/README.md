<!-- SPDX-License-Identifier: Apache-2.0 -->
# Whisper worker kit (task I14)

One speech-to-text worker for the Recorder and, later, voice commands (I15). It is a kit, not part of the base image: whisper.cpp is in Debian forky only and cannot install on Debian 13.

| Model | File | Use |
|---|---|---|
| `base.en` | `ggml-base.en.bin` | English voice commands (1.8 s, 290 MB RAM measured) |
| `small-q5_1` | `ggml-small-q5_1.bin` | Recorder default, multilingual |
| `large-v3-turbo-q5_0` | `ggml-large-v3-turbo-q5_0.bin` | option on 16 GB; start with `ONEMIND_WHISPER_MEM=4g` |
| Silero VAD | `ggml-silero-v5.1.2.bin` | cuts out silence; always loaded |

Pins (image digest, size and sha256 of every file) live in `os/versions.lock.yaml` under `whisper:`; `models.sha256` is the same list for `sha256sum -c`. Get the files once on a connected machine from `huggingface.co/ggerganov/whisper.cpp` and `huggingface.co/ggml-org/whisper-vad`, put them in one folder, then:

```
ONEMIND_WHISPER_MODELS_DIR=/path/to/folder ONEMIND_WHISPER_MODEL_NAME=small-q5_1 docker compose -f deploy/recorder/compose.yaml up -d
```

At every start the worker checks the chosen model and the VAD file against `models.sha256`; a wrong or missing file stops it. The worker has no route out (internal network), the models are mounted read-only, and the proxy listens on `127.0.0.1:8094` only. Point the gateway at it with `ONEMIND_RECORDER_WHISPER_ORIGIN=http://127.0.0.1:8094`.

First-boot check (transcribes the public-domain `fixtures/jfk.wav` from whisper.cpp through the gateway's own client):

```
python -m onemind_core.builtin_apps.recorder.check --fixture deploy/recorder/fixtures/jfk.wav --expect "ask not what your country can do for you"
```

Upstream publishes the image for linux/amd64 only. Swap to Debian's `whisper.cpp-tools` when it reaches trixie-backports or the base moves to Debian 14.
