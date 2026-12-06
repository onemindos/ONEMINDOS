# SPDX-License-Identifier: Apache-2.0
"""Pins: the newest tag an app's policy allows that has every declared arch, by digest, and the file rewrite.

plan_app() reads apps/<id>/ (manifest + manifests/*.yaml as data, never rendered) and asks the registry (crane, through
applib.common.Registry) for tags, digests and platforms. It never downgrades, never follows a floating tag and never
picks a tag whose image index lacks one of spec.archs (amd64 and arm64 for most apps): it walks down to the next
newest allowed tag instead and says why. A tag that still points at today's version but now has another digest (an
upstream rebuild, often a security fix) is a "digest" change.

apply_plan() rewrites only the pinned references in apps/<id>/manifests/*.yaml (exact text replacement, comments kept)
and, when the app's own image moved, metadata.version and metadata.upstream in onemind.app.yaml. The gate then writes
scan.json and README.md (sdk/tools/app-gate --tier write).
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from applib import common  # noqa: E402  (sdk/tools is on sys.path; see app-refresh)

from . import versions

SKIP_PREFIXES = ("ghcr.io/onemindos/",)   # built by sdk/tools/app-factory (.github/workflows/app-factory.yml)
MAX_PROBE = 5   # newest allowed tags checked for archs before giving up (bounds registry calls)
UNVERIFIED = common.UNVERIFIED


class RefreshRegistry(common.Registry):
    """The gate's crane wrapper plus tag listing."""

    def tags(self, name: str) -> list[str]:
        out = self._crane("ls", name)
        return [t for t in (out or "").split() if t]


@dataclass
class Change:
    image: str          # registry/repo
    from_ref: str
    to_ref: str
    from_tag: str
    to_tag: str
    kind: str           # "version" or "digest"

    def to_json(self) -> dict:
        return dict(self.__dict__)


@dataclass
class AppPlan:
    app: str
    changes: list[Change] = field(default_factory=list)
    held: list[str] = field(default_factory=list)      # newer tags outside the range (need a person)
    manual: list[str] = field(default_factory=list)    # images the policy cannot follow, with the reason
    notes: list[str] = field(default_factory=list)
    primary: str | None = None                         # the image whose tag is the app's version
    rescan: str | None = None                          # why today's pins need a fresh gate run (no pin change)

    def to_json(self) -> dict:
        return {"app": self.app, "changes": [c.to_json() for c in self.changes], "held": self.held,
                "manual": self.manual, "notes": self.notes, "primary": self.primary, "rescan": self.rescan}

    @property
    def needs_gate(self) -> bool:
        return bool(self.changes or self.rescan)


def manifest_images(app_dir: Path, manifest: dict) -> list[str]:
    rel = (manifest.get("spec") or {}).get("manifests")
    if not rel:
        return []
    objects = []
    for path in sorted((app_dir / rel).rglob("*.y*ml")):
        objects += [o for o in yaml.safe_load_all(path.read_text(encoding="utf-8")) if isinstance(o, dict)]
    return common.images(objects)


def track_rules(manifest: dict) -> dict[str, dict] | None:
    """{image name: rule} from spec.updates.track, or None when the app uses the defaults for every image."""
    track = ((manifest.get("spec") or {}).get("updates") or {}).get("track")
    if track is None:
        return None
    return {rule["image"]: rule for rule in track}


def _bare(v: str) -> str:
    return v[1:] if v[:1] in ("v", "V") and v[1:2].isdigit() else v


def own_images(manifest: dict, refs: list[str]) -> list[str]:
    """The app's own images: the first track entry, else every image whose tag is metadata.version (an app such as
    Penpot ships several images of one release). The first one's tag becomes metadata.version on a refresh."""
    track = ((manifest.get("spec") or {}).get("updates") or {}).get("track")
    if track:
        return [track[0]["image"]]
    version = _bare(str((manifest.get("metadata") or {}).get("version", "")))
    out = []
    for ref in refs:
        name, tag, _ = common.split_image(ref)
        if tag and _bare(tag) == version and name not in out:
            out.append(name)
    return out


def primary_image(manifest: dict, refs: list[str]) -> str | None:
    own = own_images(manifest, refs)
    return own[0] if own else None


def plan_app(app_dir: Path, registry: RefreshRegistry, *, max_probe: int = MAX_PROBE) -> AppPlan:
    manifest = common.load_manifest(app_dir)
    meta, spec = manifest["metadata"], manifest.get("spec") or {}
    plan = AppPlan(app=meta["id"])
    if spec.get("system"):
        plan.notes.append("system app: updated with the OS image")
        return plan
    archs = list(spec.get("archs") or [])
    rules = track_rules(manifest)
    refs = manifest_images(app_dir, manifest)
    own = own_images(manifest, refs)
    plan.primary = own[0] if own else None
    seen: set[str] = set()
    for ref in refs:
        name, tag, digest = common.split_image(ref)
        if name in seen:
            continue
        seen.add(name)
        if name.startswith(SKIP_PREFIXES):
            plan.notes.append(f"{name}: built by OneMind (app-factory), not refreshed here")
            continue
        if rules is not None and name not in rules:
            plan.notes.append(f"{name}: not in spec.updates.track, pin kept")
            continue
        if not tag or not digest:
            plan.manual.append(f"{ref}: not pinned as name:tag@sha256:<digest>")
            continue
        try:
            policy = versions.policy_for(tag, rules.get(name) if rules else None,
                                         helper=rules is None and name not in own)
        except versions.PolicyError as exc:
            plan.manual.append(f"{name}: {exc}")
            continue
        allowed, held = policy.candidates(registry.tags(name))
        if held:
            plan.held.append(f"{name}: {held[0][1]} is newer but outside the range {policy.range.text!r}")
        change, why = _pick(registry, name, tag, digest, allowed, archs, max_probe)
        plan.notes.extend(why)
        if change:
            plan.changes.append(change)
    if not plan.changes:
        plan.rescan = scan_mismatch(app_dir, refs)
    return plan


def scan_mismatch(app_dir: Path, refs: list[str]) -> str | None:
    """Why the committed scan.json does not describe the pins that run (a pin changed by hand without a gate run),
    or None. The box refuses an app whose scan does not cover what it would run, so this is gated like an update."""
    try:
        scan = json.loads((app_dir / "scan.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "no readable scan.json" if refs else None
    scanned = {i.get("ref") for i in scan.get("images") or [] if isinstance(i, dict)}
    if refs and scanned != set(refs):
        return "scan.json does not cover the pinned images (pinned by hand without a gate run)"
    return None


def _pick(registry, name, tag, digest, allowed, archs, max_probe) -> tuple[Change | None, list[str]]:
    why: list[str] = []
    for _, cand in allowed[:max_probe]:
        cand_digest = registry.digest(f"{name}:{cand}")
        if not cand_digest:
            why.append(f"{name}:{cand}: listed but has no digest")
            continue
        if cand == tag and cand_digest == digest:
            return None, why    # newest allowed is what runs today
        have, _ = registry.platforms(f"{name}@{cand_digest}")
        missing = [a for a in archs if a not in have]
        if missing:
            why.append(f"{name}:{cand}: skipped, no {'/'.join(missing)} image")
            continue
        kind = "digest" if cand == tag else "version"
        return Change(name, f"{name}:{tag}@{digest}", f"{name}:{cand}@{cand_digest}", tag, cand, kind), why
    if allowed:
        why.append(f"{name}: none of the {min(len(allowed), max_probe)} newest allowed tags has every arch; pin kept")
    return None, why


# --- rewrite ------------------------------------------------------------------------------------

UPSTREAM_LINE = re.compile(r'(?m)^(  upstream: \{release: )"([^"]*)"(, released_at: )"([^"]*)"(, archived: (?:true|false)\})')
VERSION_LINE = re.compile(r'(?m)^(  version: )"?([^"\n]*?)"?(\s*(?:#.*)?)$')


class RewriteError(RuntimeError):
    pass


def apply_plan(app_dir: Path, plan: dict, release: dict | None = None) -> list[str]:
    """Rewrite the app's files for a plan (AppPlan.to_json()). release: {tag, published_at} of the upstream GitHub
    release for the primary image's new tag, or None (released_at becomes UNVERIFIED, which caps the tier at
    community until a person confirms it). Returns the changed paths, relative to app_dir."""
    manifest_path = app_dir / common.MANIFEST_NAME
    manifest = common.load_manifest(app_dir)
    rel = manifest["spec"]["manifests"]
    changed: list[str] = []
    for c in plan["changes"]:
        hits = 0
        for path in sorted((app_dir / rel).rglob("*.y*ml")):
            text = path.read_text(encoding="utf-8")
            if c["from_ref"] in text:
                hits += text.count(c["from_ref"])
                path.write_text(text.replace(c["from_ref"], c["to_ref"]), encoding="utf-8")
                changed.append(str(path.relative_to(app_dir)))
        if not hits:
            raise RewriteError(f"{c['from_ref']}: not found in {rel}")
    primary = next((c for c in plan["changes"] if c["image"] == plan.get("primary") and c["kind"] == "version"), None)
    if primary:
        text = manifest_path.read_text(encoding="utf-8")
        old_version = str(manifest["metadata"]["version"])
        new_version = primary["to_tag"] if old_version == primary["from_tag"] else _bare(primary["to_tag"])
        text, n = VERSION_LINE.subn(lambda m: f'{m.group(1)}"{new_version}"{m.group(3)}', text, count=1)
        if n != 1:
            raise RewriteError(f"{manifest_path.name}: no metadata.version line to update")
        if UPSTREAM_LINE.search(text):
            tag = (release or {}).get("tag") or primary["to_tag"]
            when = (release or {}).get("published_at") or UNVERIFIED
            text = UPSTREAM_LINE.sub(lambda m: f'{m.group(1)}"{tag}"{m.group(3)}"{when}"{m.group(5)}', text, count=1)
        manifest_path.write_text(text, encoding="utf-8")
        changed.append(common.MANIFEST_NAME)
    return sorted(set(changed))


def find_release(gh: common.GitHub, repo: str | None, tag: str) -> dict | None:
    """The upstream GitHub release for an image tag (tried as given, with and without a leading v)."""
    if not repo:
        return None
    for name in dict.fromkeys((tag, f"v{_bare(tag)}", _bare(tag))):
        rel = gh.json(f"repos/{repo}/releases/tags/{name}")
        if isinstance(rel, dict) and rel.get("published_at") and not rel.get("draft"):
            return {"tag": rel.get("tag_name") or name, "published_at": rel["published_at"]}
    return None


# --- validation (validate-apps check 14) ----------------------------------------------------------

def policy_problems(manifest: dict, objects: list[dict]) -> list[str]:
    """Problems with spec.updates automation fields against the rendered objects."""
    spec = manifest.get("spec") or {}
    updates = spec.get("updates") or {}
    problems: list[str] = []
    refs = common.images(objects)
    pinned = {}
    for ref in refs:
        name, tag, _ = common.split_image(ref)
        pinned.setdefault(name, tag)
    for rule in updates.get("track") or []:
        name = rule["image"]
        if name not in pinned:
            problems.append(f"updates.track: {name} is not an image the app runs")
            continue
        try:
            versions.policy_for(pinned[name] or "", rule)
        except versions.PolicyError as exc:
            problems.append(f"updates.track: {name}: {exc}")
    names = [r["image"] for r in updates.get("track") or []]
    if len(names) != len(set(names)):
        problems.append("updates.track: an image is listed twice")
    claims = {common.dig(o, ("metadata", "name")) for o in objects if o.get("kind") == "PersistentVolumeClaim"}
    for vol in updates.get("dataVolumes") or []:
        if vol not in claims:
            problems.append(f"updates.dataVolumes: {vol} is not a PersistentVolumeClaim of the app")
    if "health" in updates and "web" not in spec:
        problems.append("updates.health needs spec.web (the probe uses the web port)")
    if updates.get("auto") and updates.get("track") is None and any(
            versions.default_pattern(t or "") is None for t in pinned.values()):
        problems.append("updates.auto needs a version pattern for every image (an image is pinned to a floating tag)")
    return problems
