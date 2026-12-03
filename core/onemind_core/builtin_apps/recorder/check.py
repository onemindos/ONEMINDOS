# SPDX-License-Identifier: Apache-2.0
"""First-boot check for the Whisper worker kit (task I14): transcribe a fixture WAV the way the gateway does.

    python -m onemind_core.builtin_apps.recorder.check --fixture deploy/recorder/fixtures/jfk.wav \\
        --expect "ask not what your country can do for you"

Goes through the same Transcriber the Recorder uses (loopback origin only), so a pass proves the worker, its
proxy, the model and the gateway client agree. Exit 0 when every expected phrase is in the transcript.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from ...errors import ApiError
from .whisper import RecorderSettings, Transcriber


def words(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9']+", text.lower()))


def check(origin: str, fixture: Path, expect: list[str], transport=None) -> str:
    """The transcript of the fixture; AssertionError when an expected phrase is missing."""
    settings = RecorderSettings(whisper_origin=origin)
    settings.validate()
    text = Transcriber(settings, transport).transcript(fixture.name, fixture.read_bytes())
    missing = [p for p in expect if words(p) not in words(text)]
    if missing:
        raise AssertionError(f"transcript {text!r} does not contain {missing}")
    return text


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Transcribe a fixture WAV through the local Whisper worker")
    ap.add_argument("--origin", default="http://127.0.0.1:8094")
    ap.add_argument("--fixture", type=Path, required=True)
    ap.add_argument("--expect", action="append", required=True, help="a phrase the transcript must contain (repeatable)")
    args = ap.parse_args(argv)
    try:
        print(check(args.origin, args.fixture, args.expect))
    except (ValueError, OSError, AssertionError, ApiError) as exc:
        print(f"whisper first-boot check failed: {getattr(exc, 'message', None) or exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
