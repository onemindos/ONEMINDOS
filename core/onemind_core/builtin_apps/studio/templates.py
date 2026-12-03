# SPDX-License-Identifier: Apache-2.0
"""Bundled Studio templates. Only these images and commands can be planned here."""

import yaml

from ...appstore.compose import convert
from ...catalog import MANIFEST
from ...errors import ApiError

# Docker Hub manifest list for stable-alpine, 2026-11-30, with amd64 and arm64.
# https://hub.docker.com/v2/repositories/nginx/nginx-unprivileged/tags/stable-alpine
# https://github.com/nginx/docker-nginx-unprivileged (default port 8080; UID/GID 101)
HTTP_IMAGE = "docker.io/nginx/nginx-unprivileged:stable-alpine@sha256:00dd7b9d89a7683b2681184cbaa9535aa98d93d3a138ddd9ad323a16f000e35c"
HTTP_TEMPLATE = {
    "id": "private-web", "name": "Private web service",
    "description": "An unprivileged NGINX service that serves the built-in welcome page.", "image": HTTP_IMAGE,
}
HTTP_COMPOSE = f"""services:
  web:
    image: {HTTP_IMAGE}
    user: "101:101"
    expose: [8080]
    mem_limit: 64m
"""


def templates() -> dict:
    return {"templates": [HTTP_TEMPLATE.copy()]}

def template_files(app_id: str, name: str) -> dict[str, str]:
    converted = convert(HTTP_COMPOSE, app_id, name)
    if not converted.ok:
        raise ApiError(422, "conflict", "the bundled Studio template did not convert")
    manifest = yaml.safe_load(converted.files[MANIFEST])
    # NGINX and the unprivileged container recipe, respectively.
    # https://github.com/nginx/nginx/blob/master/LICENSE
    # https://github.com/nginx/docker-nginx-unprivileged/blob/main/LICENSE
    manifest["metadata"].update({
        "license": "BSD-2-Clause AND Apache-2.0", "licenceClass": "L1",
        "source": "https://github.com/nginx/docker-nginx-unprivileged",
    })
    converted.files[MANIFEST] = "# SPDX-License-Identifier: Apache-2.0\n" + yaml.safe_dump(manifest, sort_keys=False)
    return converted.files
