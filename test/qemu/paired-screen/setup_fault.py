# SPDX-License-Identifier: Apache-2.0
"""Finite diagnostic vocabulary for authenticated package and runtime admission."""

from contextlib import contextmanager
from subprocess import TimeoutExpired

REASONS = frozenset({
    "plan-record", "archive-origin", "signed-record", "incomplete-plan", "missing-release",
    "http-length", "short-payload", "payload-mismatch", "missing-member", "duplicate-member",
    "member-type", "member-link", "member-mode", "archive-reader", "archive-recheck",
    "runtime-limit", "runtime-collision", "runtime-path", "runtime-link", "runtime-type",
    "runtime-size", "missing-runtime-file", "runtime-file-type", "runtime-mode",
    "firmware-size", "library-resolution", "package-operation", "runtime-operation",
    "environment", "kvm-access", "namespace", "browser-tools", "xkb-identity",
    "display", "blank-browser",
})
CATEGORIES = frozenset({
    "closure", "disk-tool", "emulator", "firmware", "display", "xkb", "loader",
    "display-module", "browser", "isolation",
})


class SetupFault(ValueError):
    def __init__(self, reason, category):
        super().__init__()
        self.reason = reason
        self.category = category


def check(condition, reason, category):
    if not condition:
        raise SetupFault(reason, category)


def category(package):
    return {"qemu-utils": "disk-tool", "qemu-system-x86": "emulator",
            "qemu-system-arm": "emulator", "ovmf": "firmware",
            "qemu-efi-aarch64": "firmware", "qemu-system-gui": "display",
            "xvfb": "display", "x11-xkb-utils": "xkb"}.get(package, "closure")


# The namespace supervisor forwards only these statuses. All other nonzero
# results remain a generic subprocess failure, including crashes and signals.
PREFLIGHT_FAILURES = {
    61: ("environment", "isolation"),
    62: ("kvm-access", "emulator"),
    63: ("namespace", "isolation"),
    64: ("browser-tools", "browser"),
    65: ("xkb-identity", "xkb"),
    66: ("display", "display"),
    67: ("blank-browser", "browser"),
    68: ("library-resolution", "disk-tool"),
    69: ("library-resolution", "emulator"),
    70: ("library-resolution", "display"),
    71: ("library-resolution", "display-module"),
    72: ("missing-runtime-file", "loader"),
    73: ("missing-runtime-file", "disk-tool"),
    74: ("missing-runtime-file", "emulator"),
    75: ("missing-runtime-file", "display"),
    76: ("missing-runtime-file", "display-module"),
    77: ("runtime-mode", "loader"),
    78: ("runtime-mode", "disk-tool"),
    79: ("runtime-mode", "emulator"),
    80: ("runtime-mode", "display"),
    81: ("runtime-file-type", "loader"),
    82: ("runtime-file-type", "disk-tool"),
    83: ("runtime-file-type", "emulator"),
    84: ("runtime-file-type", "display"),
    85: ("runtime-file-type", "display-module"),
}


@contextmanager
def operation(reason, subject):
    """Classify ordinary I/O failures while preserving the global timeout."""
    try:
        yield
    except (SetupFault, TimeoutError, TimeoutExpired):
        raise
    except Exception:
        raise SetupFault(reason, subject) from None
