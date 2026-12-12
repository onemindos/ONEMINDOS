# SPDX-License-Identifier: Apache-2.0
"""A throwaway side copy of an app on a LAB box (scripts/lab-dev.sh app; founder decision 2026-12-12, option 1).

`lab-dev.sh app` pushes one app folder from a checkout (and, if given, its locally built images) to a box that
carries the lab-ring marker, and runs it next to everything else in a namespace of its own, `labdev-<id>`, with
empty data. `lab-dev.sh undo` and every boot (onemind-labdev-clean.service) delete that namespace, its volumes and
the images the push imported. The app's real install, if any (`app-<id>`), is never touched.

What the side copy skips, and only for itself: the owner's approval and the image scan. What it keeps: the install
sandbox, the same code the gateway's kubernetes executor runs before an install (policy.py: no remote bases or paths
out of the app folder, the object allow-list, Pod Security at the app's level, the default-deny NetworkPolicy with
the app's declared egress). One rule is relaxed, I-01 (images pinned by digest), and only for an image this push
imported into the box's own image store: it is never pulled, so there is no tag to drift.

Apps that need something only the gateway makes at install are refused: an agent principal (its token) and declared
secrets. The side copy gets no host grants, no settings ConfigMap and no dependency paths.

Run on the box as the gateway's user (it only reads the app folder and renders it; lab-dev.sh applies the result):

    python3 -m onemind_core.labdev_app APP_DIR --rules RULES --kubectl KUBECTL [--imported FILE] --out DIR

It writes DIR/namespace.json, DIR/objects.yaml and DIR/app-id, or prints the violations and exits 5.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import yaml

from .catalog import APP_ID_RE, MANIFEST, AppEntry
from .policy import (
    Rules,
    Violation,
    check_kustomization,
    check_objects,
    egress_entries,
    load_rules,
    network_policies,
    parse_rendered,
    pod_security_level,
)

NS_PREFIX = "labdev-"
LAB_LABEL = "onemind.io/lab-dev"
MANAGER = "onemind-lab-dev"


def namespace(app_id: str) -> str:
    return f"{NS_PREFIX}{app_id}"


def load_app(app_dir: Path) -> AppEntry:
    """The app in APP_DIR, from its onemind.app.yaml. ValueError when it is not a plain app folder."""
    path = app_dir / MANIFEST
    if not path.is_file() or path.is_symlink():
        raise ValueError(f"{app_dir} has no {MANIFEST}")
    manifest = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(manifest, dict):
        raise ValueError(f"{path} is not a mapping")
    app_id = (manifest.get("metadata") or {}).get("id")
    if not isinstance(app_id, str) or not APP_ID_RE.match(app_id):
        raise ValueError(f"{path}: metadata.id is not a plain app id")
    return AppEntry(id=app_id, dir=app_dir, manifest=manifest)


def unsupported(app: AppEntry) -> list[str]:
    """What the side copy cannot give this app (the gateway makes it at a real install)."""
    out = []
    if app.agent is not None:
        out.append("it is an agent principal (its token comes from the gateway at install)")
    if app.secrets:
        out.append("it declares spec.secrets (the gateway creates them at install)")
    return out


def check(app: AppEntry, rendered: str, rules: Rules, imported: set[str]) -> tuple[list[Any], list[Violation]]:
    """The rendered objects and every sandbox violation, as the gateway's executor finds them.

    I-01 (digest pinning) is dropped only for an image in `imported`, the refs this push loaded into the box.
    """
    try:
        docs = parse_rendered(rendered)
    except yaml.YAMLError:
        return [], [Violation("G-02", "?", app.id, rules.msg("G-02"))]
    _, ev = egress_entries(app.id, app.manifest, rules)
    found = check_objects(docs, app.id, app.manifest, rules) + ev
    mine = {normalize_ref(r) for r in imported}
    kept = [v for v in found if not (v.rule == "I-01" and normalize_ref(_image_of(v, docs) or "") in mine)]
    return docs, kept


def normalize_ref(ref: str) -> str:
    """An image reference as the container runtime names it: docker.io/ (and library/) added, :latest if untagged."""
    ref = ref.strip()
    if not ref:
        return ""
    name, digest = (ref.split("@", 1) + [""])[:2]
    first = name.split("/", 1)[0]
    if "/" not in name or not ("." in first or ":" in first or first == "localhost"):
        name = f"docker.io/{name if '/' in name else 'library/' + name}"
    if ":" not in name.rsplit("/", 1)[-1] and not digest:
        name += ":latest"
    return f"{name}@{digest}" if digest else name


def _image_of(v: Violation, docs: list[Any]) -> str | None:
    """The image an I-01 violation names (its path ends in .image), or None."""
    for obj in docs:
        md = obj.get("metadata") if isinstance(obj, dict) else None
        if not isinstance(md, dict) or str(md.get("name")) != v.name or obj.get("kind") != v.kind:
            continue
        node: Any = obj
        for part in v.path.replace("]", "").replace("[", ".").split(".")[:-1]:
            if isinstance(node, list) and part.isdigit() and int(part) < len(node):
                node = node[int(part)]
            elif isinstance(node, dict) and part in node:
                node = node[part]
            else:
                node = None
                break
        if isinstance(node, dict) and isinstance(node.get("image"), str):
            return node["image"]
    return None


def side_copy(app: AppEntry, docs: list[Any], rules: Rules) -> tuple[dict, list[dict]]:
    """(the Namespace, every object for it): the checked objects moved into labdev-<id>, plus the NetworkPolicies."""
    ns = namespace(app.id)
    level, _ = pod_security_level(app.id, app.manifest, rules)
    labels = {LAB_LABEL: "true", "onemind.io/lab-dev-app": app.id}
    ns_doc = {
        "apiVersion": "v1", "kind": "Namespace",
        "metadata": {"name": ns, "labels": {
            **labels,
            "pod-security.kubernetes.io/enforce": level,
            "pod-security.kubernetes.io/enforce-version": "latest",
            "pod-security.kubernetes.io/audit": "restricted",
            "pod-security.kubernetes.io/warn": "restricted",
        }},
    }
    egress, _ = egress_entries(app.id, app.manifest, rules)
    objects: list[dict] = []
    for pol in network_policies(app.id, egress, rules):
        pol["metadata"]["labels"] = {**labels, "onemind.io/managed-by": MANAGER}
        objects.append(pol)
    for obj in docs:
        obj = json.loads(json.dumps(obj))  # a copy
        obj.setdefault("metadata", {})["namespace"] = ns
        if obj.get("kind") == "RoleBinding":
            for s in obj.get("subjects") or []:
                if isinstance(s, dict) and s.get("namespace") == f"app-{app.id}":
                    s["namespace"] = ns
        objects.append(obj)
    for obj in objects:
        obj["metadata"]["namespace"] = ns
    return ns_doc, objects


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="labdev_app", description=__doc__.splitlines()[0])
    ap.add_argument("app_dir", type=Path)
    ap.add_argument("--rules", type=Path, required=True)
    ap.add_argument("--kubectl", required=True, help="the kubectl to render with (its kustomize)")
    ap.add_argument("--imported", type=Path, help="image refs this push imported, one per line")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    try:
        app = load_app(a.app_dir)
    except ValueError as exc:
        print(f"labdev_app: {exc}", file=sys.stderr)
        return 5
    why = unsupported(app)
    if why:
        print(f"labdev_app: the side copy cannot run {app.id}: " + "; ".join(why), file=sys.stderr)
        return 5
    rules = load_rules(a.rules)
    try:
        mdir = app.manifests_dir
    except ValueError as exc:
        print(f"labdev_app: {exc}", file=sys.stderr)
        return 5
    violations = check_kustomization(mdir, app.dir, rules)
    if not violations:  # never render something that could fetch or read outside the app folder
        cp = subprocess.run([a.kubectl, "kustomize", "--load-restrictor=LoadRestrictionsRootOnly", str(mdir)],
                            capture_output=True, text=True, timeout=120)
        if cp.returncode != 0:
            print(f"labdev_app: rendering {mdir} failed:\n{cp.stderr[-2000:]}", file=sys.stderr)
            return 5
        imported = set()
        if a.imported and a.imported.is_file():
            imported = {ln.strip() for ln in a.imported.read_text(encoding="utf-8").splitlines() if ln.strip()}
        docs, violations = check(app, cp.stdout, rules, imported)
    if violations:
        print(f"labdev_app: the install sandbox refuses {app.id}:", file=sys.stderr)
        for v in violations:
            print(f"  {v.rule} {v.kind} {v.name}: {v.message}" + (f" ({v.path})" if v.path else ""), file=sys.stderr)
        return 5
    ns_doc, objects = side_copy(app, docs, rules)
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "namespace.json").write_text(json.dumps(ns_doc) + "\n", encoding="utf-8")
    (a.out / "objects.yaml").write_text("\n---\n".join(json.dumps(o) for o in objects) + "\n", encoding="utf-8")
    (a.out / "app-id").write_text(app.id + "\n", encoding="utf-8")
    print(f"labdev_app: {app.id} checked: {len(objects)} objects for namespace {namespace(app.id)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
