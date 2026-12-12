# SPDX-License-Identifier: Apache-2.0
"""Latitude power and the temporary MAC-scoped PXE window."""

from enum import Enum, auto
import subprocess

import attr
from labgrid import step, target_factory
from labgrid.strategy import Strategy

CONTROL = "/usr/local/bin/latitude-control"


class Status(Enum):
    unknown = auto()
    pxe = auto()
    booted = auto()


@target_factory.reg_driver
@attr.s(eq=False)
class LatitudeStrategy(Strategy):
    bindings = {"power": "ExternalPowerDriver", "console": "ExternalConsoleDriver"}
    status = attr.ib(default=Status.unknown)

    @step(args=["status"])
    def transition(self, status):
        status = Status[status] if isinstance(status, str) else status
        if status is self.status:
            return
        if status is Status.pxe:
            self.prepare_pxe()
            try:
                subprocess.run([CONTROL, "pxe-boot"], check=True, timeout=75)
            except (subprocess.SubprocessError, OSError):
                self.close_pxe()
                raise
        elif status is Status.booted:
            self.close_pxe()
            self.target.activate(self.power)
            self.power.on()
        else:
            raise ValueError(f"Unsupported Latitude status {status}")
        self.status = status

    def prepare_pxe(self):
        self.target.activate(self.power)
        self.power.on()
        self.target.activate(self.console)
        subprocess.run([CONTROL, "pxe-start"], check=True, timeout=60)

    def close_pxe(self):
        subprocess.run([CONTROL, "pxe-stop"], check=True, timeout=30)
        self.status = Status.unknown
