# SPDX-License-Identifier: Apache-2.0
"""Verified offline basemap packs on the app's volume."""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import shutil
import stat
import tempfile
import threading
import urllib.request
import zipfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit

from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator

from ..actions import FeatureAction
from ..auth import Principal
from ..context import Gateway
from ..errors import ApiError
from ..executors import ExecResult
from ..files import paths
from ..files.errors import FilesError
from ..ledger import Action
from ..sections import config_section
from . import map_extract, map_import, map_tak
from .map_import import ImportProblem

PACK_ID_PATTERN = r"^[a-z0-9][a-z0-9-]{0,63}$"
PackID = Annotated[str, Field(pattern=PACK_ID_PATTERN, max_length=64)]
Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
RegionName = Annotated[str, Field(min_length=1, max_length=160)]
PackBytes = Annotated[int, Field(gt=0, le=2**63 - 1)]
PACK_FILE = "archive.pmtiles"
RECORD_FILE = "pack.json"
CATALOGUE_DIR = ".catalogue"
CATALOGUE_FILES = ("regions.json", "regions.json.sig", "regions.pub")
SOURCE_FILE = "source.json"
MAX_RECORD_BYTES = 4096
MAX_REGIONS_BYTES = 512 * 1024
CHUNK_BYTES = 1024 * 1024


@config_section("map")
@dataclass(frozen=True)
class MapSettings:
    # Gateway-side path to the Offline Maps app volume's maps/packs directory.
    packs_dir: Path | None = None
    region_catalog: Path | None = None
    region_key_file: Path = Path("/usr/lib/onemind/keys/map-regions.pub")
    # Where `map.pack.extract` cuts regions from: a local planet .pmtiles file (USB or disk, no network) or an
    # HTTPS URL of any host. Unset means extraction is not set up. The owner picks it; no host is built in.
    planet_source: str | None = None
    pmtiles_bin: str = "pmtiles"
    extract_timeout_s: float = 6 * 3600.0
    # Tier 3: the full planet as a pack. Off until the owner of a big box turns it on.
    planet_pack: bool = False
    # Tier 4: serve this box's packs to joined boxes (the listing says so), and the joined boxes this box may
    # fetch from (HTTPS base URLs on the mesh) with the read token file the serving box issued.
    share_packs: bool = False
    peers: tuple[str, ...] = ()
    peer_token_file: Path | None = None
    # Built-in packs in the read-only image (os/rootfs/fetch-basemap.sh): the zoom 0-6 world overview, so the map is
    # never blank. Listed after the owner's own packs, which win; never added, removed or exported.
    builtin_dir: Path | None = Path("/usr/lib/onemind/maps")
    # The read-only offline place index (towns and cities, GeoNames) the onboarding and the Map search: geo/places.py.
    places_index: Path | None = Path("/usr/lib/onemind/maps/places/cities.sqlite")


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class AddPack(Record):
    region_id: PackID
    expected_bytes: PackBytes | None = None
    expected_sha256: Digest | None = None


class ExtractPack(Record):
    """Cut a region from the planet source: by catalogue area name, or by a custom box (west,south,east,north)."""
    name: PackID | None = None
    bbox: list[float] | None = Field(default=None, min_length=4, max_length=4)
    pack_id: PackID | None = None
    maxzoom: int = Field(default=map_extract.MAX_ZOOM, ge=0, le=map_extract.MAX_ZOOM)
    verify_source: bool = False


class PlanetPack(Record):
    """Install the whole planet as one pack. The caller states the signed size, so a big download is never a surprise."""
    expected_bytes: PackBytes
    expected_sha256: Digest


class FetchPeer(Record):
    """Copy an installed pack from a joined box. The size and hash come from that box's pack list; both are checked."""
    peer: str = Field(min_length=1, max_length=2048)
    pack_id: PackID
    expected_bytes: PackBytes
    expected_sha256: Digest


class TakExport(Record):
    pack_id: PackID


class RemovePack(Record):
    pack_id: PackID


class InstalledPack(Record):
    id: PackID
    region: RegionName
    bytes: PackBytes
    sha256: Digest
    installed_at: AwareDatetime
    # Where the archive came from: the signed region catalogue, or a file the owner put on the box.
    # "builtin": shipped read-only in the OS image, the same on every box.
    source: Literal["catalogue", "import", "builtin"] = "catalogue"
    # Only set on packs cut on this box: "extracted" (cut from a source the box did not hash-check) or
    # "extracted-verified" (cut from a local planet whose SHA-256 matched the signed catalogue).
    # "peer" / "peer-verified": copied from a joined box (the second also matched the signed catalogue).
    provenance: Literal["extracted", "extracted-verified", "peer", "peer-verified"] | None = None
    bbox: list[float] | None = None


class AvailableRegion(Record):
    id: PackID
    region: RegionName
    bytes: PackBytes
    sha256: Digest


class Packs(Record):
    packs: list[InstalledPack]
    # None when this box has no volume configured: there is no disk to measure.
    free_bytes: int | None = Field(ge=0)
    available_region: AvailableRegion | None = None
    # Whether this box serves its packs to joined boxes (an owner setting).
    sharing: bool = False


def _https_url(value: str) -> str:
    if any(ord(c) <= 32 or ord(c) >= 127 for c in value) or "\\" in value:
        raise ValueError("invalid URL")
    url = urlsplit(value)
    if url.scheme != "https" or not url.hostname or url.username is not None or url.fragment:
        raise ValueError("URL must be HTTPS without credentials or fragments")
    if url.port not in (None, 443):
        raise ValueError("URL must use the HTTPS port")
    return value


class Region(AvailableRegion):
    url: str = Field(max_length=4096)

    @field_validator("url")
    @classmethod
    def _https(cls, value: str) -> str:
        return _https_url(value)


class CatalogueRegion(AvailableRegion):
    installed: bool


class Regions(Record):
    # not_configured: no catalogue and key on this box; unavailable: installed but it does not verify.
    state: Literal["not_configured", "unavailable", "ready"]
    regions: list[CatalogueRegion]
    url: str | None = None
    key_sha256: Digest | None = None
    fetched_at: AwareDatetime | None = None
    problem: str | None = None


class ImportFile(Record):
    name: str
    bytes: int = Field(ge=0)
    format: Literal["pmtiles", "mbtiles", "unknown"]
    ok: bool
    problem: str | None = None
    min_zoom: int | None = None
    max_zoom: int | None = None


class Imports(Record):
    folder: str
    files: list[ImportFile]


class SetCatalogue(Record):
    # Both are optional so a refresh needs neither; the first time, both are required (checked at request).
    url: Annotated[str, Field(max_length=4096)] | None = None
    public_key: Annotated[str, Field(max_length=4096)] | None = None

    @field_validator("url")
    @classmethod
    def _https(cls, value: str | None) -> str | None:
        return None if value is None else _https_url(value)

    @field_validator("public_key")
    @classmethod
    def _ed25519(cls, value: str | None) -> str | None:
        if value is not None:
            _parse_key(value.encode())
        return value


class ImportPack(Record):
    file: Annotated[str, Field(pattern=map_import.FILE_PATTERN, max_length=200)]
    id: PackID | None = None
    region: RegionName | None = None
class Area(Record):
    """A named box a pack can be cut from. Signed with the catalogue, so a name always means the same box."""
    id: PackID
    region: RegionName
    bbox: list[float] = Field(min_length=4, max_length=4)

    @field_validator("bbox")
    @classmethod
    def _box(cls, value: list[float]) -> list[float]:
        return list(map_extract.parse_bbox(value))


class Planet(Record):
    """The signed hash of the planet file, so a local copy can be checked before it is trusted as a source."""
    bytes: PackBytes
    sha256: Digest


class RegionCatalog(Record):
    format: Literal["onemind.map.regions/v1"] = Field(alias="schema")
    regions: list[Region] = Field(max_length=4096)
    areas: list[Area] = Field(default_factory=list, max_length=4096)
    planet: Planet | None = None


def _limited(path: Path, limit: int) -> bytes:
    with path.open("rb") as file:
        data = file.read(limit + 1)
    if len(data) > limit:
        raise ValueError("file is too large")
    return data


def _parse_key(pem: bytes) -> Ed25519PublicKey:
    key = serialization.load_pem_public_key(pem)
    if not isinstance(key, Ed25519PublicKey):
        raise ValueError("map region catalogue requires an Ed25519 public key")
    return key


def _key_sha256(key: Ed25519PublicKey) -> str:
    raw = key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return hashlib.sha256(raw).hexdigest()


def _load_signed(path: Path, key_path: Path) -> RegionCatalog:
    key = _parse_key(_limited(key_path, 4096))
    data = _limited(path, MAX_REGIONS_BYTES)
    sig = base64.b64decode(_limited(path.with_name(path.name + ".sig"), 512).strip(), validate=True)
    key.verify(sig, data)
    catalog = RegionCatalog.model_validate_json(data)
    if len({area.id for area in catalog.areas}) != len(catalog.areas):
        raise ValueError("duplicate map area ids")
    return catalog


def _load_catalog(path: Path, key_path: Path) -> dict[str, Region]:
    regions = _load_signed(path, key_path).regions
    indexed = {region.id: region for region in regions}
    if len(indexed) != len(regions):
        raise ValueError("duplicate map region ids")
    return indexed


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _open_url(url: str, token: str | None = None):
    # Default TLS verification, no environment proxies, and no redirects to unsigned targets.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
    headers = {"User-Agent": "onemind-map-packs", **({"Authorization": f"Bearer {token}"} if token else {})}
    request = urllib.request.Request(url, headers=headers)
    return opener.open(request, timeout=30)


def _open_download(region: Region, token: str | None = None):
    # Only the verified catalog (or an approved peer box, with its token) supplies this URL.
    return _open_url(region.url, token)


def _open_catalogue(url: str):
    # The owner approved this URL (map.catalogue.set); what comes back is trusted only after it verifies.
    return _open_url(url)


class MapPacks:
    def __init__(self, gateway: Gateway, settings: MapSettings):
        self.gateway, self.settings = gateway, settings
        self._mutations = threading.Lock()
        requesters = frozenset({"person", "agent"})
        gateway.actions.register_type("map.pack.add", FeatureAction(
            "write", self._add, requesters, check=self._check_add, params_model=AddPack,
            plan_for=self._render_add, background=True,
        ))
        gateway.actions.register_type("map.pack.extract", FeatureAction(
            "write", self._extract, requesters, check=self._check_extract, params_model=ExtractPack,
            plan_for=self._render_extract, background=True,
        ))
        gateway.actions.register_type("map.pack.planet", FeatureAction(
            "write", self._planet, requesters, check=self._check_planet, params_model=PlanetPack,
            plan_for=self._render_planet, background=True,
        ))
        gateway.actions.register_type("map.pack.fetch_peer", FeatureAction(
            "write", self._fetch_peer, requesters, check=self._check_peer, params_model=FetchPeer,
            plan_for=self._render_peer, background=True,
        ))
        gateway.actions.register_type("map.pack.tak_export", FeatureAction(
            "write", self._tak, requesters, check=self._check_tak, params_model=TakExport,
            plan_for=self._render_tak, background=True,
        ))
        gateway.actions.register_type("map.pack.remove", FeatureAction(
            "write", self._remove, requesters, check=self._check_remove, params_model=RemovePack,
            check_request=self._request_remove, background=True,
        ))
        gateway.actions.register_type("map.catalogue.set", FeatureAction(
            "write", self._catalogue_set, frozenset({"person"}), check=self._check_catalogue,
            params_model=SetCatalogue, plan_for=self._render_catalogue, background=True,
        ))
        gateway.actions.register_type("map.pack.import", FeatureAction(
            "write", self._import, requesters, check=self._check_import, params_model=ImportPack,
            plan_for=self._render_import, background=True,
        ))

    def _root(self) -> Path:
        path = self.settings.packs_dir
        if path is None:
            # A box without the Offline Maps volume is a state the owner can change (install and
            # provision the app), not a server fault: a request to add or remove a pack conflicts with it.
            raise ApiError(409, "conflict", "Offline Maps is not set up on this box: no map packs volume is configured",
                           reason="map_storage_not_configured")
        try:
            missing = path.is_symlink() or not path.is_dir()
        except OSError:
            # Configured but out of reach (a parent folder the gateway may not enter, as on the alpha lab box):
            # the same fault as a volume that did not mount, never a 500.
            raise ApiError(503, "unavailable", "The map packs volume could not be read",
                           reason="map_storage_unavailable") from None
        if missing:
            # Configured but missing: the volume did not mount, which is a real fault on this box.
            raise ApiError(503, "unavailable", "The map packs volume is not mounted", reason="map_storage_unavailable")
        return path

    @staticmethod
    def _usage(root: Path):
        try:
            return shutil.disk_usage(root)
        except OSError:
            raise ApiError(503, "unavailable", "The map packs volume could not be read",
                           reason="map_storage_unavailable") from None

    def _catalog_files(self) -> tuple[Path, Path] | None:
        """The catalogue and key in force: the owner's (set with map.catalogue.set) or the one the image ships."""
        root = self.settings.packs_dir
        if root is not None:
            owned = root / CATALOGUE_DIR
            files = [owned / name for name in CATALOGUE_FILES]
            if not owned.is_symlink() and all(f.is_file() and not f.is_symlink() for f in files):
                return files[0], files[2]
        path, key = self.settings.region_catalog, self.settings.region_key_file
        if path is None or not os.path.lexists(path) or not os.path.lexists(key):
            return None
        return path, key

    def _catalogue_source(self) -> dict:
        root = self.settings.packs_dir
        if root is None:
            return {}
        try:
            data = json.loads(_limited(root / CATALOGUE_DIR / SOURCE_FILE, MAX_RECORD_BYTES))
        except (OSError, ValueError, RecursionError):
            return {}
        return data if isinstance(data, dict) else {}

    def _catalog(self) -> dict[str, Region]:
        return self._verified(_load_catalog)

    def _verified(self, load):
        """Run `load` (the region index, or the whole signed catalogue with areas and planet) on the catalogue
        in force; not set up is a 409, a catalogue that fails verification a 503."""
        files = self._catalog_files()
        if files is None:
            # A fresh box ships no signed region catalogue or key until the owner provisions them:
            # not set up is a state the owner can change, so adding a pack is a 409 with a reason.
            # Installed packs stay listable and removable, which never needs the catalogue.
            raise ApiError(409, "conflict", "Offline map regions are not set up on this box: "
                           "no signed region catalogue and key are installed", reason="map_catalog_not_configured")
        try:
            return load(*files)
        except (OSError, ValueError, InvalidSignature, UnsupportedAlgorithm, RecursionError):
            raise ApiError(503, "unavailable", "No verified map region catalog is available",
                           reason="map_catalog_unavailable") from None

    def regions(self) -> Regions:
        """The verified catalogue for the owner to pick from. Never an error for a box that has none."""
        files = self._catalog_files()
        if files is None:
            return Regions(state="not_configured", regions=[])
        source = self._catalogue_source()
        info = {"url": source.get("url") if isinstance(source.get("url"), str) else None}
        try:
            key = _parse_key(_limited(files[1], 4096))
            catalog = _load_catalog(*files)
            info["key_sha256"] = _key_sha256(key)
            if isinstance(source.get("fetched_at"), str):
                info["fetched_at"] = datetime.fromisoformat(source["fetched_at"])
            have = {p.id for p in self.list().packs}
        except ApiError:
            have = set()
        except (OSError, ValueError, InvalidSignature, UnsupportedAlgorithm, RecursionError):
            return Regions(state="unavailable", regions=[], url=info["url"],
                           problem="The installed catalogue does not verify against its key.")
        rows = [CatalogueRegion(installed=r.id in have, **r.model_dump(include=set(AvailableRegion.model_fields)))
                for r in catalog.values()]
        return Regions(state="ready", regions=rows, **info)

    def _region(self, region_id: str) -> Region:
        region = self._catalog().get(region_id)
        if region is None:
            raise ApiError(404, "not_found", "Map region not found")
        return region

    @staticmethod
    def _installed(folder: Path) -> InstalledPack | None:
        try:
            archive = folder / PACK_FILE
            record = folder / RECORD_FILE
            if folder.is_symlink() or archive.is_symlink() or record.is_symlink():
                return None
            pack = InstalledPack.model_validate_json(_limited(record, MAX_RECORD_BYTES))
            if pack.id == folder.name and archive.is_file() and archive.stat().st_size == pack.bytes:
                return pack
        except (OSError, ValueError, RecursionError):
            return None
        return None

    def _builtin(self) -> list[InstalledPack]:
        """The packs the image ships. A folder only counts when its record says it is built in."""
        root = self.settings.builtin_dir
        try:
            if root is None or root.is_symlink() or not root.is_dir():
                return []
            folders = sorted(root.iterdir())
        except OSError:
            return []
        return [pack for folder in folders if not folder.name.startswith(".") and re.fullmatch(PACK_ID_PATTERN, folder.name)
                if (pack := self._installed(folder)) is not None and pack.source == "builtin"]

    def _with_builtin(self, owned: list[InstalledPack]) -> list[InstalledPack]:
        have = {pack.id for pack in owned}
        return owned + [pack for pack in self._builtin() if pack.id not in have]

    def _sharing(self) -> dict:
        # Only said when on, so a box that does not share lists exactly what it always did.
        return {"sharing": True} if self.settings.share_packs else {}

    def list(self, region_id: str | None = None) -> Packs:
        if self.settings.packs_dir is None and region_id is None:
            return Packs(packs=self._builtin(), free_bytes=None, **self._sharing())
        root = self._root()
        preview = {"available_region": self._region(region_id)} if region_id is not None else {}
        try:
            packs = [pack for folder in sorted(root.iterdir()) if not folder.name.startswith(".")
                     if (pack := self._installed(folder)) is not None]
        except OSError:
            raise ApiError(503, "unavailable", "The map packs volume could not be read",
                           reason="map_storage_unavailable") from None
        return Packs(packs=self._with_builtin(packs), free_bytes=self._usage(root).free, **self._sharing(), **preview)

    @contextmanager
    def open_archive(self, pack_id: str) -> Iterator[tuple[int, os.stat_result, str]]:
        """Pin the installed archive for the duration of a download or range read: the owner's pack, else a built-in one."""
        if not re.fullmatch(PACK_ID_PATTERN, pack_id):
            raise ApiError(404, "not_found", "Map pack not found")
        try:
            opened = self._open_in(self.settings.packs_dir, pack_id)
        except ApiError:
            builtin = self.settings.builtin_dir
            if builtin is None or pack_id not in {pack.id for pack in self._builtin()}:
                raise
            opened = self._open_in(builtin, pack_id)
        fd, st, digest = opened
        try:
            yield fd, st, digest
        finally:
            os.close(fd)

    def _open_in(self, root: Path | None, pack_id: str) -> tuple[int, os.stat_result, str]:
        missing = ApiError(404, "not_found", "Map pack not found")
        if root is None:
            raise missing
        unavailable = ApiError(503, "unavailable", "The map packs volume could not be read",
                               reason="map_storage_unavailable")
        try:
            root_fd = os.open(root, paths.O_DIR)
        except OSError:
            raise unavailable from None
        try:
            # Opening both files through the same directory descriptor keeps an atomic pack
            # replacement from pairing a new archive with the old catalogue record.
            with paths.dir_at(root_fd, (pack_id,)) as folder:
                record_fd, _ = paths.open_file_at(folder, RECORD_FILE)
                try:
                    record = os.read(record_fd, MAX_RECORD_BYTES + 1)
                finally:
                    os.close(record_fd)
                if len(record) > MAX_RECORD_BYTES:
                    raise missing
                pack = InstalledPack.model_validate_json(record)
                if pack.id != pack_id:
                    raise missing
                fd, st = paths.open_file_at(folder, PACK_FILE)
        except FilesError as exc:
            raise (unavailable if exc.status == 503 else missing) from None
        except (ValueError, RecursionError):
            raise missing from None
        except OSError:
            raise unavailable from None
        finally:
            os.close(root_fd)
        if st.st_size != pack.bytes:
            os.close(fd)
            raise missing
        return fd, st, pack.sha256

    def _add_plan(self, region_id: str) -> tuple[Path, Region]:
        root = self._root()
        region = self._region(region_id)
        target = root / region.id
        if target.exists() or target.is_symlink():
            raise ApiError(409, "conflict", "That map pack is already installed", reason="map_pack_exists")
        usage = self._usage(root)
        reserve = (usage.total + 9) // 10
        if region.bytes > usage.free - reserve:
            raise ApiError(409, "conflict", "Installing this map pack would leave less than 10% free disk",
                           reason="map_disk_reserve")
        return root, region

    def _extract_plan(self, params: dict) -> tuple[Path, dict]:
        """Everything an extract needs, checked now. Returns the packs root and the plan the owner approves."""
        root = self._root()
        body = ExtractPack.model_validate(params)
        if (body.name is None) == (body.bbox is None):
            raise ApiError(422, "conflict", "Give either a region name or a bounding box, not both")
        try:
            source = map_extract.check_source(self.settings.planet_source)
        except ValueError as exc:
            raise ApiError(409, "conflict", f"Map extraction is not set up on this box: {exc}",
                           reason="map_source_not_configured") from None
        signed = None
        if body.name is not None:
            signed = self._verified(_load_signed)
            area = next((a for a in signed.areas if a.id == body.name), None)
            if area is None:
                raise ApiError(404, "not_found", "Map area not found in the signed catalogue")
            bbox, pack_id, label = area.bbox, area.id, area.region
        else:
            try:
                bbox = list(map_extract.parse_bbox(body.bbox))
            except ValueError as exc:
                raise ApiError(422, "conflict", str(exc)) from None
            pack_id = body.pack_id or map_extract.bbox_pack_id(bbox)
            label = f"custom area {map_extract.bbox_arg(bbox)}"
        kind = map_extract.source_kind(source)
        if body.verify_source:
            if kind != "local":
                raise ApiError(409, "conflict", "Only a local planet file can be hash-checked",
                               reason="map_source_unverifiable")
            signed = signed or self._verified(_load_signed)
            if signed.planet is None:
                raise ApiError(409, "conflict", "The signed catalogue has no planet hash to check against",
                               reason="map_source_unverifiable")
        target = root / pack_id
        if target.exists() or target.is_symlink():
            raise ApiError(409, "conflict", "That map pack is already installed", reason="map_pack_exists")
        usage = self._usage(root)
        if usage.free <= (usage.total + 9) // 10:
            raise ApiError(409, "conflict", "There is less than 10% free disk for a new map pack",
                           reason="map_disk_reserve")
        origin = "a local planet file" if kind == "local" else "a remote planet source"
        trust = "hash-checked" if body.verify_source else "checked, not signed"
        return root, {
            "summary": f"Cut {label} at zoom 0-{body.maxzoom} from {origin} ({trust}).",
            "extract": {
                "pack_id": pack_id, "region": label, "bbox": bbox, "maxzoom": body.maxzoom,
                "source_kind": kind, "verify_source": body.verify_source,
                "source_sha256": hashlib.sha256(source.encode()).hexdigest(),
            },
        }

    def _render_extract(self, params: dict) -> dict:
        return self._extract_plan(params)[1]

    def _check_extract(self, action: Action) -> str | None:
        try:
            _, plan = self._extract_plan(action.params)
        except ApiError as exc:
            return str(exc)
        if (action.plan or {}).get("extract") != plan["extract"]:
            return "The map extract plan changed. Request it again."
        return None

    def _extract(self, action: Action, finish: Callable[[ExecResult], None]) -> None:
        with self._mutations:
            try:
                root, plan = self._extract_plan(action.params)
                if (action.plan or {}).get("extract") != plan["extract"]:
                    raise ApiError(409, "stale_precondition", "The map extract plan changed. Request it again.",
                                   reason="map_region_changed")
                job, report = plan["extract"], self.gateway.actions.progress_reporter(action)
                source = self.settings.planet_source
                provenance = "extracted"
                if job["verify_source"]:
                    report("Checking the planet file against the signed hash", 1)
                    planet = self._verified(_load_signed).planet
                    digest, size = map_extract.file_sha256(Path(source))
                    if (digest, size) != (planet.sha256, planet.bytes):
                        raise ValueError("the local planet file does not match the signed hash")
                    provenance = "extracted-verified"
                with tempfile.TemporaryDirectory(prefix=".map-stage-", dir=root) as stage:
                    staged = Path(stage) / "pack"
                    staged.mkdir()
                    report("Cutting the map region", 10)
                    map_extract.extract(self.settings.pmtiles_bin, source, staged / PACK_FILE, job["bbox"],
                                        job["maxzoom"], self.settings.extract_timeout_s)
                    report("Verifying the new pack", 90)
                    sha, size = map_extract.file_sha256(staged / PACK_FILE)
                    pack = InstalledPack(id=job["pack_id"], region=job["region"], bytes=size, sha256=sha,
                                         installed_at=self.gateway.clock(), provenance=provenance,
                                         bbox=job["bbox"])
                    (staged / RECORD_FILE).write_text(pack.model_dump_json(), encoding="utf-8")
                    staged.chmod(0o755)
                    for file in (PACK_FILE, RECORD_FILE):
                        (staged / file).chmod(0o644)
                    staged.rename(root / pack.id)
            except ApiError as exc:
                finish(ExecResult("failed", str(exc)))
                return
            except (OSError, ValueError) as exc:
                finish(ExecResult("failed", f"Map region could not be cut: {exc}"[:300]))
                return
            self.gateway.events.publish_event("map", "pack_added", {"pack_id": pack.id, "bytes": pack.bytes},
                                              action_id=action.id)
            report("Map pack installed", 100)
            finish(ExecResult("succeeded", "Map pack installed"))

    # ---- tier 3, 4 and 5: planet pack, box-to-box sharing, TAK export (all in map_tiers.py's helpers below)

    def _room(self, root: Path, need: int, what: str) -> None:
        usage = self._usage(root)
        if need > usage.free - (usage.total + 9) // 10:
            raise ApiError(409, "conflict", f"{what} would leave less than 10% free disk", reason="map_disk_reserve")

    def _install_staged(self, root: Path, pack: InstalledPack, fill: Callable[[Path], None]) -> None:
        """Fill a staging folder with the archive, verify it against the pack record, then rename it into place."""
        with tempfile.TemporaryDirectory(prefix=".map-stage-", dir=root) as stage:
            staged = Path(stage) / "pack"
            staged.mkdir()
            fill(staged / PACK_FILE)
            sha, size = map_extract.file_sha256(staged / PACK_FILE)
            if (sha, size) != (pack.sha256, pack.bytes):
                raise ValueError("the pack failed its length or SHA-256 check")
            (staged / RECORD_FILE).write_text(pack.model_dump_json(), encoding="utf-8")
            staged.chmod(0o755)
            for file in (PACK_FILE, RECORD_FILE):
                (staged / file).chmod(0o644)
            staged.rename(root / pack.id)

    def _run_install(self, action: Action, finish: Callable[[ExecResult], None], plan, fill_for, done: str) -> None:
        with self._mutations:
            try:
                root, pack, *rest = plan(action)
                report = self.gateway.actions.progress_reporter(action)
                self._install_staged(root, pack, fill_for(pack, report, *rest))
            except ApiError as exc:
                finish(ExecResult("failed", str(exc)))
                return
            except (OSError, ValueError) as exc:
                finish(ExecResult("failed", f"{done} failed: {exc}"[:300]))
                return
            self.gateway.events.publish_event("map", "pack_added", {"pack_id": pack.id, "bytes": pack.bytes},
                                              action_id=action.id)
            report(f"{done}: installed", 100)
            finish(ExecResult("succeeded", "Map pack installed"))

    @staticmethod
    def _same(action: Action, key: str, plan: dict) -> None:
        if (action.plan or {}).get(key) != plan[key]:
            raise ApiError(409, "stale_precondition", "The map plan changed. Request it again.",
                           reason="map_region_changed")

    # tier 3: the full planet
    def _planet_plan(self, params: dict) -> tuple[Path, dict, Region | None]:
        root = self._root()
        body = PlanetPack.model_validate(params)
        if not self.settings.planet_pack:
            raise ApiError(409, "conflict", "The full planet is off on this box: an owner has to turn it on",
                           reason="map_planet_not_enabled")
        planet = self._verified(_load_signed).planet
        if planet is None:
            raise ApiError(409, "conflict", "The signed catalogue has no planet size and hash",
                           reason="map_source_unverifiable")
        if (body.expected_bytes, body.expected_sha256) != (planet.bytes, planet.sha256):
            raise ApiError(409, "stale_precondition", "The planet changed. Check its signed size again.",
                           reason="map_region_changed")
        try:
            source = map_extract.check_source(self.settings.planet_source)
        except ValueError as exc:
            raise ApiError(409, "conflict", f"Map extraction is not set up on this box: {exc}",
                           reason="map_source_not_configured") from None
        kind = map_extract.source_kind(source)
        if kind == "local" and Path(source).stat().st_size != planet.bytes:
            raise ApiError(409, "conflict", "The local planet file is not the signed size",
                           reason="map_source_unverifiable")
        if (root / "planet").exists() or (root / "planet").is_symlink():
            raise ApiError(409, "conflict", "That map pack is already installed", reason="map_pack_exists")
        self._room(root, planet.bytes, "Installing the planet")
        job = {"pack_id": "planet", "bytes": planet.bytes, "sha256": planet.sha256, "source_kind": kind,
               "source_sha256": hashlib.sha256(source.encode()).hexdigest()}
        plan = {"summary": f"Install the full planet ({planet.bytes:,} bytes) from "
                           f"{'a local file' if kind == 'local' else 'a remote source'}, hash-checked against the signed catalogue.",
                "planet": job}
        region = None
        if kind == "remote":
            region = Region(id="planet", region="Planet", bytes=planet.bytes, sha256=planet.sha256, url=source)
        return root, plan, region

    def _render_planet(self, params: dict) -> dict:
        return self._planet_plan(params)[1]

    def _check_planet(self, action: Action) -> str | None:
        try:
            self._same(action, "planet", self._planet_plan(action.params)[1])
        except ApiError as exc:
            return str(exc)
        return None

    def _planet(self, action: Action, finish: Callable[[ExecResult], None]) -> None:
        def plan(act):
            root, plan_, region = self._planet_plan(act.params)
            self._same(act, "planet", plan_)
            job = plan_["planet"]
            pack = InstalledPack(id="planet", region="Planet", bytes=job["bytes"], sha256=job["sha256"],
                                 installed_at=self.gateway.clock())
            return root, pack, region

        def fill_for(pack, report, region):
            source = self.settings.planet_source
            if region is not None:
                return lambda out: self._download(region, out, report)

            def copy(out: Path) -> None:
                report("Copying the planet file", 1)
                with Path(source).open("rb") as src, out.open("xb") as dst:
                    shutil.copyfileobj(src, dst, CHUNK_BYTES)
                    dst.flush()
                    os.fsync(dst.fileno())
            return copy
        self._run_install(action, finish, plan, fill_for, "Planet pack")

    # tier 4: copy a pack from a joined box
    def _peer_plan(self, params: dict) -> tuple[Path, dict, Region, str]:
        root = self._root()
        body = FetchPeer.model_validate(params)
        peer = body.peer.rstrip("/")
        if peer not in {p.rstrip("/") for p in self.settings.peers}:
            raise ApiError(409, "conflict", "That box is not one of the joined boxes this box may fetch map packs from",
                           reason="map_peer_not_allowed")
        if self.settings.peer_token_file is None:
            raise ApiError(409, "conflict", "Pack sharing is not set up on this box: no peer read token is installed",
                           reason="map_peer_not_configured")
        region = Region(id=body.pack_id, region=f"shared pack {body.pack_id}", bytes=body.expected_bytes,
                        sha256=body.expected_sha256, url=f"{peer}/v1/map/packs/{body.pack_id}/archive")
        try:
            signed = self._catalog().get(body.pack_id)
        except ApiError as exc:
            if exc.reason != "map_catalog_not_configured":
                raise
            signed = None
        if signed is not None and (signed.bytes, signed.sha256) != (body.expected_bytes, body.expected_sha256):
            raise ApiError(409, "conflict", "The pack on the other box does not match the signed catalogue",
                           reason="map_peer_mismatch")
        target = root / body.pack_id
        if target.exists() or target.is_symlink():
            raise ApiError(409, "conflict", "That map pack is already installed", reason="map_pack_exists")
        self._room(root, body.expected_bytes, "Copying this pack")
        trust = "matches the signed catalogue" if signed is not None else "checked against the size and hash you gave, not signed"
        job = {"pack_id": body.pack_id, "bytes": body.expected_bytes, "sha256": body.expected_sha256,
               "peer_sha256": hashlib.sha256(peer.encode()).hexdigest(), "signed": signed is not None}
        plan = {"summary": f"Copy map pack {body.pack_id} ({body.expected_bytes:,} bytes) from a joined box; {trust}.",
                "peer": job}
        return root, plan, region, "peer-verified" if signed is not None else "peer"

    def _render_peer(self, params: dict) -> dict:
        return self._peer_plan(params)[1]

    def _check_peer(self, action: Action) -> str | None:
        try:
            self._same(action, "peer", self._peer_plan(action.params)[1])
        except ApiError as exc:
            return str(exc)
        return None

    def _peer_token(self) -> str:
        try:
            token = _limited(self.settings.peer_token_file, 512).decode("ascii").strip()
        except (OSError, ValueError):
            raise ValueError("the peer read token could not be read") from None
        if not token or not token.isprintable() or " " in token:
            raise ValueError("the peer read token is not valid")
        return token

    def _fetch_peer(self, action: Action, finish: Callable[[ExecResult], None]) -> None:
        def plan(act):
            root, plan_, region, provenance = self._peer_plan(act.params)
            self._same(act, "peer", plan_)
            job = plan_["peer"]
            pack = InstalledPack(id=job["pack_id"], region=region.region, bytes=job["bytes"], sha256=job["sha256"],
                                 installed_at=self.gateway.clock(), provenance=provenance)
            return root, pack, region

        def fill_for(pack, report, region):
            token = self._peer_token()
            # _download checks the length and SHA-256 as the bytes arrive; _install_staged checks the file again.
            return lambda out: self._download(region, out, report, lambda r: _open_download(r, token))
        self._run_install(action, finish, plan, fill_for, "Copying the pack")

    # tier 5: TAK data package
    def _tak_plan(self, pack_id: str) -> tuple[Path, InstalledPack]:
        root, pack = self._remove_plan(pack_id)
        self._room(root, 2 * pack.bytes, "Exporting this pack")
        return root, pack

    def _render_tak(self, params: dict) -> dict:
        _, pack = self._tak_plan(params["pack_id"])
        return {"summary": f"Build a TAK map package (MBTiles in a data package) from {pack.region} for ATAK and iTAK.",
                "tak": {"pack_id": pack.id, "sha256": pack.sha256}}

    def _check_tak(self, action: Action) -> str | None:
        try:
            self._same(action, "tak", self._render_tak(action.params))
        except ApiError as exc:
            return str(exc)
        return None

    def _tak(self, action: Action, finish: Callable[[ExecResult], None]) -> None:
        with self._mutations:
            try:
                root, pack = self._tak_plan(action.params["pack_id"])
                self._same(action, "tak", self._render_tak(action.params))
                report = self.gateway.actions.progress_reporter(action)
                folder = root / pack.id
                report("Checking the pack", 5)
                if map_extract.file_sha256(folder / PACK_FILE) != (pack.sha256, pack.bytes):
                    raise ValueError("the installed pack no longer matches its record")
                with tempfile.TemporaryDirectory(prefix=".map-stage-", dir=root) as stage:
                    out = Path(stage) / map_tak.TAK_FILE
                    report("Converting to MBTiles", 20)
                    map_tak.build(folder / PACK_FILE, pack.id, pack.region, pack.sha256, out, Path(stage))
                    out.chmod(0o644)
                    os.replace(out, folder / map_tak.TAK_FILE)
            except ApiError as exc:
                finish(ExecResult("failed", str(exc)))
                return
            except (OSError, ValueError, zipfile.BadZipFile) as exc:
                finish(ExecResult("failed", f"TAK package failed: {exc}"[:300]))
                return
            report("TAK package ready", 100)
            finish(ExecResult("succeeded", "TAK package ready"))

    @contextmanager
    def open_tak(self, pack_id: str) -> Iterator[tuple[int, os.stat_result, str]]:
        """Pin the exported TAK package of an installed pack for a download."""
        missing = ApiError(404, "not_found", "No TAK package has been exported for that pack")
        if self.settings.packs_dir is None or not re.fullmatch(PACK_ID_PATTERN, pack_id):
            raise missing
        try:
            root_fd = os.open(self.settings.packs_dir, paths.O_DIR)
        except OSError:
            raise ApiError(503, "unavailable", "The map packs volume could not be read",
                           reason="map_storage_unavailable") from None
        try:
            with paths.dir_at(root_fd, (pack_id,)) as folder:
                fd, st = paths.open_file_at(folder, map_tak.TAK_FILE)
        except (FilesError, OSError):
            raise missing from None
        finally:
            os.close(root_fd)
        try:
            yield fd, st, f"{pack_id}-tak.zip"
        finally:
            os.close(fd)

    def _remove_plan(self, pack_id: str) -> tuple[Path, InstalledPack]:
        root = self._root()
        # Action params are checked against the strict identifier model before reaching here.
        installed = self._installed(root / pack_id)
        if installed is None:
            raise ApiError(404, "not_found", "Map pack not found")
        return root, installed

    @staticmethod
    def _download_snapshot(region: Region) -> dict:
        return {
            **region.model_dump(exclude={"url"}),
            "source_sha256": hashlib.sha256(region.url.encode()).hexdigest(),
        }

    def _render_add(self, params: dict) -> dict:
        _, region = self._add_plan(params["region_id"])
        if (params.get("expected_bytes", region.bytes) != region.bytes
                or params.get("expected_sha256", region.sha256) != region.sha256):
            raise ApiError(409, "stale_precondition", "The map region changed. Check its download size again.",
                           reason="map_region_changed")
        return {
            "summary": f"Download {region.region} ({region.bytes:,} bytes) for offline use.",
            "download": self._download_snapshot(region),
        }

    def _approved_add_plan(self, action: Action) -> tuple[Path, Region]:
        root, region = self._add_plan(action.params["region_id"])
        if (action.plan or {}).get("download") != self._download_snapshot(region):
            raise ApiError(409, "stale_precondition", "The map download plan changed. Request it again.",
                           reason="map_region_changed")
        return root, region

    def _request_remove(self, params: dict, _: Principal) -> None:
        self._remove_plan(params["pack_id"])

    def _check_add(self, action: Action) -> str | None:
        try:
            self._approved_add_plan(action)
        except ApiError as exc:
            return str(exc)
        return None

    def _check_remove(self, action: Action) -> str | None:
        try:
            self._remove_plan(action.params["pack_id"])
        except ApiError as exc:
            return str(exc)
        return None

    @staticmethod
    def _download(region: Region, output: Path, report: Callable[[str, int], None], opener=None) -> None:
        seen = 0
        pct = 0
        digest = hashlib.sha256()
        report("Downloading map region", pct)
        with (opener or _open_download)(region) as response, output.open("xb") as archive:
            while chunk := response.read(CHUNK_BYTES):
                seen += len(chunk)
                if seen > region.bytes:
                    raise ValueError("map pack exceeds its signed size")
                digest.update(chunk)
                archive.write(chunk)
                next_pct = min(99, seen * 100 // region.bytes)
                if next_pct > pct:
                    pct = next_pct
                    report("Downloading map region", pct)
            if seen != region.bytes or digest.hexdigest() != region.sha256:
                raise ValueError("map pack failed its signed length or SHA-256 check")
            archive.flush()
            os.fsync(archive.fileno())

    def _add(self, action: Action, finish: Callable[[ExecResult], None]) -> None:
        with self._mutations:
            try:
                root, region = self._approved_add_plan(action)
                report = self.gateway.actions.progress_reporter(action)
                pack = InstalledPack(id=region.id, region=region.region, bytes=region.bytes,
                                     sha256=region.sha256, installed_at=self.gateway.clock())
                with tempfile.TemporaryDirectory(prefix=".map-stage-", dir=root) as stage:
                    staged = Path(stage) / "pack"
                    staged.mkdir()
                    self._download(region, staged / PACK_FILE, report)
                    (staged / RECORD_FILE).write_text(pack.model_dump_json(), encoding="utf-8")
                    staged.chmod(0o755)
                    for file in (PACK_FILE, RECORD_FILE):
                        (staged / file).chmod(0o644)
                    staged.rename(root / region.id)
            except ApiError as exc:
                finish(ExecResult("failed", str(exc)))
                return
            except (OSError, ValueError):
                finish(ExecResult("failed", "Map pack could not be downloaded and verified"))
                return
            self.gateway.events.publish_event("map", "pack_added", {"pack_id": pack.id, "bytes": pack.bytes},
                                              action_id=action.id)
            report("Map pack installed", 100)
            finish(ExecResult("succeeded", "Map pack installed"))

    def _remove(self, action: Action, finish: Callable[[ExecResult], None]) -> None:
        with self._mutations:
            try:
                root, pack = self._remove_plan(action.params["pack_id"])
                with tempfile.TemporaryDirectory(prefix=".map-stage-", dir=root) as stage:
                    (root / pack.id).rename(Path(stage) / "removed")
            except ApiError as exc:
                finish(ExecResult("failed", str(exc)))
                return
            except OSError:
                finish(ExecResult("failed", "Map pack could not be removed"))
                return
            self.gateway.events.publish_event("map", "pack_removed", {"pack_id": pack.id, "bytes": pack.bytes},
                                              action_id=action.id)
            finish(ExecResult("succeeded", "Map pack removed"))

    # ---- the owner's catalogue: where the signed region list comes from, and the key that vouches for it

    def _catalogue_inputs(self, params: dict) -> tuple[str, bytes, str]:
        """The URL and key a map.catalogue.set would use: what was given, else what is stored."""
        files = self._catalog_files()
        url = params.get("url") or self._catalogue_source().get("url")
        pem = params["public_key"].encode() if params.get("public_key") else None
        if pem is None and files is not None:
            try:
                pem = _limited(files[1], 4096)
            except OSError:
                pem = None
        if not isinstance(url, str) or pem is None:
            raise ApiError(409, "conflict", "Give both the catalogue URL and its public key the first time",
                           reason="map_catalogue_incomplete")
        return url, pem, _key_sha256(_parse_key(pem))

    def _render_catalogue(self, params: dict) -> dict:
        self._root()
        url, _, fingerprint = self._catalogue_inputs(params)
        return {
            "summary": f"Use the map region catalogue at {url}, signed by the key with SHA-256 {fingerprint[:16]}.",
            "catalogue": {"url": url, "key_sha256": fingerprint},
        }

    def _check_catalogue(self, action: Action) -> str | None:
        try:
            plan = self._render_catalogue(action.params)
        except (ApiError, ValueError) as exc:
            return str(exc)
        if (action.plan or {}).get("catalogue") != plan["catalogue"]:
            return "The map catalogue settings changed. Request it again."
        return None

    @staticmethod
    def _fetch(url: str, limit: int) -> bytes:
        with _open_catalogue(url) as response:
            data = response.read(limit + 1)
        if len(data) > limit:
            raise ValueError("catalogue is too large")
        return data

    def _catalogue_set(self, action: Action, finish: Callable[[ExecResult], None]) -> None:
        with self._mutations:
            try:
                root = self._root()
                url, pem, fingerprint = self._catalogue_inputs(action.params)
                with tempfile.TemporaryDirectory(prefix=".map-stage-", dir=root) as stage:
                    fresh = Path(stage) / "new"
                    fresh.mkdir()
                    try:
                        body = self._fetch(url, MAX_REGIONS_BYTES)
                        sig = self._fetch(url + ".sig", 512)
                    except (OSError, ValueError):
                        raise ApiError(409, "conflict", "The catalogue could not be downloaded from that address",
                                       reason="map_catalogue_fetch_failed") from None
                    (fresh / "regions.json").write_bytes(body)
                    (fresh / "regions.json.sig").write_bytes(sig)
                    (fresh / "regions.pub").write_bytes(pem)
                    try:
                        regions = _load_catalog(fresh / "regions.json", fresh / "regions.pub")
                    except (OSError, ValueError, InvalidSignature, UnsupportedAlgorithm, RecursionError):
                        raise ApiError(409, "conflict", "That catalogue does not verify against the public key, "
                                       "so nothing was changed", reason="map_catalogue_unverified") from None
                    (fresh / SOURCE_FILE).write_text(json.dumps({
                        "url": url, "key_sha256": fingerprint,
                        "fetched_at": self.gateway.clock().isoformat()}), encoding="utf-8")
                    fresh.chmod(0o755)
                    for file in fresh.iterdir():
                        file.chmod(0o644)
                    target = root / CATALOGUE_DIR
                    if target.is_symlink():
                        raise ApiError(409, "conflict", "The catalogue folder is not a plain folder")
                    if target.exists():
                        target.rename(Path(stage) / "old")
                    fresh.rename(target)
            except ApiError as exc:
                finish(ExecResult("failed", str(exc)))
                return
            except OSError:
                finish(ExecResult("failed", "The map catalogue could not be saved"))
                return
            self.gateway.events.publish_event("map", "catalogue_set", {"regions": len(regions)}, action_id=action.id)
            finish(ExecResult("succeeded", f"Map catalogue saved with {len(regions)} regions"))

    # ---- a map file the owner put on the box (their own planet, a region they built)

    def _inbox(self) -> Path:
        return self._root() / map_import.INBOX

    def imports(self) -> Imports:
        """The files waiting in the `.incoming` folder, each checked. Makes the folder so the owner can fill it."""
        inbox = self._inbox()
        try:
            inbox.mkdir(mode=0o755, exist_ok=True)
            names = sorted(e.name for e in inbox.iterdir())
        except OSError:
            raise ApiError(503, "unavailable", "The map packs volume could not be read",
                           reason="map_storage_unavailable") from None
        files: list[ImportFile] = []
        for name in names[:200]:
            if not map_import.valid_name(name) or name.startswith("."):
                continue
            try:
                head, size = self._read_head(inbox / name)
            except OSError:
                continue
            kind = map_import.sniff(head)
            try:
                info = map_import.inspect(head, size)
                files.append(ImportFile(name=name, bytes=size, format=kind, ok=True,
                                        min_zoom=info.min_zoom, max_zoom=info.max_zoom))
            except ImportProblem as problem:
                files.append(ImportFile(name=name, bytes=size, format=kind, ok=False, problem=problem.message))
        return Imports(folder=map_import.INBOX, files=files)

    @staticmethod
    def _read_head(path: Path) -> tuple[bytes, int]:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_NONBLOCK", 0))
        try:
            st = os.fstat(fd)
            if not stat.S_ISREG(st.st_mode):
                raise OSError("not a regular file")
            return os.read(fd, map_import.HEADER_BYTES), st.st_size
        finally:
            os.close(fd)

    def _import_plan(self, params: dict) -> tuple[Path, Path, os.stat_result, map_import.MapFile, str, str]:
        root = self._root()
        name = params["file"]
        src = root / map_import.INBOX / name
        try:
            head, size = self._read_head(src)
            st = src.lstat()
        except OSError:
            raise ApiError(404, "not_found", "That map file is not in the .incoming folder",
                           reason="map_import_missing") from None
        try:
            info = map_import.inspect(head, size)
        except ImportProblem as problem:
            raise ApiError(422, "conflict", problem.message, reason=problem.reason) from None
        stem = name.rsplit(".", 1)[0] if "." in name else name
        pack_id = params.get("id") or map_import.slug(stem)
        if not re.fullmatch(PACK_ID_PATTERN, pack_id):
            raise ApiError(422, "conflict", "Give the map a short name made of letters, digits and dashes",
                           reason="map_import_bad_id")
        region = (params.get("region") or re.sub(r"[_\s]+", " ", stem).strip() or pack_id)[:160]
        target = root / pack_id
        if target.exists() or target.is_symlink():
            raise ApiError(409, "conflict", "That map pack is already installed", reason="map_pack_exists")
        return root, src, st, info, pack_id, region

    def _render_import(self, params: dict) -> dict:
        _, _, st, info, pack_id, region = self._import_plan(params)
        return {
            "summary": f"Add {region} ({st.st_size:,} bytes, zoom {info.min_zoom} to {info.max_zoom}) "
                       f"from a map file on this box's storage.",
            "import": {"file": params["file"], "id": pack_id, "region": region,
                       "bytes": st.st_size, "mtime_ns": st.st_mtime_ns},
        }

    def _check_import(self, action: Action) -> str | None:
        try:
            plan = self._render_import(action.params)
        except ApiError as exc:
            return str(exc)
        if (action.plan or {}).get("import") != plan["import"]:
            return "The map file changed after it was requested. Request it again."
        return None

    def _import(self, action: Action, finish: Callable[[ExecResult], None]) -> None:
        with self._mutations:
            try:
                root, src, st, _, pack_id, region = self._import_plan(action.params)
                if (action.plan or {}).get("import", {}).get("mtime_ns") != st.st_mtime_ns:
                    raise ApiError(409, "stale_precondition", "The map file changed after it was requested",
                                   reason="map_import_changed")
                report = self.gateway.actions.progress_reporter(action)
                digest = hashlib.sha256()
                seen, pct = 0, 0
                report("Checking the map file", pct)
                fd = os.open(src, os.O_RDONLY | os.O_NOFOLLOW)
                try:
                    opened = os.fstat(fd)
                    if (opened.st_ino, opened.st_dev) != (st.st_ino, st.st_dev):
                        raise ApiError(409, "stale_precondition", "The map file changed after it was requested",
                                       reason="map_import_changed")
                    while chunk := os.read(fd, CHUNK_BYTES * 8):
                        digest.update(chunk)
                        seen += len(chunk)
                        if (next_pct := min(99, seen * 100 // max(1, opened.st_size))) > pct:
                            pct = next_pct
                            report("Checking the map file", pct)
                finally:
                    os.close(fd)
                if seen != st.st_size or src.lstat().st_mtime_ns != st.st_mtime_ns:
                    raise ApiError(409, "stale_precondition", "The map file changed while it was being read",
                                   reason="map_import_changed")
                pack = InstalledPack(id=pack_id, region=region, bytes=seen, sha256=digest.hexdigest(),
                                     installed_at=self.gateway.clock(), source="import")
                with tempfile.TemporaryDirectory(prefix=".map-stage-", dir=root) as stage:
                    staged = Path(stage) / "pack"
                    staged.mkdir()
                    # A hard link on the same volume: no second copy of a planet-sized file, and a failure
                    # below only removes the link, never the owner's file.
                    os.link(src, staged / PACK_FILE)
                    (staged / RECORD_FILE).write_text(pack.model_dump_json(), encoding="utf-8")
                    staged.chmod(0o755)
                    for file in (PACK_FILE, RECORD_FILE):
                        (staged / file).chmod(0o644)
                    staged.rename(root / pack_id)
                try:
                    src.unlink()
                except OSError:
                    pass  # the pack is installed; a leftover link in .incoming is harmless
            except ApiError as exc:
                finish(ExecResult("failed", str(exc)))
                return
            except OSError:
                finish(ExecResult("failed", "The map file could not be read and installed"))
                return
            self.gateway.events.publish_event("map", "pack_added", {"pack_id": pack.id, "bytes": pack.bytes},
                                              action_id=action.id)
            report("Map pack installed", 100)
            finish(ExecResult("succeeded", "Map pack installed"))
