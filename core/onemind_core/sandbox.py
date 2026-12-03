# SPDX-License-Identifier: Apache-2.0
"""The shared sandboxed runner for file parsers (I7; the thumbnail and media-details tasks reuse it).

A parser such as pdftotext reads bytes a person or an app put on the box, so it must never run as the
gateway with the gateway's reach. `sandbox_argv` wraps the command in a transient systemd unit
(systemd-run, man7.org/linux/man-pages/man1/systemd-run.1.html) with:

  PrivateNetwork=yes          no network at all, not even loopback to the box's own services
  MemoryMax / RuntimeMaxSec   a hard memory cap and a hard time limit, enforced by systemd itself
  ProtectSystem=strict        the whole file system read-only
  ProtectHome=yes, PrivateTmp the parser sees no home folders and a private /tmp
  NoNewPrivileges, empty capability set, no devices

The input goes in on stdin and the result comes back on stdout (`--pipe`), so the parser is never given a
path to open. When systemd-run is not there (a Mac, a bare CI container) `available()` is False and callers
skip the job: a parser is never run without its sandbox.
"""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Sequence

DEFAULT_MEMORY = "256M"
DEFAULT_SECONDS = 20
OUTPUT_MAX = 2 * 1024 * 1024  # bytes of output kept; more is cut off


class SandboxError(Exception):
    """The command failed, timed out or could not be started. Carries no file content."""


def sandbox_argv(cmd: Sequence[str], *, memory_max: str = DEFAULT_MEMORY, seconds: int = DEFAULT_SECONDS) -> list[str]:
    if not cmd or not all(isinstance(a, str) for a in cmd):
        raise ValueError("cmd must be a non-empty list of strings")
    props = [
        "PrivateNetwork=yes", f"MemoryMax={memory_max}", "MemorySwapMax=0", f"RuntimeMaxSec={seconds}",
        "ProtectSystem=strict", "ProtectHome=yes", "PrivateTmp=yes", "PrivateDevices=yes", "NoNewPrivileges=yes",
        "CapabilityBoundingSet=", "RestrictAddressFamilies=AF_UNIX", "LockPersonality=yes", "MemoryDenyWriteExecute=yes",
        "RestrictNamespaces=yes", "SystemCallFilter=@system-service", "SystemCallErrorNumber=EPERM",
        "TasksMax=16", "LimitCORE=0", "LimitNOFILE=64",
    ]
    argv = ["systemd-run", "--quiet", "--wait", "--pipe", "--collect"]
    for p in props:
        argv += ["--property", p]
    return [*argv, "--", *cmd]


def available(program: str) -> bool:
    return shutil.which("systemd-run") is not None and shutil.which(program) is not None


def run_sandboxed(cmd: Sequence[str], data: bytes, *, memory_max: str = DEFAULT_MEMORY, seconds: int = DEFAULT_SECONDS,
                  prefix: Sequence[str] | None = None) -> bytes:
    """Run `cmd` with `data` on stdin; return stdout. `prefix` replaces the sandbox wrapper (tests only)."""
    argv = list(prefix) + list(cmd) if prefix is not None else sandbox_argv(cmd, memory_max=memory_max, seconds=seconds)
    try:
        # shell is never used: argv only, so no file name or text can become a command.
        done = subprocess.run(argv, input=data, capture_output=True, timeout=seconds + 5, check=False)  # noqa: S603
    except subprocess.TimeoutExpired:
        raise SandboxError("timed out") from None
    except OSError as exc:
        raise SandboxError(f"could not start: {exc.__class__.__name__}") from None
    if done.returncode != 0:
        raise SandboxError(f"exit {done.returncode}")
    return done.stdout[:OUTPUT_MAX]
