# SPDX-License-Identifier: Apache-2.0
"""Every module under onemind_core/ has a production importer, or is listed here with its epic.

Slop audit CS-04: three finished-looking modules (about 1,300 lines) sat on main with passing
tests, and nobody called them. A new module that nothing imports now fails this test.
"""

from __future__ import annotations

import ast
import re
import subprocess
import sys
from pathlib import Path

PKG = Path(__file__).resolve().parent.parent / "onemind_core"

# module (dotted, relative to onemind_core) -> the epic that mounts it. Delete the line when wired.
NOT_MOUNTED_YET: dict[str, str] = {}
# Kit tools a person or a first-boot unit runs with `python -m onemind_core.<module>`: nothing imports them on
# purpose. Each must keep its `if __name__ == "__main__":` block (test below), so a dead file cannot hide here.
RUN_AS_MODULE: dict[str, str] = {
    "builtin_apps.recorder.check": "I14: the Whisper worker kit's first-boot check (deploy/recorder/README.md)",
    "legacy.modelkit": "I11: the offline Ollama model kit loader",
}
ENTRY_POINTS = {"__init__", "__main__", "openapi", "cli"}  # run by `python -m`, a console script (pyproject [project.scripts]), or imported as a package


def _modules() -> dict[str, str]:
    mods = {}
    for p in PKG.rglob("*.py"):
        rel = p.relative_to(PKG).with_suffix("")
        name = ".".join(rel.parts)
        mods[name.removesuffix(".__init__")] = p.read_text(encoding="utf-8")
    return mods


def _imported(name: str, mods: dict[str, str]) -> bool:
    leaf = name.rsplit(".", 1)[-1]
    # Lenient on purpose (a leaf name like "service" exists in several packages): any
    # `from ...<leaf> import`, `from ... import ..<leaf>` or `import ...<leaf>` counts.
    pats = [
        rf"from\s+[\w.]*\b{re.escape(leaf)}\s+import",
        # A submodule import loads its package too: `from ..appstore.service import X` wires appstore.
        rf"from\s+[\w.]*\b{re.escape(leaf)}\.[\w.]+\s+import",
        rf"from\s+[\w.]+\s+import[^\n]*\b{re.escape(leaf)}\b",
        rf"^\s*import\s+[\w.]*\b{re.escape(leaf)}\b",
        rf"from\s+[\w.]+\s+import\s*\([^)]*\b{re.escape(leaf)}\b",
    ]
    for other, text in mods.items():
        if other == name:
            continue
        if any(re.search(p, text, re.M) for p in pats):
            return True
    return False


def _discovered_routers() -> set[str]:
    """Router modules app.py mounts through routers.discover() (CI-06, #231), not through imports."""
    from onemind_core.routers import discover

    return {"routers." + r.__module__.rsplit(".", 1)[1] for r in discover()}


def _descriptor_packages(mods: dict[str, str]) -> set[str]:
    """Data-only packages mounted by the signed built-in descriptor loader."""
    from onemind_core import builtins, systemlist

    found, _ = builtins.load(systemlist.load(systemlist.REPO_FILE))
    packages = set()
    for app_id in found:
        if (PKG / app_id / "__init__.py").is_file():
            module = ast.parse(mods[app_id])
            if not module.body or (len(module.body) == 1 and ast.get_docstring(module) is not None):
                packages.add(app_id)
    return packages


def test_every_module_is_imported_or_listed():
    mods = _modules()
    mounted = _discovered_routers() | _descriptor_packages(mods)
    orphans = sorted(
        n for n in mods
        if n.split(".")[-1] not in ENTRY_POINTS and n not in NOT_MOUNTED_YET and n not in RUN_AS_MODULE and n not in mounted
        and not _imported(n, mods)
    )
    assert not orphans, f"modules nothing imports: {orphans}. Wire them, or list them in NOT_MOUNTED_YET with the epic."


def test_run_as_module_tools_are_real_entry_points():
    mods = _modules()
    for name in RUN_AS_MODULE:
        assert name in mods, f"{name} is gone; delete it from RUN_AS_MODULE"
        assert re.search(r'^if __name__ == "__main__":', mods[name], re.M), f"{name} has no __main__ block"


def test_gateway_recognizes_files_v5_in_a_fresh_process():
    # Test collection imports the receipt module and can hide a missing startup import.
    script = """
import sys
from datetime import UTC, datetime

sys.path.insert(0, sys.argv[1])
from sqlalchemy import create_engine, inspect
from onemind_core import app
from onemind_core.store import SchemaVersionRow

engine = create_engine("sqlite://")
versions = SchemaVersionRow.__table__
with engine.begin() as conn:
    versions.create(conn)
    conn.execute(versions.insert().values(feature="files", version=5, updated_at=datetime.now(UTC)))

# create_app calls this against the registry prepared by router discovery.
assert app.migrate(engine)["files"] == 5
assert inspect(engine).has_table("files_renames")
"""
    result = subprocess.run(
        [sys.executable, "-IB", "-c", script, str(PKG.parent)],
        capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, result.stderr


def test_discovered_routers_are_real_modules():
    mods = _modules()
    mounted = _discovered_routers()
    assert "routers.static" in mounted and "routers.guard" in mounted
    assert mounted <= set(mods)


def test_not_mounted_list_is_still_true():
    mods = _modules()
    wired = [n for n in NOT_MOUNTED_YET if _imported(n, mods)]
    assert not wired, f"{wired} are imported now; delete them from NOT_MOUNTED_YET"
