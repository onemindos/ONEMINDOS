# SPDX-License-Identifier: Apache-2.0
"""Offline model kit loader for the Ollama Market app (task I11).

Reads apps/ollama/models/models.yaml, checks size and sha256 of every GGUF file in the kit folder, and
only then hands the files to a loopback Ollama: each file is uploaded as a blob (POST /api/blobs) and
the model is made with POST /api/create from those blobs. Nothing is pulled from a registry. A single
bad file refuses the whole load before Ollama is touched.

    python -m onemind_core.legacy.modelkit --models-dir /kit --ollama-url http://127.0.0.1:11434
"""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

import httpx
import yaml

# SPDX ids the model kit may carry (open licences only, sovereign-ownership rule).
OPEN_LICENCES = frozenset({"Apache-2.0", "MIT", "BSD-2-Clause", "BSD-3-Clause", "ISC", "MPL-2.0", "CC0-1.0", "CC-BY-4.0"})
ROLES = frozenset({"legacy-default", "legacy-fallback", "embed"})
LOCAL_HOSTS = frozenset({"127.0.0.1", "::1", "ollama.app-ollama.svc.cluster.local"})
FORMAT = "onemind.model-kit/v1"
_ID = re.compile(r"[a-z0-9][a-z0-9.-]{0,63}")
_TAG = re.compile(r"[a-z0-9][a-z0-9_.:/-]{0,127}")
_FILE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}\.gguf")
_SHA = re.compile(r"[0-9a-f]{64}")


class KitError(Exception):
    """The kit is not fit to load; the message says which file or field and why."""


@dataclass(frozen=True)
class KitModel:
    id: str
    role: str
    tag: str
    file: str
    sha256: str
    size: int
    spdx: str
    card_url: str
    parameters: dict


@dataclass(frozen=True)
class Kit:
    models: tuple[KitModel, ...]
    template: str | None


def load_manifest(path: Path) -> Kit:
    try:
        doc = yaml.safe_load(path.read_text())
    except (OSError, yaml.YAMLError) as exc:
        raise KitError(f"cannot read the kit manifest {path.name}: {exc.__class__.__name__}") from None
    if not isinstance(doc, dict) or doc.get("format") != FORMAT or not isinstance(doc.get("models"), list):
        raise KitError(f"{path.name} is not a {FORMAT} manifest")
    template = None
    if doc.get("template_file"):
        name = str(doc["template_file"])
        if "/" in name or name.startswith("."):
            raise KitError("template_file must be a plain file name next to the manifest")
        try:
            template = (path.parent / name).read_text()
        except OSError:
            raise KitError(f"template file {name} is missing") from None
    out: list[KitModel] = []
    for raw in doc["models"]:
        out.append(_model(raw))
    if len({m.id for m in out}) != len(out) or len({m.tag for m in out}) != len(out) or len({m.file for m in out}) != len(out):
        raise KitError("model ids, tags and files must each be unique")
    if sum(m.role == "legacy-default" for m in out) != 1:
        raise KitError("exactly one model must have the role legacy-default")
    return Kit(tuple(out), template)


def _model(raw: object) -> KitModel:
    if not isinstance(raw, dict):
        raise KitError("each model entry must be a mapping")
    get = raw.get
    mid = str(get("id", ""))

    def bad(why: str) -> KitError:
        return KitError(f"model {mid or '?'}: {why}")

    if not _ID.fullmatch(mid):
        raise bad("bad id")
    tag = str(get("tag", ""))
    if not _TAG.fullmatch(tag) or "cloud" in tag.lower():
        raise bad("needs a local Ollama model tag")
    if not _FILE.fullmatch(str(get("file", ""))):
        raise bad("file must be a plain .gguf file name")
    if not _SHA.fullmatch(str(get("sha256", ""))):
        raise bad("sha256 must be 64 lowercase hex digits")
    size = get("size")
    if not isinstance(size, int) or isinstance(size, bool) or size <= 0:
        raise bad("size must be a positive number of bytes")
    if get("spdx") not in OPEN_LICENCES:
        raise bad(f"licence {get('spdx')!r} is not on the open list")
    if not str(get("card_url", "")).startswith("https://"):
        raise bad("card_url must be an https URL")
    if get("role") not in ROLES:
        raise bad("unknown role")
    params = get("parameters") or {}
    if not isinstance(params, dict):
        raise bad("parameters must be a mapping")
    return KitModel(mid, raw["role"], tag, raw["file"], raw["sha256"], size, raw["spdx"], raw["card_url"], params)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def verify(model: KitModel, models_dir: Path) -> Path:
    """The file's path once its size and sha256 match the manifest; KitError otherwise."""
    path = models_dir / model.file
    try:
        size = path.stat().st_size
    except OSError:
        raise KitError(f"{model.file}: missing from the kit folder") from None
    if size != model.size:
        raise KitError(f"{model.file}: size {size} differs from the manifest ({model.size})")
    if sha256_file(path) != model.sha256:
        raise KitError(f"{model.file}: sha256 mismatch, refusing to load it")
    return path


def check_url(url: str) -> str:
    u = urlsplit(url)
    if (u.scheme != "http" or u.hostname not in LOCAL_HOSTS or u.port == 0 or u.username is not None
            or u.path not in {"", "/"} or u.query or u.fragment):
        raise KitError("the model kit loads only into a local Ollama endpoint")
    return url.rstrip("/")


def _blob(path: Path):
    with path.open("rb") as f:
        yield from iter(lambda: f.read(1 << 20), b"")


def install(kit: Kit, models_dir: Path, ollama_url: str, transport: httpx.BaseTransport | None = None) -> list[str]:
    """Verify every file, then create every model from local blobs. Returns the tags created."""
    base = check_url(ollama_url)
    files = {m.id: verify(m, models_dir) for m in kit.models}   # all or nothing: Ollama is not touched on a bad file
    made: list[str] = []
    try:
        with httpx.Client(timeout=httpx.Timeout(600, connect=3), trust_env=False, transport=transport) as http:
            for m in kit.models:
                http.post(f"{base}/api/blobs/sha256:{m.sha256}", content=_blob(files[m.id])).raise_for_status()
                body: dict = {"model": m.tag, "files": {m.file: f"sha256:{m.sha256}"}, "stream": False}
                if m.role != "embed":
                    body["parameters"] = m.parameters
                    if kit.template:
                        body["template"] = kit.template
                elif m.parameters:
                    body["parameters"] = m.parameters
                http.post(f"{base}/api/create", json=body).raise_for_status()
                made.append(m.tag)
    except httpx.HTTPError as exc:
        raise KitError(f"Ollama refused the load: {exc.__class__.__name__}") from None
    return made


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Load the offline model kit into a local Ollama")
    ap.add_argument("--models-dir", type=Path, required=True)
    ap.add_argument("--manifest", type=Path, help="default: models.yaml in --models-dir")
    ap.add_argument("--ollama-url", default="http://127.0.0.1:11434")
    args = ap.parse_args(argv)
    try:
        kit = load_manifest(args.manifest or args.models_dir / "models.yaml")
        for tag in install(kit, args.models_dir, args.ollama_url):
            print(f"loaded {tag}")
    except KitError as exc:
        print(f"model kit refused: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
