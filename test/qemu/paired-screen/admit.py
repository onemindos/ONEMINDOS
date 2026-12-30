# SPDX-License-Identifier: Apache-2.0
"""Single admission for the opt-in job. No artifact or guest operation."""
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

import noble_inputs
from runtime import EXTRA, firmware, provision
from stage import admit, require

REVISION = "fc7fb2c3e0f49275ed91ee397771554bf4e8213f"
HERE = Path(__file__).resolve().parent


def receipt(board, status, start, check=None):
    data = {"stage": "shared-prerequisite", "board": board, "revision": REVISION,
            "status": status, "elapsed_ms": min(720_000, int((time.monotonic() - start) * 1000))}
    if check is not None:
        data["check"] = check
    print(json.dumps(data))


def run(board, state, mark=lambda _: None):
    mark("scratch")
    require(board in noble_inputs.BOARD and state == state.resolve() and state.is_dir()
            and state.stat().st_uid == os.getuid() and state.stat().st_mode & 0o777 == 0o700
            and not any(state.iterdir()))
    disk, source = state / "image", state / "packages"
    disk.mkdir(mode=0o700)
    source.mkdir(mode=0o700)
    mark("image-manifest")
    expected = json.loads((HERE / "assembled-images.json").read_text())["boards"][board]
    admit(board, disk, expected, mark=mark)
    noble_inputs.run(board, source, "archives", extra=EXTRA, quiet=True, mark=mark)
    mark("runtime-layout")
    provision(state, source, json.loads((source / "verified-archives.json").read_text()))
    mark("firmware")
    require(all(0 < item.stat().st_size <= 128 << 20 for item in firmware(state / "runtime", board)))
    mark("isolated-preflight")
    env = {"PATH": "/usr/bin:/bin"}
    for key in ("PROBE_NODE", "PROBE_FIREFOX", "PROBE_DRIVER"):
        env[key] = os.environ[key]
    subprocess.run([sys.executable, "-E", "-s", "-B", str(HERE / "probe.py"), "preflight", board, str(disk)],
                   check=True, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL, timeout=575)
    mark("admission-ticket")
    with (state / "admitted").open("x") as output:
        output.write(board + "\n")


def deadline(*_):
    raise TimeoutError


def main():
    check = "scratch"

    def mark(label):
        nonlocal check
        check = label

    start = time.monotonic()
    board = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] in noble_inputs.BOARD else "unknown"
    os.umask(0o077)
    signal.signal(signal.SIGALRM, deadline)
    signal.alarm(720)
    try:
        run(board, Path(sys.argv[2]), mark=mark)
    except Exception:
        receipt(board, "blocked", start, check)
        raise SystemExit(1)
    finally:
        signal.alarm(0)
    receipt(board, "admitted", start)


if __name__ == "__main__":
    main()
