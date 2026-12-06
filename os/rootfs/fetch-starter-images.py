#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Fetch the starter apps' container images for one CPU into OCI archives that k3s imports at start.

    fetch-starter-images.py <amd64|arm64> <apps-dir> <starter-apps.txt> <out-dir> [--released-at EPOCH]

Alpha worklist item 9 (founder 2026-12-06: "ship more with the image so it is 100% offline"); the pattern is
os/rootfs/fetch-k3s.sh (k3s's own air-gap archive, linked into /data/k3s/agent/images at every k3s start).

What it does, in plain words:
- reads every `image: <ref>@sha256:<digest>` the app's manifests pin (the same images the gateway's install plan
  lists, lifecycle.plan_images; a test compares the two for every starter app);
- downloads the image index by that digest, picks the build for this CPU, then its manifest, config and layers.
  Every byte is checked against its sha256 digest, so the pinned digest pins all of it, as a sha256 in
  versions.lock.yaml pins the k3s archive;
- writes one OCI archive per image. The archive keeps the upstream index (so the digest is the one the app's
  manifest names) and only this CPU's blobs; k3s imports it with all platforms and missing blobs skipped
  (pkg/agent/containerd: WithAllPlatforms(true), WithSkipMissing()). Its `io.containerd.image.name` is the
  digest reference `<registry>/<repository>@sha256:<digest>`, the name kubelet asks the runtime for, so a pod
  that pins the digest finds the image and nothing is pulled;
- writes index.json: the CPU, each archive with its sha256 and size, each app's images and the scan record the
  image ships for it (apps/<id>/scan.json). The gateway reads it for the install plan ("installs offline") and
  the release scan rule (core/onemind_core/appstore/preloaded.py).

An app whose committed scan is missing, failed, unknown about malware, or does not name the exact digests is
left out with a warning (the image still builds: Market apps never hold an OS build). A download that fails or
does not match its digest stops the build, as fetch-k3s.sh does.

Why not skopeo (Debian native first): skopeo copies one platform (`--multi-arch system`, which drops the index
and so the digest the manifest names) or all of them (`--multi-arch all`, two to four times the size), and it
cannot write the `io.containerd.image.name` annotation the runtime looks the image up by. This script uses only
Debian's python3 standard library.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import io
import json
import re
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

INDEX_VERSION = 1
IMAGE_RE = re.compile(r"^\s*(?:-\s*)?image:\s*[\"']?([^\s\"'#]+@sha256:[0-9a-f]{64})[\"']?\s*(?:#.*)?$")
DIGEST_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
INDEX_TYPES = ("application/vnd.oci.image.index.v1+json", "application/vnd.docker.distribution.manifest.list.v2+json")
MANIFEST_TYPES = ("application/vnd.oci.image.manifest.v1+json", "application/vnd.docker.distribution.manifest.v2+json")
ACCEPT = ", ".join(INDEX_TYPES + MANIFEST_TYPES)
MAX_MANIFEST = 4 * 1024 * 1024
MAX_SCAN_AGE_NOTE = dt.timedelta(days=7)


def warn(msg: str) -> None:
    print(f"fetch-starter-images: WARNING: {msg}", file=sys.stderr)


# ---- reading the repository (pure; unit-tested) ------------------------------------------------------------------
def read_list(path: Path) -> list[str]:
    ids = []
    for line in path.read_text(encoding="utf-8").splitlines():
        word = line.split("#", 1)[0].strip()
        if word:
            if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,62}", word):
                raise SystemExit(f"{path}: {word!r} is not an app id")
            ids.append(word)
    if len(set(ids)) != len(ids):
        raise SystemExit(f"{path}: an app is listed twice")
    return ids


def manifest_images(app_dir: Path) -> list[str]:
    """Every digest-pinned image the app's manifests name, in first-seen order, without repeats."""
    seen: list[str] = []
    mdir = app_dir / "manifests"
    for f in sorted(mdir.rglob("*")):
        if f.is_file() and f.suffix in (".yaml", ".yml"):
            for line in f.read_text(encoding="utf-8").splitlines():
                m = IMAGE_RE.match(line)
                if m and m.group(1) not in seen:
                    seen.append(m.group(1))
    return seen


def split_ref(ref: str) -> tuple[str, str, str | None, str]:
    """(registry for the API, repository, tag or None, digest) of `name[:tag]@sha256:...`, normalised as the
    container runtime does: no registry means docker.io, and a one-part Docker Hub name gets library/."""
    name, digest = ref.rsplit("@", 1)
    tag = None
    last = name.rsplit("/", 1)[-1]
    if ":" in last:
        name, tag = name.rsplit(":", 1)
    parts = name.split("/")
    if len(parts) > 1 and ("." in parts[0] or ":" in parts[0] or parts[0] == "localhost"):
        registry, repo = parts[0], "/".join(parts[1:])
    else:
        registry, repo = "docker.io", name
    if registry in ("docker.io", "index.docker.io"):
        registry = "docker.io"
        if "/" not in repo:
            repo = "library/" + repo
    return registry, repo, tag, digest


def digest_name(ref: str) -> str:
    """The name the runtime finds a digest-pinned image by (kubelet's `repo:tag@digest` loses the tag)."""
    registry, repo, _, digest = split_ref(ref)
    return f"{registry}/{repo}@{digest}"


def archive_name(ref: str) -> str:
    _, repo, _, digest = split_ref(ref)
    return re.sub(r"[^a-z0-9.-]+", "-", repo.lower()).strip("-") + "-" + digest.split(":", 1)[1][:12] + ".tar"


def shipped_scan(app_dir: Path, images: list[str]) -> tuple[dict | None, str | None]:
    """(scan facts for index.json, None) when the app's committed scan passed, counted malware on every image,
    and names exactly these digests; (None, why) otherwise."""
    try:
        doc = json.loads((app_dir / "scan.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return None, f"no readable scan.json ({exc.__class__.__name__})"
    if not isinstance(doc, dict) or doc.get("result") != "pass":
        return None, f"its committed scan is {doc.get('result') if isinstance(doc, dict) else 'unreadable'!r}, not a pass"
    try:
        scanned = dt.datetime.fromisoformat(str(doc.get("scanned_at")).replace("Z", "+00:00"))
    except ValueError:
        return None, "its scan has no valid scanned_at"
    if scanned.tzinfo is None:
        return None, "its scan's scanned_at has no time zone"
    recs = [i for i in doc.get("images") or [] if isinstance(i, dict)]
    scanned_digests = {str(i.get("ref", "")).rsplit("@", 1)[-1] for i in recs}
    missing = [r for r in images if r.rsplit("@", 1)[-1] not in scanned_digests]
    if missing:
        return None, "its scan does not name the digest(s) its manifests run: " + ", ".join(missing)
    malware = 0
    for i in recs:
        clam = i.get("clamav") if isinstance(i.get("clamav"), dict) else {}
        infected, sigs = clam.get("infected"), clam.get("signatures")
        if not isinstance(infected, int) or isinstance(infected, bool) or not isinstance(sigs, str) or not sigs \
                or sigs.endswith("-unknown"):
            return None, "its scan does not say whether malware was found"
        malware += infected
    if malware:
        return None, f"its scan found {malware} malware hit(s)"
    return {"scanned_at": scanned.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "result": "pass",
            "malware": 0}, None


def pick_platform(index: dict, arch: str) -> dict:
    """The manifest descriptor for linux/<arch> (arm64: variant v8 or none) in an image index."""
    for m in index.get("manifests") or []:
        p = m.get("platform") or {}
        if p.get("os") == "linux" and p.get("architecture") == arch and (arch != "arm64" or p.get("variant") in (None, "v8")):
            return m
    raise SystemExit(f"no linux/{arch} build in the index")


def oci_index(index_desc: dict, ref: str) -> dict:
    """The archive's own index.json: the upstream index under its digest name and, when the ref has a tag, its tag."""
    registry, repo, tag, _ = split_ref(ref)
    names = [digest_name(ref)] + ([f"{registry}/{repo}:{tag}"] if tag else [])
    manifests = []
    for n in names:
        ann = {"io.containerd.image.name": n}
        if n == names[0] and tag:
            ann["org.opencontainers.image.ref.name"] = tag
        manifests.append({**index_desc, "annotations": ann})
    return {"schemaVersion": 2, "mediaType": "application/vnd.oci.image.index.v1+json", "manifests": manifests}


def write_archive(path: Path, oci: dict, blobs: dict[str, Path]) -> None:
    """A reproducible OCI layout tar: fixed order, owner 0, mode 0644, time 0 (SOURCE_DATE_EPOCH clamps it again)."""
    def add(tf: tarfile.TarFile, name: str, data: bytes | None = None, src: Path | None = None) -> None:
        info = tarfile.TarInfo(name)
        info.mode, info.uid, info.gid, info.mtime, info.uname, info.gname = 0o644, 0, 0, 0, "", ""
        if src is not None:
            info.size = src.stat().st_size
            with src.open("rb") as f:
                tf.addfile(info, f)
        else:
            info.size = len(data or b"")
            tf.addfile(info, io.BytesIO(data or b""))

    with tarfile.open(path, "w", format=tarfile.PAX_FORMAT) as tf:
        add(tf, "oci-layout", json.dumps({"imageLayoutVersion": "1.0.0"}).encode())
        add(tf, "index.json", json.dumps(oci, sort_keys=True, separators=(",", ":")).encode())
        for digest in sorted(blobs):
            add(tf, "blobs/sha256/" + digest.split(":", 1)[1], src=blobs[digest])


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ---- the registry (network) ---------------------------------------------------------------------------------------
class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # we follow redirects ourselves, without the registry token
        return None


class Registry:
    """The anonymous pull side of the OCI distribution API (public images only)."""

    def __init__(self, registry: str, repo: str):
        self.base = "https://" + ("registry-1.docker.io" if registry == "docker.io" else registry)
        self.repo, self.token = repo, None
        self.opener = urllib.request.build_opener(_NoRedirect)

    def _open(self, url: str, accept: str | None = None, auth: bool = True, tries: int = 5):
        for attempt in range(tries):
            headers = {"User-Agent": "onemind-image-build"}
            if accept:
                headers["Accept"] = accept
            if auth and self.token:
                headers["Authorization"] = "Bearer " + self.token
            try:
                return self.opener.open(urllib.request.Request(url, headers=headers), timeout=60)
            except urllib.error.HTTPError as e:
                if e.code in (301, 302, 303, 307, 308) and e.headers.get("Location"):
                    # A blob lives on a CDN: follow it without the registry token (a signed URL refuses a second auth).
                    url, auth = urllib.parse.urljoin(url, e.headers["Location"]), False
                    continue
                if e.code == 401 and auth and self.token is None:
                    self._login(e.headers.get("WWW-Authenticate", ""))
                    continue
                if e.code in (429, 500, 502, 503, 504) and attempt + 1 < tries:
                    time.sleep(2 ** attempt)
                    continue
                raise SystemExit(f"{url}: HTTP {e.code}")
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                if attempt + 1 < tries:
                    time.sleep(2 ** attempt)
                    continue
                raise SystemExit(f"{url}: {e}")
        raise SystemExit(f"{url}: too many redirects or retries")

    def _login(self, challenge: str) -> None:
        p = dict(re.findall(r'(\w+)="([^"]*)"', challenge))
        if not p.get("realm", "").startswith("https://"):
            raise SystemExit(f"{self.base}: unexpected auth challenge")
        q = urllib.parse.urlencode({"service": p.get("service", ""), "scope": f"repository:{self.repo}:pull"})
        with self._open(p["realm"] + "?" + q, auth=False) as r:
            body = json.loads(r.read(MAX_MANIFEST))
        self.token = body.get("token") or body.get("access_token")
        if not self.token:
            raise SystemExit(f"{self.base}: no token for {self.repo}")

    def manifest(self, digest: str) -> tuple[bytes, str]:
        with self._open(f"{self.base}/v2/{self.repo}/manifests/{digest}", ACCEPT) as r:
            body, ctype = r.read(MAX_MANIFEST + 1), r.headers.get("Content-Type", "").split(";")[0].strip()
        if len(body) > MAX_MANIFEST or "sha256:" + hashlib.sha256(body).hexdigest() != digest:
            raise SystemExit(f"{self.repo}@{digest}: the manifest does not match its digest")
        return body, ctype

    def blob(self, digest: str, size: int, dest: Path) -> None:
        h, n = hashlib.sha256(), 0
        with self._open(f"{self.base}/v2/{self.repo}/blobs/{digest}") as r, dest.open("wb") as f:
            for chunk in iter(lambda: r.read(1 << 20), b""):
                h.update(chunk)
                n += len(chunk)
                f.write(chunk)
        if "sha256:" + h.hexdigest() != digest or n != size:
            raise SystemExit(f"{self.repo}: blob {digest} does not match its digest or size")


def fetch_image(ref: str, arch: str, out: Path, work: Path) -> dict:
    registry, repo, _, digest = split_ref(ref)
    reg = Registry(registry, repo)
    body, ctype = reg.manifest(digest)
    top = json.loads(body)
    media = top.get("mediaType") or ctype
    blobs: dict[str, Path] = {}

    def keep(d: str, data: bytes) -> None:
        p = work / d.split(":", 1)[1]
        p.write_bytes(data)
        blobs[d] = p

    keep(digest, body)
    if media in INDEX_TYPES:
        desc = pick_platform(top, arch)
        mbody, _ = reg.manifest(desc["digest"])
        keep(desc["digest"], mbody)
        man, platform_digest = json.loads(mbody), desc["digest"]
    elif media in MANIFEST_TYPES:
        man, platform_digest = top, digest
    else:
        raise SystemExit(f"{ref}: unknown manifest type {media!r}")
    for d in [man["config"]] + list(man.get("layers") or []):
        if not DIGEST_RE.match(str(d.get("digest"))):
            raise SystemExit(f"{ref}: a blob is not a sha256 digest")
        if d["digest"] not in blobs:
            reg.blob(d["digest"], int(d["size"]), work / d["digest"].split(":", 1)[1])
            blobs[d["digest"]] = work / d["digest"].split(":", 1)[1]
    if media in MANIFEST_TYPES:
        cfg = json.loads(blobs[man["config"]["digest"]].read_bytes())
        if cfg.get("os") != "linux" or cfg.get("architecture") != arch:
            raise SystemExit(f"{ref}: a single-platform image for {cfg.get('os')}/{cfg.get('architecture')}, not linux/{arch}")
    desc = {"mediaType": media, "digest": digest, "size": len(body)}
    name = archive_name(ref)
    write_archive(out / name, oci_index(desc, ref), blobs)
    for p in blobs.values():
        p.unlink()
    path = out / name
    return {"ref": ref, "name": digest_name(ref), "digest": digest, "platform_digest": platform_digest,
            "file": name, "sha256": sha256_file(path), "bytes": path.stat().st_size}


def build_index(arch: str, released_at: int | None, images: list[dict], apps: list[dict]) -> dict:
    when = None
    if released_at:
        when = dt.datetime.fromtimestamp(released_at, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {"version": INDEX_VERSION, "arch": arch, "released_at": when, "images": images, "apps": apps,
            "bytes": sum(i["bytes"] for i in images)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("arch", choices=("amd64", "arm64"))
    ap.add_argument("apps_dir", type=Path)
    ap.add_argument("starter_list", type=Path)
    ap.add_argument("out_dir", type=Path)
    ap.add_argument("--released-at", type=int, default=0,
                    help="the release's date (the commit time, as the man pages use); 0 = unknown")
    a = ap.parse_args(argv)
    a.out_dir.mkdir(parents=True, exist_ok=True)
    done: dict[str, dict] = {}
    apps: list[dict] = []
    with tempfile.TemporaryDirectory() as tmp:
        for app_id in read_list(a.starter_list):
            app_dir = a.apps_dir / app_id
            images = manifest_images(app_dir)
            if not images:
                warn(f"{app_id}: left out, its manifests pin no image by digest")
                continue
            scan, why = shipped_scan(app_dir, images)
            if scan is None:
                warn(f"{app_id}: left out, {why}")
                continue
            if a.released_at:
                age = dt.datetime.fromtimestamp(a.released_at, dt.timezone.utc) - dt.datetime.fromisoformat(
                    scan["scanned_at"].replace("Z", "+00:00"))
                if age > MAX_SCAN_AGE_NOTE:
                    warn(f"{app_id}: its scan ({scan['scanned_at']}) is {age.days} days older than this release; "
                         "the owner confirms the scan date when approving (core/onemind_core/appstore/preloaded.py)")
            for ref in images:
                if ref not in done:
                    done[ref] = fetch_image(ref, a.arch, a.out_dir, Path(tmp))
            apps.append({"id": app_id, "images": images, "scan": scan})
    index = build_index(a.arch, a.released_at or None, list(done.values()), apps)
    (a.out_dir / "index.json").write_text(json.dumps(index, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    for app in apps:
        size = sum(done[r]["bytes"] for r in app["images"])
        print(f"starter app {app['id']}: {len(app['images'])} image(s), {size / 1e6:.1f} MB")
    print(f"starter images ({a.arch}): {len(apps)} app(s), {len(done)} image(s), {index['bytes'] / 1e6:.1f} MB "
          "in the image (stored once per A/B slot, and once more on /data after k3s imports them)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
