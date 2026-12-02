# SPDX-License-Identifier: Apache-2.0
"""Attach Calendar reminders after the registry and notification inbox."""

from fastapi import FastAPI

from ..builtin_apps.calendar.reminders import attach
from ..context import Gateway

ORDER = 312


def register(app: FastAPI, gw: Gateway) -> None:
    attach(app, gw)
