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
from setup_fault import CATEGORIES, PREFLIGHT_FAILURES, REASONS, SetupFault, check as require_setup, operation

REVISION = "fc7fb2c3e0f49275ed91ee397771554bf4e8213f"
HERE = Path(__file__).resolve().parent
CHECKS = frozenset({
    "scratch", "image-manifest", "native-platform", "cpu-headroom", "disk-headroom",
    "apt-context", "archive-trust", "apt-configuration", "package-index", "package-plan",
    "package-integrity", "runtime-layout", "firmware", "isolated-preflight", "admission-ticket",
})


def failure_reason(error):
    if isinstance(error, noble_inputs.ArchiveTrustError) and isinstance(error.reason, noble_inputs.TrustReason):
        return error.reason.value
    if isinstance(error, (TimeoutError, subprocess.TimeoutExpired)):
        return "timeout"
    if isinstance(error, PermissionError):
        return "access-denied"
    if isinstance(error, (FileNotFoundError, NotADirectoryError)):
        return "missing-or-unresolvable"
    if isinstance(error, OSError):
        return "filesystem-or-io-failure"
    if isinstance(error, subprocess.SubprocessError):
        return "subprocess-failed"
    if type(error) is ValueError:
        return "check-refused"
    return "evaluation-error"


def receipt(board, status, start, check=None, error=None):
    data = {"stage": "shared-prerequisite", "board": board, "revision": REVISION,
            "status": status, "elapsed_ms": min(720_000, int((time.monotonic() - start) * 1000))}
    if check is not None:
        data["check"] = check if check in CHECKS else "unknown"
        data["reason"] = failure_reason(error)
        if isinstance(error, SetupFault) and error.reason in REASONS and error.category in CATEGORIES:
            data["reason"] = error.reason
            data["category"] = error.category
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
    provision(state, source, json.loads((source / "verified-archives.json").read_text()), board)
    mark("firmware")
    require_setup(all(0 < item.stat().st_size <= 128 << 20 for item in firmware(state / "runtime", board)),
                  "firmware-size", "firmware")
    mark("isolated-preflight")
    env = {"PATH": "/usr/bin:/bin"}
    with operation("environment", "browser"):
        for key in ("PROBE_NODE", "PROBE_FIREFOX", "PROBE_DRIVER"):
            env[key] = os.environ[key]
    result = subprocess.run([sys.executable, "-E", "-s", "-B", str(HERE / "probe.py"), "preflight", board, str(disk)],
                   env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL, timeout=575)
    if result.returncode in PREFLIGHT_FAILURES:
        raise SetupFault(*PREFLIGHT_FAILURES[result.returncode])
    result.check_returncode()
    mark("admission-ticket")
    with (state / "admitted").open("x") as output:
        output.write(board + "\n")


def main():
    check = "scratch"

    def mark(label):
        nonlocal check
        check = label

    start = time.monotonic()
    board = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] in noble_inputs.BOARD else "unknown"
    os.umask(0o077)
    armed = True
    failure = None

    def deadline(*_):
        nonlocal armed
        if armed:
            armed = False
            raise TimeoutError

    signal.signal(signal.SIGALRM, deadline)
    try:
        try:
            signal.alarm(720)
            run(board, Path(sys.argv[2]), mark=mark)
        except Exception as error:
            failure = error
        finally:
            # A queued handler may still run after alarm(0).
            armed = False
            signal.alarm(0)
    except TimeoutError as error:
        # The one-shot handler interrupted exception handling or entry into teardown.
        failure = error
        signal.alarm(0)

    if failure is not None:
        receipt(board, "blocked", start, check, failure)
        raise SystemExit(1)
    receipt(board, "admitted", start)


if __name__ == "__main__":
    main()
