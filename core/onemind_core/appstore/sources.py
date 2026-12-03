# SPDX-License-Identifier: Apache-2.0
"""Community catalog sources (contract §12.22, PD-12): Git repositories pinned to a commit.

umbrelOS follows the branch head of every store repository and runs its hooks as root on the
host. Here a source is a URL plus a 40-hex commit, added and moved only by an owner-approved
request (`source.add`, `source.move`), fetched exactly at that commit, and nothing in it ever
executes on the host:

- git runs with an argv list (no shell), a fresh empty config (no system or global files), hooks
  pointed at /dev/null, symlinks checked out as plain files, no submodules, no LFS filters, only
  the https transport, no redirects, a timeout, and size and file-count limits on the checkout;
- the checkout is read as data: manifests are parsed with yaml.safe_load and checked;
- app ids must start with `<source name>-`, and an id the official catalog has is ignored;
- a source app's tier is at most `community`, and its own `scan.json` is ignored: installing it
  needs the gateway's **on-box** scan record for the pinned commit (static checks of the
  manifests plus an image scan) that passed and is at most 7 days old.

Without an image scanner on the box (CORE-DEPLOY-2 brings the Trivy/ClamAV job) the image check
is `unavailable` and the record is `fail`: source apps can be browsed but not installed.
"""

from __future__ import annotations

import ipaddress
import logging
import os
import re
import shutil
import subprocess
import uuid
from urllib.parse import urlsplit
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Protocol

import yaml

from ..catalog import APP_ID_RE, MANIFEST, AppEntry
from ..notify.channels import DeliveryError, _addresses, check_address
from ..scan import ScanRecord
from .compose import ComposeError, check_expansion
from .store import AppStoreRepository, Source, SourceScan

log = logging.getLogger("onemind.appstore")

NAME_RE = re.compile(r"^[a-z0-9]([-a-z0-9]{0,18}[a-z0-9])?$")
COMMIT_RE = re.compile(r"^[0-9a-f]{40}$")
REF_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,98}[A-Za-z0-9]$|^[A-Za-z0-9]$")
URL_RE = re.compile(r"^https://[A-Za-z0-9.-]+(:[0-9]{1,5})?(/[A-Za-z0-9._~%/+-]*)?$")
DIGEST_IMAGE_RE = re.compile(r"^[a-z0-9][a-z0-9._/:-]*(:[A-Za-z0-9._-]+)?@sha256:[0-9a-f]{64}$")
MAX_MANIFEST_BYTES = 256 * 1024
MAX_YAML_BYTES = 1024 * 1024
# What an app may ship (the install sandbox's allowlist, sdk/policy/app-objects.yaml).
ALLOWED_KINDS = frozenset({
    ("apps/v1", "Deployment"), ("apps/v1", "StatefulSet"), ("batch/v1", "Job"), ("batch/v1", "CronJob"),
    ("v1", "Service"), ("v1", "ConfigMap"), ("v1", "Secret"), ("v1", "PersistentVolumeClaim"),
    ("v1", "ServiceAccount"), ("policy/v1", "PodDisruptionBudget"), ("autoscaling/v2", "HorizontalPodAutoscaler"),
    ("rbac.authorization.k8s.io/v1", "Role"), ("rbac.authorization.k8s.io/v1", "RoleBinding"),
})
KUSTOMIZE_REFUSED = ("helmCharts", "helmChartInflationGenerator", "generators", "transformers", "validators")


def param_problems(name: object = None, url: object = None, commit: object = None) -> list[str]:
    problems = []
    if name is not None and (not isinstance(name, str) or not NAME_RE.match(name)):
        problems.append("name must be a DNS label of at most 20 characters")
    if url is not None:
        if not isinstance(url, str) or len(url) > 500 or not URL_RE.match(url) or ".." in url:
            problems.append("url must be https://host/path with no user info, query or fragment")
    if commit is not None and (not isinstance(commit, str) or not COMMIT_RE.match(commit)):
        problems.append("commit must be a full 40-character lowercase hex commit id")
    return problems


class FetchError(Exception):
    pass


def host_problem(url: str, resolve: Callable[[str], list] = _addresses) -> str | None:
    """Why the gateway must not connect to this URL's host, or None.

    A source URL is typed by an owner and approved by an owner, so a host on the local network
    (a Gitea on the LAN) is allowed: the approval card names it. What is never allowed is a target
    that makes the gateway an SSRF relay: link-local (cloud metadata 169.254.169.254), loopback
    (the gateway's own admin ports and the cluster), multicast, unspecified and reserved addresses.
    Reuses the notification channels' check_address (an owner-added channel may reach the LAN too).
    """
    host = urlsplit(url).hostname
    if not host:
        return "the url has no host"
    try:
        addrs = resolve(host)
    except DeliveryError as exc:
        return str(exc)
    for addr in addrs:
        mapped = addr.ipv4_mapped if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped else addr
        try:
            check_address(addr, lan_ok=True)
        except DeliveryError as exc:
            return f"{host}: {exc}"
        if mapped.is_loopback:
            return f"{host}: loopback addresses are not allowed"
    return None


Runner = Callable[..., subprocess.CompletedProcess]


class GitFetcher:
    """Fetches exactly one commit of a repository into <root>/<source_id>/<commit>/ (read as data)."""

    def __init__(self, root: Path, *, git: str = "git", timeout_s: float = 120, max_bytes: int = 64 * 1024 * 1024,
                 max_files: int = 10000, allow_file_urls: bool = False, runner: Runner = subprocess.run,
                 resolve: Callable[[str], list] = _addresses):
        self.root, self.git, self.timeout_s = root, git, timeout_s
        self.resolve = resolve
        self.max_bytes, self.max_files = max_bytes, max_files
        self.allow_file_urls = allow_file_urls  # tests only: fetch from a local file:// repository
        self.runner = runner

    def path(self, source_id: str, commit: str) -> Path:
        return self.root / source_id / commit

    def check_url(self, url: str) -> None:
        """Raise FetchError for a host the gateway must not connect to (see host_problem)."""
        if self.allow_file_urls and url.startswith("file://"):
            return
        problem = host_problem(url, self.resolve)
        if problem:
            raise FetchError(f"refusing to fetch: {problem}")

    def _config(self) -> list[str]:
        cfg = {
            "core.hooksPath": os.devnull, "core.symlinks": "false", "core.fsmonitor": "false",
            "protocol.allow": "never", "protocol.https.allow": "always",
            "http.followRedirects": "false", "submodule.recurse": "false", "fetch.recurseSubmodules": "false",
            "filter.lfs.required": "false", "filter.lfs.smudge": "", "filter.lfs.process": "",
            "advice.detachedHead": "false", "init.defaultBranch": "main", "core.protectNTFS": "true",
        }
        if self.allow_file_urls:
            cfg["protocol.file.allow"] = "always"
        return [arg for k, v in cfg.items() for arg in ("-c", f"{k}={v}")]

    def _git(self, cwd: Path, *args: str, home: Path) -> str:
        env = {
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(home), "LC_ALL": "C",
            "GIT_TERMINAL_PROMPT": "0", "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_ASKPASS": "/bin/false", "SSH_ASKPASS": "/bin/false", "GIT_LFS_SKIP_SMUDGE": "1",
        }
        argv = [self.git, "-C", str(cwd), *self._config(), *args]
        try:
            cp = self.runner(argv, capture_output=True, text=True, timeout=self.timeout_s, env=env, check=False)
        except FileNotFoundError as exc:
            raise FetchError(f"{self.git} not found on PATH") from exc
        except subprocess.TimeoutExpired as exc:
            raise FetchError(f"git {args[0]} timed out after {self.timeout_s}s") from exc
        if cp.returncode != 0:
            last = (cp.stderr or "").strip().splitlines()
            raise FetchError(f"git {args[0]} failed: {last[-1][:300] if last else cp.returncode}")
        return cp.stdout or ""

    def resolve_ref(self, url: str, ref: str) -> str:
        """The commit a branch, tag or commit id names right now (git ls-remote, same hardening as fetch).

        A tag is followed to the commit it points at. Nothing is downloaded but the ref list."""
        if COMMIT_RE.match(ref):
            return ref
        if not REF_RE.match(ref) or ".." in ref or "//" in ref or ref.endswith((".lock", "/", ".")):
            raise FetchError("the ref must be a branch name, a tag name or a full commit id")
        if param_problems(url=url) and not (self.allow_file_urls and url.startswith("file://")):
            raise FetchError("refusing to fetch: bad url")
        self.check_url(url)
        base = self.root / "_resolve"
        base.mkdir(parents=True, exist_ok=True)
        home = base / uuid.uuid4().hex[:12]
        home.mkdir()
        try:
            out = self._git(home, "ls-remote", "--", url, f"refs/heads/{ref}", f"refs/tags/{ref}", f"refs/tags/{ref}^{{}}", home=home)
        finally:
            shutil.rmtree(home, ignore_errors=True)
        found: dict[str, str] = {}
        for line in out.splitlines():
            sha, _, name = line.partition("\t")
            if COMMIT_RE.match(sha):
                found[name.strip()] = sha
        for name in (f"refs/tags/{ref}^{{}}", f"refs/heads/{ref}", f"refs/tags/{ref}"):
            if name in found:
                return found[name]
        raise FetchError(f"the repository has no branch or tag named {ref!r}")

    def fetch(self, source_id: str, url: str, commit: str) -> Path:
        final = self.path(source_id, commit)
        if final.is_dir():
            return final
        if param_problems(url=url, commit=commit) and not (self.allow_file_urls and url.startswith("file://")):
            raise FetchError("refusing to fetch: bad url or commit")
        self.check_url(url)  # again at fetch time: the name may resolve differently than at approval
        base = self.root / source_id
        base.mkdir(parents=True, exist_ok=True)
        tmp = base / f".tmp-{commit[:12]}-{uuid.uuid4().hex[:8]}"
        home = base / f".home-{uuid.uuid4().hex[:8]}"
        tmp.mkdir()
        home.mkdir()
        try:
            self._git(tmp, "init", "-q", home=home)
            self._git(tmp, "fetch", "-q", "--depth=1", "--no-tags", "--no-recurse-submodules", url, commit, home=home)
            self._git(tmp, "checkout", "-q", "--detach", "FETCH_HEAD", home=home)
            head = self._git(tmp, "rev-parse", "HEAD", home=home).strip()
            if head != commit:
                raise FetchError(f"fetched {head[:12]}, expected {commit[:12]}")
            shutil.rmtree(tmp / ".git")
            self._check_tree(tmp)
            os.replace(tmp, final)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
            shutil.rmtree(home, ignore_errors=True)
        return final

    def _check_tree(self, root: Path) -> None:
        total, count = 0, 0
        for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
            for name in dirnames + filenames:
                p = Path(dirpath) / name
                if p.is_symlink():
                    raise FetchError(f"checkout contains a symlink ({p.relative_to(root)})")
            for name in filenames:
                count += 1
                total += (Path(dirpath) / name).stat().st_size
                if count > self.max_files or total > self.max_bytes:
                    raise FetchError(f"checkout is larger than {self.max_files} files or {self.max_bytes // (1024 * 1024)} MiB")

    def drop(self, source_id: str, keep: str | None = None) -> None:
        base = self.root / source_id
        if not base.is_dir():
            return
        for child in base.iterdir():
            if child.name != keep:
                shutil.rmtree(child, ignore_errors=True)
        if keep is None:
            shutil.rmtree(base, ignore_errors=True)


# ---- on-box scan ----------------------------------------------------------------------------------

class ImageScanner(Protocol):
    name: str

    def scan(self, images: list[str]) -> tuple[str, str]:
        """(pass | fail | unavailable, a short detail without secrets)."""


class NoImageScanner:
    name = "none"

    def scan(self, images: list[str]) -> tuple[str, str]:
        return "unavailable", "no on-box image scanner is installed (CORE-DEPLOY-2); images were not checked"


def _yaml_docs(path: Path) -> Iterator[Any]:
    if path.stat().st_size > MAX_YAML_BYTES:
        raise ValueError(f"{path.name} is larger than {MAX_YAML_BYTES // 1024} KiB")
    for doc in yaml.safe_load_all(path.read_text(encoding="utf-8")):
        try:
            check_expansion(doc)
        except ComposeError as exc:
            raise ValueError(str(exc)) from exc
        yield doc


def _pod_spec(doc: dict) -> dict | None:
    spec = doc.get("spec") if isinstance(doc.get("spec"), dict) else {}
    if doc.get("kind") == "CronJob":
        spec = ((spec.get("jobTemplate") or {}).get("spec") or {})
    tmpl = spec.get("template") if isinstance(spec.get("template"), dict) else None
    return tmpl.get("spec") if tmpl and isinstance(tmpl.get("spec"), dict) else None


def check_objects(docs: list[Any], app_id: str) -> tuple[list[str], list[str]]:
    """(problems, images) for raw manifest objects; the sandbox's rules, checked before any render."""
    problems: list[str] = []
    images: list[str] = []
    for doc in docs:
        if doc is None:
            continue
        if not isinstance(doc, dict):
            problems.append("a manifest document is not a mapping")
            continue
        if doc.get("kind") == "Kustomization":
            continue
        kind, api = doc.get("kind"), doc.get("apiVersion")
        name = (doc.get("metadata") or {}).get("name") if isinstance(doc.get("metadata"), dict) else None
        where = f"{kind}/{name}"
        if (api, kind) not in ALLOWED_KINDS:
            problems.append(f"K-01 {where}: kind is not allowed for apps")
            continue
        ns = (doc.get("metadata") or {}).get("namespace")
        if ns not in (None, f"app-{app_id}"):
            problems.append(f"N-01 {where}: must live in app-{app_id}")
        if kind == "Service":
            st = (doc.get("spec") or {}).get("type", "ClusterIP")
            if st != "ClusterIP":
                problems.append(f"V-01 {where}: Service type {st} is not allowed")
            if (doc.get("spec") or {}).get("externalIPs"):
                problems.append(f"V-02 {where}: externalIPs are not allowed")
        pod = _pod_spec(doc)
        if pod is None:
            continue
        for key, rule in (("hostNetwork", "F-01"), ("hostPID", "F-02"), ("hostIPC", "F-03")):
            if pod.get(key) is True:
                problems.append(f"{rule} {where}: spec.{key} is not allowed")
        for vol in pod.get("volumes") or []:
            if isinstance(vol, dict) and "hostPath" in vol:
                problems.append(f"F-04 {where}: hostPath volume {vol.get('name')} is not allowed")
        for c in (pod.get("containers") or []) + (pod.get("initContainers") or []):
            if not isinstance(c, dict):
                continue
            img = c.get("image")
            if isinstance(img, str):
                images.append(img)
                if not DIGEST_IMAGE_RE.match(img):
                    problems.append(f"I-01 {where}: image {img} is not pinned by digest")
            for port in c.get("ports") or []:
                if isinstance(port, dict) and port.get("hostPort"):
                    problems.append(f"F-05 {where}: hostPort is not allowed")
            sc = c.get("securityContext") if isinstance(c.get("securityContext"), dict) else {}
            if sc.get("privileged") is True:
                problems.append(f"F-06 {where}: privileged containers are not allowed")
            add = (sc.get("capabilities") or {}).get("add") if isinstance(sc.get("capabilities"), dict) else None
            for cap in add or []:
                if cap != "NET_BIND_SERVICE":
                    problems.append(f"F-07 {where}: capability {cap} is not on the reviewed list")
    return problems, sorted(set(images))


def static_scan(entry: AppEntry) -> tuple[list[str], list[str]]:
    """(problems, images) for an app folder read as data; never renders or runs anything."""
    problems: list[str] = []
    try:
        mdir = entry.manifests_dir
    except ValueError as exc:
        return [f"Z-02 {exc}"], []
    if not mdir.is_dir():
        return [f"spec.manifests {mdir.name!r} is not a folder"], []
    kfile = next((mdir / n for n in ("kustomization.yaml", "kustomization.yml", "Kustomization") if (mdir / n).is_file()), None)
    if kfile is None:
        return ["no kustomization.yaml in spec.manifests"], []
    docs: list[Any] = []
    try:
        kust = next(iter(_yaml_docs(kfile)), None) or {}
    except (ValueError, yaml.YAMLError, OSError) as exc:
        return [f"kustomization: cannot parse ({exc.__class__.__name__})"], []
    if not isinstance(kust, dict):
        return ["kustomization is not a mapping"], []
    for key in KUSTOMIZE_REFUSED:
        if kust.get(key):
            problems.append(f"Z-03 kustomization: {key} is not allowed")
    root = mdir.resolve()
    for key in ("resources", "bases", "components", "patches", "patchesStrategicMerge"):
        for ref in kust.get(key) or []:
            path = ref.get("path") if isinstance(ref, dict) else ref
            if not isinstance(path, str):
                continue
            if "://" in path or path.startswith(("git@", "github.com/", "ssh:")) or "?ref=" in path:
                problems.append(f"Z-01 kustomization {key}: remote reference {path!r} is not allowed")
                continue
            target = (mdir / path).resolve()
            if not target.is_relative_to(entry.dir.resolve()):
                problems.append(f"Z-02 kustomization {key}: {path!r} leaves the app folder")
                continue
            if key in ("resources", "bases", "components") and target.is_file():
                try:
                    docs += list(_yaml_docs(target))
                except (ValueError, yaml.YAMLError, OSError) as exc:
                    problems.append(f"{path}: cannot parse ({exc.__class__.__name__})")
            elif target.is_dir() and target != root:
                for f in sorted(target.rglob("*.y*ml")):
                    try:
                        docs += list(_yaml_docs(f))
                    except (ValueError, yaml.YAMLError, OSError) as exc:
                        problems.append(f"{f.name}: cannot parse ({exc.__class__.__name__})")
    found, images = check_objects(docs, entry.id)
    return problems + found, images


KUSTOMIZATION_FILES = ("kustomization.yaml", "kustomization.yml", "Kustomization")
CONTAINER_LISTS = ("containers", "initContainers", "ephemeralContainers")


def _has_key(node: Any, key: str) -> bool:
    if isinstance(node, dict):
        return key in node or any(_has_key(v, key) for v in node.values())
    if isinstance(node, list):
        return any(_has_key(v, key) for v in node)
    return False


def _json6902_rewrites_image(op: dict) -> bool:
    """A JSON patch operation that sets, moves, adds or removes a container image or a whole container."""
    for ptr in (op.get("path"), op.get("from")):
        if not isinstance(ptr, str):
            continue
        segs = ptr.strip("/").split("/")
        if segs[-1] == "image" or segs[-1] in CONTAINER_LISTS or (len(segs) > 1 and segs[-2] in CONTAINER_LISTS):
            return True
    return _has_key(op.get("value"), "image")


def _patch_rewrites_image(docs: list[Any]) -> bool:
    for doc in docs:
        if isinstance(doc, list):                                      # JSON 6902: a list of operations
            if any(not isinstance(op, dict) or _json6902_rewrites_image(op) for op in doc):
                return True
        elif isinstance(doc, dict):                                    # strategic merge: any image, or a $patch directive
            if _has_key(doc, "image") or _has_key(doc, "$patch"):
                return True
        elif doc is not None:
            return True
    return False


def image_rewrites(entry: AppEntry) -> list[str]:
    """Why the images in the manifests are not the images that would run (second review V-1614-1), read as data.

    plan_images() reads the images from resources/bases/components; kustomize can still change them after that:
    an `images:` field, a patch that sets an image or adds or removes a container, or a replacement into an image
    field. The approval card would then show one image and the box run another, so such an app is refused at plan
    time (the owner sees why before approving), in every kustomization the render reaches (overlays, components).
    An empty list means the plan's images are the ones that run; the executor's I-02 check stays as the backstop."""
    try:
        mdir = entry.manifests_dir
    except ValueError as exc:
        return [f"Z-02 {exc}"]
    app_root = entry.dir.resolve()
    problems: list[str] = []
    todo, seen = [mdir.resolve()], set()
    while todo:
        d = todo.pop()
        if d in seen:
            continue
        seen.add(d)
        kfile = next((d / n for n in KUSTOMIZATION_FILES if (d / n).is_file()), None)
        if kfile is None:
            continue
        rel = os.path.relpath(kfile, app_root)
        try:
            kust = next(iter(_yaml_docs(kfile)), None) or {}
        except (ValueError, yaml.YAMLError, OSError) as exc:
            problems.append(f"I-03 {rel}: cannot be read ({exc.__class__.__name__}), so its images cannot be known")
            continue
        if not isinstance(kust, dict):
            problems.append(f"I-03 {rel}: not a mapping, so its images cannot be known")
            continue
        if kust.get("images"):
            problems.append(f"I-03 {rel}: `images:` changes images after the plan reads them; write the final image "
                            "(with its digest) in the manifest instead")
        for key in ("patches", "patchesStrategicMerge", "patchesJson6902"):
            for i, ref in enumerate(kust.get(key) or []):
                text, where = None, f"{key}[{i}]"
                if isinstance(ref, dict) and isinstance(ref.get("patch"), str):
                    text = ref["patch"]
                else:
                    path = ref.get("path") if isinstance(ref, dict) else ref
                    if isinstance(path, str) and "\n" not in path and not path.lstrip().startswith(("{", "[", "-")):
                        target = (d / path).resolve()
                        if not target.is_relative_to(app_root) or not target.is_file():
                            problems.append(f"I-03 {rel} {where}: {path!r} cannot be read, so its images cannot be known")
                            continue
                        where = f"{where} ({path})"
                        try:
                            docs = list(_yaml_docs(target))
                        except (ValueError, yaml.YAMLError, OSError) as exc:
                            problems.append(f"I-03 {rel} {where}: cannot be read ({exc.__class__.__name__})")
                            continue
                        if _patch_rewrites_image(docs):
                            problems.append(f"I-03 {rel} {where}: the patch sets an image or adds or removes a "
                                            "container; put that container in the manifest itself")
                        continue
                    text = path if isinstance(path, str) else None
                if text is None:
                    problems.append(f"I-03 {rel} {where}: unreadable patch, so its images cannot be known")
                    continue
                try:
                    docs = list(yaml.safe_load_all(text))
                except yaml.YAMLError:
                    problems.append(f"I-03 {rel} {where}: the inline patch cannot be read")
                    continue
                if _patch_rewrites_image(docs):
                    problems.append(f"I-03 {rel} {where}: the patch sets an image or adds or removes a container; "
                                    "put that container in the manifest itself")
        for i, rep in enumerate(kust.get("replacements") or []):
            body: Any = rep
            if isinstance(rep, dict) and isinstance(rep.get("path"), str):
                target = (d / rep["path"]).resolve()
                try:
                    body = list(_yaml_docs(target)) if target.is_relative_to(app_root) and target.is_file() else None
                except (ValueError, yaml.YAMLError, OSError):
                    body = None
            if body is None or "image" in yaml.safe_dump(body) or any(c in yaml.safe_dump(body) for c in CONTAINER_LISTS):
                problems.append(f"I-03 {rel} replacements[{i}]: may write into an image or a container; "
                                "write the final image in the manifest instead")
        for key in ("resources", "bases", "components"):
            for ref in kust.get(key) or []:
                path = ref.get("path") if isinstance(ref, dict) else ref
                if isinstance(path, str) and "://" not in path:
                    target = (d / path).resolve()
                    if target.is_dir() and target.is_relative_to(app_root):
                        todo.append(target)
    return problems


@dataclass(frozen=True)
class SourceAppEntry(AppEntry):
    """A catalog app that comes from a community source (read from its pinned checkout)."""

    source: dict = field(default_factory=dict)
    scan_record: ScanRecord | None = None

    @property
    def scan(self) -> ScanRecord | None:  # the repository's scan.json is never trusted
        return self.scan_record

    @property
    def manifest_tier(self) -> str:  # read by the standing-approval check (F-6), which must not see the claim
        return "community"

    def summary(self) -> dict:
        out = super().summary()
        if out.get("tier") == "verified":
            out["tier"] = "community"
        out["catalog_source"] = dict(self.source)
        return out


def scan_entry(entry: AppEntry, scanner: ImageScanner, now: datetime, source: Source) -> SourceScan:
    problems, images = static_scan(entry)
    if problems:
        img_verdict, img_detail = "skipped", "static checks failed"
    else:
        img_verdict, img_detail = scanner.scan(images)
    result = "pass" if not problems and img_verdict == "pass" else "fail"
    checks = {
        "static": {"result": "pass" if not problems else "fail", "problems": problems[:50]},
        "images": {"result": img_verdict, "scanner": scanner.name, "detail": img_detail[:300], "count": len(images)},
    }
    return SourceScan(source.id, source.commit, entry.id, result, checks, now)


class SourceCatalog:
    """Lists the apps of every source from its pinned checkout, for Catalog.load()."""

    def __init__(self, repo: AppStoreRepository, fetcher: GitFetcher, validate: Callable[[object], list[str]]):
        self.repo, self.fetcher, self.validate = repo, fetcher, validate
        self.errors: dict[str, list[str]] = {}

    def entries_for(self, src: Source, official: set[str]) -> tuple[dict[str, SourceAppEntry], list[str]]:
        root = self.fetcher.path(src.id, src.commit)
        if not root.is_dir():
            return {}, [f"checkout of {src.commit[:12]} is missing; move the source to its commit again to refetch"]
        scans = self.repo.scans_for(src.id, src.commit)
        meta = {"id": src.id, "name": src.name, "commit": src.commit}
        out: dict[str, SourceAppEntry] = {}
        errors: list[str] = []
        for path in sorted(root.glob(f"*/{MANIFEST}")):
            folder = path.parent.name
            if not folder.startswith(src.name + "-") or not APP_ID_RE.match(folder):
                errors.append(f"{folder}: app ids from source {src.name!r} must start with '{src.name}-'")
                continue
            if folder in official:
                errors.append(f"{folder}: the official catalog has this id; ignored")
                continue
            try:
                if path.stat().st_size > MAX_MANIFEST_BYTES:
                    raise ValueError("manifest too large")
                doc = yaml.safe_load(path.read_text(encoding="utf-8"))
                check_expansion(doc, 5000)  # before the schema validator walks it
            except (OSError, ValueError, yaml.YAMLError) as exc:
                errors.append(f"{folder}: cannot parse ({exc.__class__.__name__})")
                continue
            errs = self.validate(doc)
            if not errs and doc["metadata"]["id"] != folder:
                errs = [f"metadata.id must match folder name {folder!r}"]
            if errs:
                errors.append(f"{folder}: {'; '.join(errs[:3])}")
                continue
            sc = scans.get(folder)
            record = ScanRecord(scanned_at=sc.scanned_at, result=sc.result) if sc else None
            out[folder] = SourceAppEntry(id=folder, dir=path.parent, manifest=doc, source=meta, scan_record=record)
        return out, errors

    def __call__(self, official: set[str]) -> dict[str, AppEntry]:
        apps: dict[str, AppEntry] = {}
        errors: dict[str, list[str]] = {}
        for src in self.repo.list_sources():
            found, errs = self.entries_for(src, official | set(apps))
            apps.update(found)
            if errs:
                errors[src.id] = errs
        self.errors = errors
        return apps
