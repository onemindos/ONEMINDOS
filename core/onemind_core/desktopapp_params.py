# SPDX-License-Identifier: Apache-2.0
"""Flatpak action names and input shared by the API and desktop service."""

from typing import Literal

from pydantic import ConfigDict, Field

from .jsonbody import JsonBody

DESKTOP_APP_INSTALL = "desktop.app.install"
APP_ID_RE = r"^[A-Za-z_][A-Za-z0-9_-]*(\.[A-Za-z_][A-Za-z0-9_-]*){2,}$"


class FlatpakAppParams(JsonBody):
    model_config = ConfigDict(extra="forbid")
    app_id: str = Field(pattern=APP_ID_RE, max_length=255)


class LaunchParams(JsonBody):
    """desktop.app.launch: open on the box's own screen (default) or in the streaming session."""

    model_config = ConfigDict(extra="forbid")
    app_id: str = Field(pattern=APP_ID_RE, max_length=255)
    where: Literal["screen", "stream"] = "screen"


class SourceParams(JsonBody):
    """desktop.source.trust|untrust: Flathub is the one source a box can trust."""

    model_config = ConfigDict(extra="forbid")
    source: Literal["flathub"]
