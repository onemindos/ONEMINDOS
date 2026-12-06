# SPDX-License-Identifier: Apache-2.0
"""Bring any app (Market 2.0 task 7, D-026, #252): a Compose file or a Helm chart becomes the same plan as a Git repo.

Before this, a Git repository with an onemind.app.yaml was the only way to bring an app the Market does not list.
Now there are three inputs, and all of them end in one place, `CustomApps.plan_local` / `plan`:

| Input | What the box does first |
|---|---|
| Git repo | fetches the commit and reads `onemind.app.yaml` (custom.py, unchanged) |
| Compose file | converts it (compose.py). A service image without a digest is looked up on the box and pinned; I-01 still runs on the result |
| Helm chart | renders it with `helm template` in a sandboxed Job, never with k3s's HelmChart CRD (a chart applied that way can create any cluster object without our checks) |
| Image name | one-step image install (founder 2026-12-06): the name becomes a one-service Compose file, then the Compose path (the tag is pinned to the digest the box finds, the scan runs) |

From there it is the Git path: the manifests go through the sandbox rules (K-01 refuses ClusterRoles and other cluster
objects, F-04 refuses hostPath, and so on), the on-box image scan runs, a revision is recorded, and the install is the
ordinary `app.install` action that waits for one owner approval. Nothing here installs, approves or applies anything.

Both box helpers are Jobs in the scan namespace (appstore/imagescan.py): no service-account token, non-root, every
capability dropped, a read-only root, a deadline, and egress only to public addresses on port 443. Their images are
pinned by digest. When the gateway does not run apps through Kubernetes, the helpers say so and nothing is pinned or
rendered: an unpinned image stays an I-01 refusal and a chart is refused, never passed through unchecked.
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Protocol

import yaml

from ..auth import Principal
from ..errors import ApiError
from .compose import DIGEST_IMAGE_RE, LABEL_RE, ComposeError, _dump, check_expansion, convert
from .sources import _pod_spec

# Read from the registries on 2026-12-02 (multi-arch indexes with amd64 and arm64).
# https://hub.docker.com/r/alpine/helm (tag 4.3.2, pushed 2026-11-13); https://quay.io/repository/skopeo/stable
HELM_IMAGE = "docker.io/alpine/helm:4.3.2@sha256:a3b9d617c0c30a6c488cebb429c4ba83995a26dc2184599af5fd408a361b2e67"
SKOPEO_IMAGE = "quay.io/skopeo/stable:v1.25.1@sha256:e47b76ec1a1addfec0298b71ffe3f2212fa60593e87139513ccb87c84e4135a6"

TAG_REF_RE = re.compile(r"^[a-z0-9][a-z0-9._/-]{0,200}(:[A-Za-z0-9_][A-Za-z0-9._-]{0,127})?$")
CHART_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,99}$")
OCI_CHART_RE = re.compile(r"^oci://[a-z0-9][a-z0-9.-]{0,200}(:[0-9]{1,5})?(/[a-z0-9][a-z0-9._-]{0,100}){1,6}$")
REPO_RE = re.compile(r"^https://[A-Za-z0-9][A-Za-z0-9.-]{0,200}(:[0-9]{1,5})?(/[A-Za-z0-9._~-]{1,100}){0,8}/?$")
VERSION_RE = re.compile(r"^v?[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}([-+][0-9A-Za-z.-]{1,60})?$")  # exact, never a range
MAX_RENDER_BYTES = 1024 * 1024
MAX_RENDER_DOCS = 200
MANIFEST_TYPES = {
    "application/vnd.oci.image.index.v1+json", "application/vnd.docker.distribution.manifest.list.v2+json",
    "application/vnd.oci.image.manifest.v1+json", "application/vnd.docker.distribution.manifest.v2+json",
}
SINGLE_ARCH = {"application/vnd.oci.image.manifest.v1+json", "application/vnd.docker.distribution.manifest.v2+json"}


class BoxToolError(Exception):
    """A box helper could not do it; the message is safe to show."""


class ImageResolver(Protocol):
    def resolve(self, ref: str) -> tuple[str, str]:
        """(sha256:<hex> of the reference's manifest or index, its media type). Raises BoxToolError."""


class HelmRenderer(Protocol):
    def render(self, app_id: str, chart: str, version: str, repo: str | None) -> str:
        """The chart's manifests as one multi-document YAML text. Raises BoxToolError."""


class Unavailable:
    """Both helpers when apps do not run through Kubernetes: refuse, never guess."""

    WHY = "this box has no on-box Job runner (apps are not run through Kubernetes here)"

    def resolve(self, ref: str) -> tuple[str, str]:
        raise BoxToolError(self.WHY)

    def render(self, app_id: str, chart: str, version: str, repo: str | None) -> str:
        raise BoxToolError(self.WHY)


class KubeJobTools:
    """The real helpers: one Job each in the scan namespace, through the image scanner's Job runner."""

    def __init__(self, scanner: Any):
        self.scanner = scanner

    def _run(self, kind: str, key: str, image: str, command: str, args: list[str], deadline_s: int) -> str:
        from .imagescan import ScanError, job_doc

        sc = self.scanner
        try:
            sc.ensure_namespace()
            doc = job_doc(sc._job_name(kind, key), kind, image, args, deadline_s=deadline_s,
                          command=[command], cache=False)
            ok, out = sc._run_job(doc, deadline_s)
        except ScanError as exc:
            raise BoxToolError(str(exc)[:300]) from exc
        if not ok:
            lines = [ln for ln in (out or "").splitlines() if ln.strip()]
            raise BoxToolError((lines[-1] if lines else "the job failed")[:300])
        return out

    def resolve(self, ref: str) -> tuple[str, str]:
        if not TAG_REF_RE.match(ref):
            raise BoxToolError("not a plain image reference")
        raw = self._run("skopeo-resolve", ref, SKOPEO_IMAGE, "skopeo", ["inspect", "--raw", "--retry-times", "2", f"docker://{ref}"], 180)
        return manifest_digest(raw)

    def render(self, app_id: str, chart: str, version: str, repo: str | None) -> str:
        args = ["template", app_id, chart, "--version", version, "--namespace", f"app-{app_id}"]
        if repo:
            args += ["--repo", repo]
        return self._run("helm-render", f"{repo}|{chart}|{version}", HELM_IMAGE, "helm", args, 300)


def make_box_tools(scanner: Any) -> Any:
    from .imagescan import KubeJobImageScanner

    return KubeJobTools(scanner) if isinstance(scanner, KubeJobImageScanner) else Unavailable()


def manifest_digest(raw: str) -> tuple[str, str]:
    """The digest of a registry manifest is the sha256 of its exact bytes. Anything that is not one whole manifest
    (an error message, stderr mixed in) is refused; a wrong digest would only fail the pull, never run other bytes."""
    try:
        doc = json.loads(raw)
    except ValueError as exc:
        raise BoxToolError("the registry answer is not a manifest") from exc
    media = doc.get("mediaType") if isinstance(doc, dict) else None
    if not isinstance(doc, dict) or doc.get("schemaVersion") != 2 or media not in MANIFEST_TYPES:
        raise BoxToolError("the registry answer is not an image manifest or index")
    return "sha256:" + hashlib.sha256(raw.encode("utf-8")).hexdigest(), str(media)


def canonical(ref: str) -> str:
    """`nginx:1.27` -> `docker.io/library/nginx:1.27`; a reference with no tag gets `:latest`."""
    name, _, tag = ref.rpartition(":") if ":" in ref.rsplit("/", 1)[-1] else (ref, "", "latest")
    first = name.split("/", 1)[0]
    if "/" not in name or ("." not in first and ":" not in first and first != "localhost"):
        name = "docker.io/" + (name if "/" in name else "library/" + name)
    return f"{name}:{tag}"


class Pinner:
    """Pins tag references to digests through a resolver, once per reference per plan."""

    def __init__(self, resolver: ImageResolver):
        self.resolver = resolver
        self.seen: dict[str, tuple[str | None, str]] = {}
        self.single_arch: list[str] = []

    def __call__(self, ref: str) -> tuple[str | None, str]:
        if ref in self.seen:
            return self.seen[ref]
        if not TAG_REF_RE.match(ref):
            out: tuple[str | None, str] = (None, "not a plain image reference")
        else:
            full = canonical(ref)
            try:
                digest, media = self.resolver.resolve(full)
                out = (f"{full}@{digest}", "")
                if media in SINGLE_ARCH:
                    self.single_arch.append(full)
            except BoxToolError as exc:
                out = (None, str(exc))
        self.seen[ref] = out
        return out


def helm_files(app_id: str, name: str | None, rendered: str, chart_label: str, pin: Pinner) -> tuple[dict[str, str], list[str]]:
    """Rendered chart -> an app folder (files) and warnings. Raises ComposeError for output that cannot be read.
    The objects are not judged here: the sandbox rules judge them in the plan, exactly as for a Git repo."""
    if len(rendered.encode("utf-8")) > MAX_RENDER_BYTES:
        raise ComposeError(f"the rendered chart is larger than {MAX_RENDER_BYTES // 1024} KiB")
    try:
        docs = [d for d in yaml.safe_load_all(rendered) if d is not None]
    except (yaml.YAMLError, RecursionError) as exc:
        raise ComposeError(f"the rendered chart is not valid YAML ({exc.__class__.__name__})") from exc
    if not docs or len(docs) > MAX_RENDER_DOCS:
        raise ComposeError(f"the chart rendered {len(docs)} objects (1-{MAX_RENDER_DOCS} are accepted)")
    check_expansion(docs)
    warnings: list[str] = []
    files: dict[str, str] = {}
    resources: list[str] = []
    web_port: int | None = None
    for i, doc in enumerate(docs):
        if not isinstance(doc, dict):
            raise ComposeError("a rendered object is not a mapping")
        meta = doc.get("metadata") if isinstance(doc.get("metadata"), dict) else {}
        kind, obj = str(doc.get("kind") or "object"), str(meta.get("name") or i)
        if "helm.sh/hook" in (meta.get("annotations") or {}):
            warnings.append(f"{kind}/{obj}: a Helm hook; left out (OneMind applies the chart once, with no hooks)")
            continue
        pod = _pod_spec(doc)
        for c in ((pod or {}).get("containers") or []) + ((pod or {}).get("initContainers") or []):
            img = c.get("image") if isinstance(c, dict) else None
            if isinstance(img, str) and not DIGEST_IMAGE_RE.match(img):
                pinned, why = pin(img)
                if pinned:
                    c["image"] = pinned
                    warnings.append(f"{kind}/{obj}: {img} pinned to {pinned.rpartition('@')[2]} on this box")
                else:
                    warnings.append(f"{kind}/{obj}: {img} could not be pinned on this box ({why})")
        if kind == "Service" and web_port is None:
            ports = (doc.get("spec") or {}).get("ports") or []
            port = ports[0].get("port") if ports and isinstance(ports[0], dict) else None
            web_port = port if isinstance(port, int) and not isinstance(port, bool) else None
        label = re.sub(r"[^a-z0-9-]", "-", f"{kind}-{obj}".lower()).strip("-")[:60] or "object"
        fname = f"{len(resources):03d}-{label}.yaml"
        resources.append(fname)
        files[f"manifests/{fname}"] = _dump(doc).replace("OneMind Compose import", "OneMind Helm render", 1)
    files["manifests/kustomization.yaml"] = _dump({
        "apiVersion": "kustomize.config.k8s.io/v1beta1", "kind": "Kustomization", "resources": resources,
    })
    spec: dict[str, Any] = {
        "archs": ["amd64", "arm64"], "requires": {"gpu": False, "minMemoryMb": 256},
        "manifests": "manifests/", "updates": {"channel": "stable", "automerge": "none"},
    }
    if web_port:
        spec["web"] = {"port": web_port}
    files["onemind.app.yaml"] = _dump({
        "apiVersion": "onemind.app/v1alpha1", "kind": "App",
        "metadata": {
            "id": app_id, "name": name or app_id, "version": "0.1.0",
            "description": f"Private app rendered from the Helm chart {chart_label}"[:200], "origin": "private",
            "annotations": {"onemind.io/helm-chart": chart_label[:250]},
        },
        "spec": spec,
    })
    warnings.append("spec.archs: set to amd64 and arm64; check that every pinned image has both")
    return files, warnings


WORKLOAD_KINDS = {"Deployment", "StatefulSet", "DaemonSet", "Job", "CronJob"}


def _int(v: Any) -> int | None:
    return v if isinstance(v, int) and not isinstance(v, bool) else None


def plan_facts(files: dict[str, str]) -> dict[str, list[dict]]:
    """What an owner is asked to approve, read back from the files the plan recorded: what will run (with its
    images and ports), the Services that open ports, and the storage it claims. Facts only: the sandbox rules and the
    scan judge them. Output the reader cannot parse is simply left out, never guessed."""
    out: dict[str, list[dict]] = {"workloads": [], "services": [], "storage": []}
    for path, body in sorted(files.items()):
        if not path.startswith("manifests/") or path.endswith("kustomization.yaml"):
            continue
        try:
            docs = [d for d in yaml.safe_load_all(body) if isinstance(d, dict)]
        except (yaml.YAMLError, RecursionError):
            continue
        for doc in docs:
            kind = str(doc.get("kind") or "")
            meta = doc.get("metadata") if isinstance(doc.get("metadata"), dict) else {}
            name = str(meta.get("name") or "")[:100]
            spec = doc.get("spec") if isinstance(doc.get("spec"), dict) else {}
            if kind in WORKLOAD_KINDS:
                containers = ((_pod_spec(doc) or {}).get("containers") or [])
                for c in (c for c in containers if isinstance(c, dict)):
                    ports = [n for n in (_int(p.get("containerPort")) for p in c.get("ports") or [] if isinstance(p, dict)) if n]
                    out["workloads"].append({"kind": kind, "name": name, "container": str(c.get("name") or "")[:100],
                                             "image": str(c.get("image") or "")[:300], "ports": ports})
                for claim in spec.get("volumeClaimTemplates") or []:
                    if isinstance(claim, dict):
                        out["storage"].append(_claim(claim, f"{name} (per replica)"))
            elif kind == "Service":
                ports = [n for n in (_int(p.get("port")) for p in spec.get("ports") or [] if isinstance(p, dict)) if n]
                out["services"].append({"name": name, "type": str(spec.get("type") or "ClusterIP")[:30], "ports": ports})
            elif kind == "PersistentVolumeClaim":
                out["storage"].append(_claim(doc, name))
    return out


def _claim(doc: dict, name: str) -> dict:
    spec = doc.get("spec") if isinstance(doc.get("spec"), dict) else {}
    size = ((spec.get("resources") or {}).get("requests") or {}).get("storage")
    return {"name": name[:120], "size": str(size)[:30] if size is not None else None}


def image_app_id(ref: str) -> str:
    """A DNS-label app id from an image name: `ghcr.io/acme/Uptime_Kuma:2` -> `uptime-kuma`."""
    last = ref.split("@", 1)[0].rsplit("/", 1)[-1].split(":", 1)[0].lower()
    label = re.sub(r"[^a-z0-9-]+", "-", last)
    label = re.sub(r"^[^a-z]+", "", label)[:59].strip("-")
    return label or "app"


def image_problems(image: str, port: int | None) -> list[str]:
    out = []
    if not (TAG_REF_RE.match(image) or DIGEST_IMAGE_RE.match(image)) or "//" in image or ".." in image:
        out.append("image must be an image name such as nginx:1.27 or ghcr.io/owner/app:1.2 (no scheme, no spaces)")
    if port is not None and not 1 <= port <= 65535:
        out.append("port must be 1-65535")
    return out


class BringAny:
    """POST /v1/deploy/compose/plan and /v1/deploy/helm/plan: one plan shape for every input."""

    def __init__(self, store: Any, tools: Any = None):
        self.store = store
        self.tools = tools  # None: built from the store's image scanner on each use (tests swap the scanner)

    def _tools(self) -> Any:
        return self.tools if self.tools is not None else make_box_tools(self.store.image_scanner)

    def _check(self, p: Principal, app_id: str, url: str) -> None:
        if not p.is_owner:
            raise self.store._deny(p, "plan an app")
        if not LABEL_RE.match(app_id):
            raise ApiError(422, "conflict", "app_id must be a DNS label starting with a letter")
        clash = self.store.custom._id_clash(app_id, url)
        if clash:
            raise ApiError(409, "stale_precondition", clash, reason="app_id_taken")

    def _blocked(self, p: Principal, source: str, url: str, app_id: str, problems: list[str], refusals: list[dict],
                 warnings: list[str]) -> dict:
        self.store.gw.audit.append("deploy.plan.refused", p.as_dict(), None, {
            "source": source, "app_id": app_id, "refusals": len(refusals), "problems": len(problems),
            "rules": sorted({r["rule"] for r in refusals}),
        })
        return {"url": url, "ref": source, "commit": "", "app_id": app_id, "verdict": "blocked", "revision": None,
                "problems": problems + [f"{r['rule']} {r['field']}: {r['message']}" for r in refusals], "notes": [],
                "scan": None, "signature": None, "action_type": None, "source": source, "refusals": refusals,
                "warnings": warnings}

    def plan_compose(self, p: Principal, app_id: str, name: str | None, text: str) -> dict:
        url = f"compose://{app_id}"
        self._check(p, app_id, url)
        pin = Pinner(self._tools())
        try:
            res = convert(text, app_id, name, resolve=pin)
        except ComposeError as exc:
            raise ApiError(422, "conflict", f"compose: {exc}") from exc
        warnings = res.warnings + [f"{r}: only one architecture is published" for r in pin.single_arch]
        if not res.ok:
            return self._blocked(p, "compose", url, app_id, [], res.refusals, warnings)
        plan = self.store.custom.plan_local(p, url, "compose", app_id, res.files)
        return {**plan, "source": "compose", "refusals": [], "warnings": warnings, "facts": plan_facts(res.files)}

    def plan_image(self, p: Principal, image: str, app_id: str | None, name: str | None, port: int | None) -> dict:
        """One-step image install: an image name becomes a one-service Compose app and takes the Compose path, so
        the digest is pinned on this box, the sandbox rules and the scan run, and the install waits for an owner."""
        image = image.strip()
        problems = image_problems(image, port)
        if problems:
            raise ApiError(422, "conflict", "; ".join(problems))
        app_id = app_id or image_app_id(image)
        service: dict[str, Any] = {"image": image}
        if port:
            service["ports"] = [str(port)]
        text = yaml.safe_dump({"services": {app_id: service}}, sort_keys=False)
        plan = self.plan_compose(p, app_id, name, text)
        return {**plan, "source": "image",
                "notes": [*(plan.get("notes") or []), f"One-step install of the image {image}: it runs as one service with no host access."]}

    def plan_helm(self, p: Principal, app_id: str, name: str | None, chart: str, version: str, repo: str | None) -> dict:
        problems = chart_problems(chart, version, repo)
        if problems:
            raise ApiError(422, "conflict", "; ".join(problems))
        label = f"{repo.rstrip('/') + '/' if repo else ''}{chart}@{version}"
        url = f"helm://{app_id}"
        self._check(p, app_id, url)
        tools = self._tools()
        try:
            rendered = tools.render(app_id, chart, version, repo)
        except BoxToolError as exc:
            return self._blocked(p, "helm", url, app_id, [f"the chart could not be rendered on this box: {exc}"], [], [])
        pin = Pinner(tools)
        try:
            files, warnings = helm_files(app_id, name, rendered, label, pin)
        except ComposeError as exc:
            return self._blocked(p, "helm", url, app_id, [f"the rendered chart was refused: {exc}"], [], [])
        warnings += [f"{r}: only one architecture is published" for r in pin.single_arch]
        plan = self.store.custom.plan_local(p, url, f"{chart}@{version}", app_id, files)
        return {**plan, "source": "helm", "refusals": [], "warnings": warnings, "facts": plan_facts(files)}


def chart_problems(chart: str, version: str, repo: str | None) -> list[str]:
    out = []
    if repo is None:
        if not OCI_CHART_RE.match(chart):
            out.append("without a repo, chart must be an oci:// reference")
    else:
        if not REPO_RE.match(repo) or "@" in repo:
            out.append("repo must be an https:// URL with no user name, query or fragment")
        if not CHART_RE.match(chart):
            out.append("chart must be a chart name in that repo")
    if not VERSION_RE.match(version):
        out.append("version must be one exact chart version (such as 1.2.3), not a range")
    return out
