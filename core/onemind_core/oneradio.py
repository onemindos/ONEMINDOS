# SPDX-License-Identifier: Apache-2.0
"""OneRadio (founder 2026-12-06: "ham radio packages and LoRa", Debian native first): GET /v1/oneradio.

One read-only view of the box's radio side, all from what the box itself knows:

- tools: the headless OneRadio core the image installs from Debian 13 (os/rootfs/packages/debian-common.txt), each
  with the version the image's own package list says (/usr/lib/onemind/packages.txt, written by dpkg-query at image
  build). A tool missing from that list is reported missing, never assumed.
- receivers: RTL-SDR dongles on any machine, matched by USB id in its latest heartbeat against the ids Debian's
  rtl-sdr package marks as software radios. Nothing is opened or probed.
- radios: the radio-found cards of GET /v1/radios (USB serial radios: LoRa, Zigbee, Thread).
- kits: the Debian Hamradio blend tasks as OneRadio kits, each package with whether this image has it. A kit counts as
  installed only when its signed system extension is merged (its extension-release file under /usr); building those
  images is not done yet, so `kit_install.available` is false with the reason, and no install request is offered
  (nothing is filed that could not run).
- messages: APRS and LoRa messages on OneMap need a reader of Dire Wolf's KISS port that publishes positions; that is
  not built, so `messages.available` is false with the reason.

The table is sdk/schema/onemind.oneradio.json. Only validated heartbeat profiles reach this (nodes.py).
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from .sections import config_section
from .subjects import _SCHEMA_DIR_CANDIDATES

log = logging.getLogger("onemind.oneradio")

TABLE_FILE = "onemind.oneradio.json"
SCHEMA = "onemind.oneradio/v1"
KIT_EXTENSION_PREFIX = "onemind-oneradio-"   # the extension name of kit <id> is onemind-oneradio-<id>

KIT_INSTALL_REASON = (
    "OneRadio kits are listed but cannot be installed on this box yet. Each kit will be a signed system extension "
    "(systemd-sysext) built from the same Debian 13 packages as the image, so the read-only system stays unchanged; "
    "those kit images are built and signed with the release key after the key ceremony.")
MESSAGES_REASON = (
    "APRS and LoRa messages on the map are not built yet: nothing reads Dire Wolf's KISS port or a LoRa radio "
    "and publishes the positions to OneMap.")

_PKG_LINE = re.compile(r"^([a-z0-9][a-z0-9+.-]*)(?::[a-z0-9]+)? (\S+) (\S+)(?: (\d+))?$")


@config_section("oneradio")
@dataclass(frozen=True)
class OneRadioSettings:
    packages_file: Path = Path("/usr/lib/onemind/packages.txt")          # ONEMIND_ONERADIO_PACKAGES_FILE
    extension_release_dir: Path = Path("/usr/lib/extension-release.d")   # ONEMIND_ONERADIO_EXTENSION_RELEASE_DIR

    def validate(self) -> None:
        if not self.packages_file.is_absolute() or not self.extension_release_dir.is_absolute():
            raise ValueError("ONEMIND_ONERADIO_PACKAGES_FILE and ..._EXTENSION_RELEASE_DIR must be absolute paths")


@lru_cache(maxsize=1)
def table() -> dict:
    """The OneRadio table; {} when the file is missing or unreadable (the view then lists nothing, never guesses)."""
    for d in _SCHEMA_DIR_CANDIDATES:
        p = d / TABLE_FILE
        if p.is_file():
            try:
                doc = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                log.warning("cannot read %s; OneRadio lists nothing", p)
                return {}
            return doc if isinstance(doc, dict) and doc.get("schema") == SCHEMA else {}
    return {}


def read_packages(path: Path) -> dict[str, str] | None:
    """package -> version from the image's packages.txt ("<package> <version> <arch> <KiB>"); None when unreadable."""
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    out: dict[str, str] = {}
    for line in text.splitlines():
        m = _PKG_LINE.match(line.strip())
        if m:
            out[m.group(1)] = m.group(2)
    return out


class OneRadioService:
    """The view. One per gateway (routers/oneradio.py); the radio cards come from RadioService."""

    def __init__(self, settings: OneRadioSettings):
        self.settings = settings

    def _merged_kits(self) -> set[str]:
        """Kit ids whose system extension is merged: /usr/lib/extension-release.d/extension-release.onemind-oneradio-<id>."""
        d = self.settings.extension_release_dir
        try:
            names = [p.name for p in d.iterdir()]
        except OSError:
            return set()
        pre = "extension-release." + KIT_EXTENSION_PREFIX
        return {n[len(pre):] for n in names if n.startswith(pre)}

    def receivers(self, nodes: list[dict]) -> list[dict]:
        rx = table().get("receivers") or {}
        ids = set(rx.get("ids") or [])
        out = []
        for n in nodes:
            for u in (n.get("capabilities") or {}).get("usb") or []:
                if u.get("id") in ids:
                    out.append({"node_id": n["node_id"], "hostname": n.get("hostname"), "node_status": n["status"],
                                "kind": rx.get("kind") or "rtl-sdr", "model": rx.get("model"),
                                "usb_id": u["id"], "usb_port": u.get("port")})
        return out

    def view(self, nodes: list[dict], radio_cards: list[dict]) -> dict:
        doc = table()
        pkgs = read_packages(self.settings.packages_file)
        have = pkgs or {}
        tools = [{"package": t["package"], "command": t.get("command"), "purpose": str(t.get("purpose") or ""),
                  "present": t["package"] in have, "version": have.get(t["package"])}
                 for t in doc.get("core") or [] if isinstance(t, dict) and isinstance(t.get("package"), str)]
        merged = self._merged_kits()
        kits = []
        for k in doc.get("kits") or []:
            if not isinstance(k, dict) or not isinstance(k.get("id"), str):
                continue
            members = [{"name": p["name"], "version": p.get("version"), "installed_kib": p.get("installed_kib"),
                        "gui": p.get("gui") is True, "in_image": p["name"] in have}
                       for p in k.get("packages") or [] if isinstance(p, dict) and isinstance(p.get("name"), str)]
            kits.append({"id": k["id"], "name": str(k.get("name") or k["id"]), "task": str(k.get("task") or ""),
                         "description": str(k.get("description") or ""), "packages": members,
                         "installed": k["id"] in merged})
        return {
            "schema": SCHEMA,
            "package_list": pkgs is not None,
            "tools": tools,
            "receivers": self.receivers(nodes),
            "radios": radio_cards,
            "kits": kits,
            "kit_install": {"available": False, "reason": KIT_INSTALL_REASON},
            "messages": {"available": False, "reason": MESSAGES_REASON},
        }
