# SPDX-License-Identifier: Apache-2.0
"""Verified offline basemap packs on the app's volume."""
from __future__ import annotations

import base64
import hashlib
import os
import re
import shutil
import tempfile
import threading
import urllib.request
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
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
from . import map_extract

PACK_ID_PATTERN = r"^[a-z0-9][a-z0-9-]{0,63}$"
PackID = Annotated[str, Field(pattern=PACK_ID_PATTERN, max_length=64)]
Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
RegionName = Annotated[str, Field(min_length=1, max_length=160)]
PackBytes = Annotated[int, Field(gt=0, le=2**63 - 1)]
PACK_FILE = "archive.pmtiles"
RECORD_FILE = "pack.json"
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


class RemovePack(Record):
    pack_id: PackID


class InstalledPack(Record):
    id: PackID
    region: RegionName
    bytes: PackBytes
    sha256: Digest
    installed_at: AwareDatetime
    # Only set on packs cut on this box: "extracted" (cut from a source the box did not hash-check) or
    # "extracted-verified" (cut from a local planet whose SHA-256 matched the signed catalogue).
    provenance: Literal["extracted", "extracted-verified"] | None = None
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


class Region(AvailableRegion):
    url: str = Field(max_length=4096)

    @field_validator("url")
    @classmethod
    def _https(cls, value: str) -> str:
        if any(ord(c) <= 32 or ord(c) >= 127 for c in value) or "\\" in value:
            raise ValueError("invalid region URL")
        url = urlsplit(value)
        if url.scheme != "https" or not url.hostname or url.username is not None or url.fragment:
            raise ValueError("region URL must be HTTPS without credentials or fragments")
        if url.port not in (None, 443):
            raise ValueError("region URL must use the HTTPS port")
        return value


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


def _load_signed(path: Path, key_path: Path) -> RegionCatalog:
    key = serialization.load_pem_public_key(_limited(key_path, 4096))
    if not isinstance(key, Ed25519PublicKey):
        raise ValueError("map region catalogue requires an Ed25519 public key")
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


def _open_download(region: Region):
    # Only the verified catalog supplies this URL. Use default TLS verification, no environment
    # proxies, and no redirects to unsigned targets.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
    request = urllib.request.Request(region.url, headers={"User-Agent": "onemind-map-packs"})
    return opener.open(request, timeout=30)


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
        gateway.actions.register_type("map.pack.remove", FeatureAction(
            "write", self._remove, requesters, check=self._check_remove, params_model=RemovePack,
            check_request=self._request_remove, background=True,
        ))

    def _root(self) -> Path:
        path = self.settings.packs_dir
        if path is None:
            # A box without the Offline Maps volume is a state the owner can change (install and
            # provision the app), not a server fault: a request to add or remove a pack conflicts with it.
            raise ApiError(409, "conflict", "Offline Maps is not set up on this box: no map packs volume is configured",
                           reason="map_storage_not_configured")
        if path.is_symlink() or not path.is_dir():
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

    def _catalog(self) -> dict[str, Region]:
        return self._verified(_load_catalog)

    def _verified(self, load):
        path, key = self.settings.region_catalog, self.settings.region_key_file
        if path is None or not os.path.lexists(path) or not os.path.lexists(key):
            # A fresh box ships no signed region catalogue or key until the owner provisions them:
            # not set up is a state the owner can change, so adding a pack is a 409 with a reason.
            # Installed packs stay listable and removable, which never needs the catalogue.
            raise ApiError(409, "conflict", "Offline map regions are not set up on this box: "
                           "no signed region catalogue and key are installed", reason="map_catalog_not_configured")
        try:
            return load(path, key)
        except (OSError, ValueError, InvalidSignature, UnsupportedAlgorithm, RecursionError):
            raise ApiError(503, "unavailable", "No verified map region catalog is available",
                           reason="map_catalog_unavailable") from None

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

    def list(self, region_id: str | None = None) -> Packs:
        if self.settings.packs_dir is None and region_id is None:
            return Packs(packs=[], free_bytes=None)
        root = self._root()
        preview = {"available_region": self._region(region_id)} if region_id is not None else {}
        try:
            packs = [pack for folder in sorted(root.iterdir()) if not folder.name.startswith(".")
                     if (pack := self._installed(folder)) is not None]
        except OSError:
            raise ApiError(503, "unavailable", "The map packs volume could not be read",
                           reason="map_storage_unavailable") from None
        return Packs(packs=packs, free_bytes=self._usage(root).free, **preview)

    @contextmanager
    def open_archive(self, pack_id: str) -> Iterator[tuple[int, os.stat_result, str]]:
        """Pin the installed archive for the duration of a download or range read."""
        missing = ApiError(404, "not_found", "Map pack not found")
        if self.settings.packs_dir is None or not re.fullmatch(PACK_ID_PATTERN, pack_id):
            raise missing
        unavailable = ApiError(503, "unavailable", "The map packs volume could not be read",
                               reason="map_storage_unavailable")
        try:
            root_fd = os.open(self.settings.packs_dir, paths.O_DIR)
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
        try:
            if st.st_size != pack.bytes:
                raise missing
            yield fd, st, pack.sha256
        finally:
            os.close(fd)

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
    def _download(region: Region, output: Path, report: Callable[[str, int], None]) -> None:
        seen = 0
        pct = 0
        digest = hashlib.sha256()
        report("Downloading map region", pct)
        with _open_download(region) as response, output.open("xb") as archive:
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
