# SPDX-License-Identifier: Apache-2.0
"""The local, vector-only subset of the portable Excalidraw scene format."""

import json
import re
from math import isfinite

from ...errors import ApiError

TYPES = {"rectangle", "diamond", "ellipse", "arrow", "line", "freedraw", "text", "frame"}
COLOR = re.compile(r"#(?:[0-9a-f]{3}|[0-9a-f]{4}|[0-9a-f]{6}|[0-9a-f]{8})|transparent", re.IGNORECASE)


def number(value: object) -> bool:
    return type(value) in (int, float) and -1e7 <= value <= 1e7 and isfinite(value)


def valid_element(element: object) -> bool:
    return (isinstance(element, dict) and isinstance(element.get("id"), str) and bool(element["id"])
            and isinstance(element.get("type"), str) and element["type"] in TYPES
            and all(number(element.get(key)) for key in ("x", "y", "width", "height", "angle"))
            and element["width"] >= 0 and element["height"] >= 0
            and element.get("link") is None)


def load(body: str) -> dict:
    def reject_constant(_value):
        raise ValueError("non-finite drawing value")

    scene = json.loads(body, parse_constant=reject_constant)
    if (not isinstance(scene, dict) or scene.get("type") != "excalidraw" or scene.get("version") != 2
            or scene.get("files", {}) != {} or not isinstance(scene.get("elements"), list)
            or not isinstance(scene.get("appState", {}), dict)):
        raise ValueError("unsupported board document")
    settings = scene.get("appState", {})
    color = settings.get("viewBackgroundColor", "#ffffff")
    if set(settings) - {"viewBackgroundColor"} or not isinstance(color, str) or not COLOR.fullmatch(color):
        raise ValueError("unsupported board settings")
    if not all(valid_element(element) for element in scene["elements"]):
        raise ValueError("unsupported board element")
    return scene


def validate_body(body: str) -> None:
    try:
        load(body)
    except (ValueError, RecursionError):
        raise ApiError(422, "conflict", "Boards need a valid Excalidraw vector scene with local elements only") from None


def search_body(body: str) -> str:
    try:
        elements = load(body)["elements"]
    except (ValueError, RecursionError):
        return ""
    return " ".join(element["text"] for element in elements
                    if element["type"] == "text" and not element.get("isDeleted") and isinstance(element.get("text"), str))
