# SPDX-License-Identifier: Apache-2.0
"""Shared PostgreSQL (DB-SHARED-1): the install hook for `spec.database`.

GET /v1/databases was removed (alpha truth batch): no shipped app declares `spec.database` and no client
called it; SharedPostgres.describe stays for the backups that dump and restore these databases.

Registered before `backups`, which dumps and restores these databases.
"""

from __future__ import annotations

from fastapi import FastAPI

from ..actions import InstallHook
from ..backups.kube import DryKube, Kube
from ..context import Gateway
from ..databases import DatabasesSettings, SharedPostgres


# Route order in the app and in /openapi.json (routers/__init__.py).
ORDER = 190  # before backups, which dumps and restores its databases


def register(app: FastAPI, gw: Gateway) -> None:
    real = gw.executor.name == "kubernetes"
    kube = Kube(gw.settings.kubectl, gw.settings.executor_timeout_s) if real else DryKube()
    pg = SharedPostgres(kube, gw.settings.section(DatabasesSettings), dry_run=not real)
    app.state.databases = pg
    gw.actions.install_hooks.append(InstallHook("database", lambda entry, _action: pg.prepare_install(entry)))
